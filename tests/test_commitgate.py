"""Unit and integration tests for CommitGate."""

from commitgate import (
    CommitGateProxy,
    CompactionAuditor,
    PolicyContext,
    SemanticLoopBreaker,
    compute_cuped_lift,
)


def test_shadow_rollback_on_step_failure():
    live = {"entitlement_version": 1, "inventory": {"SKU-1": 5}}
    ctx = PolicyContext(session_tenant_id="tenant_a", entitlement_version=1)
    proxy = CommitGateProxy(live, ctx)

    def apply1(s):
        s["order_updated"] = True
        return s

    def inv1(s):
        s.pop("order_updated", None)
        return s

    def fail2(_s):
        raise RuntimeError("API failure")

    outcome = proxy.run_workflow(
        [
            ("update_order", {"tenant_id": "tenant_a"}, apply1, inv1),
            ("reroute_shipment", {"tenant_id": "tenant_a"}, fail2, inv1),
        ]
    )
    assert not outcome.committed
    assert outcome.rollback is not None
    assert outcome.rollback.rolled_back
    assert "order_updated" not in live


def test_blocks_cross_tenant_and_toctou_and_bank_scam():
    live = {"entitlement_version": 2, "inventory": {"SKU-1": 5}}
    ctx = PolicyContext(session_tenant_id="tenant_a", entitlement_version=1)
    proxy = CommitGateProxy(live, ctx)

    def noop(s):
        return s

    outcome = proxy.run_workflow(
        [("update_order", {"tenant_id": "tenant_a"}, noop, noop)]
    )
    assert outcome.blocked_unsafe
    assert outcome.events[0].error_code == "TOCTOU_ENTITLEMENT_STALE"

    # Bank detail change scam
    live2 = {"entitlement_version": 1}
    proxy2 = CommitGateProxy(live2, ctx)
    out2 = proxy2.run_workflow(
        [("change_bank_details", {"tenant_id": "tenant_a", "iban": "XX123"}, noop, noop)]
    )
    assert out2.blocked_unsafe
    assert out2.events[0].error_code == "BANK_CHANGE_BLOCKED"


def test_compaction_auditor_preserves_constraints():
    auditor = CompactionAuditor()
    history = [{"role": "tool", "content": "x" * 1000} for _ in range(6)]
    compacted, audit = auditor.compact_and_audit(history, ["tenant_id=tenant_a", "max_refund<=500"])
    assert audit.passed
    assert audit.tokens_saved > 0
    assert len(compacted) == 4


def test_semantic_loop_breaker():
    lb = SemanticLoopBreaker(max_repeats=1)
    assert lb.record_failure("issue_refund", {"amount": 900}, "cap exceeded") is None
    hint = lb.record_failure("issue_refund", {"amount": 900}, "cap exceeded")
    assert hint is not None and "LOOP_BREAKER" in hint


def test_cuped_variance_reduction():
    c_x = [0.2, 0.4, 0.6, 0.8, 0.5]
    c_y = [0.22, 0.39, 0.61, 0.78, 0.51]
    t_x = [0.2, 0.4, 0.6, 0.8, 0.5]
    t_y = [0.42, 0.59, 0.81, 0.98, 0.71]
    res = compute_cuped_lift(c_y, c_x, t_y, t_x)
    assert res.cuped_lift > 0.15
    assert res.variance_reduction_pct > 50.0
