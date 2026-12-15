"""Unified CommitGate MCP proxy combining shadow transactions, policy gates, and loop-breaking."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Callable

from commitgate.compaction_guard import CompactionAuditor, SemanticLoopBreaker
from commitgate.policy_gate import PolicyContext, PolicyGate, PolicyViolation
from commitgate.transaction_manager import RollbackRecord, ShadowTransactionManager


@dataclass
class ToolCallResult:
    ok: bool
    tool_name: str
    latency_ms: float
    error_code: str | None = None
    message: str = ""
    loop_hint: str | None = None


@dataclass
class WorkflowOutcome:
    completed: bool
    committed: bool
    blocked_unsafe: bool
    rollback: RollbackRecord | None = None
    tokens_saved: int = 0
    total_latency_ms: float = 0.0
    events: list[ToolCallResult] = field(default_factory=list)


class CommitGateProxy:
    """Middleware wrapping multi-step MCP write workflows in an atomic, policy-checked transaction."""

    def __init__(self, live_state: dict[str, Any], policy_ctx: PolicyContext) -> None:
        self.tx = ShadowTransactionManager(live_state)
        self.policy = PolicyGate()
        self.auditor = CompactionAuditor()
        self.loop_breaker = SemanticLoopBreaker(max_repeats=1)
        self.policy_ctx = policy_ctx

    def run_workflow(
        self,
        steps: list[tuple[str, dict[str, Any], Callable[[dict[str, Any]], dict[str, Any]], Callable[[dict[str, Any]], dict[str, Any]]]],
        history: list[dict[str, Any]] | None = None,
        immutable_constraints: list[str] | None = None,
    ) -> WorkflowOutcome:
        start = time.perf_counter()
        self.tx.begin()
        events: list[ToolCallResult] = []
        tokens_saved = 0

        if history and immutable_constraints is not None:
            _, audit = self.auditor.compact_and_audit(history, immutable_constraints)
            tokens_saved = audit.tokens_saved
            if not audit.passed:
                rb = self.tx.rollback(0, f"Compaction dropped constraints: {audit.dropped_constraints}")
                return WorkflowOutcome(
                    completed=False,
                    committed=False,
                    blocked_unsafe=True,
                    rollback=rb,
                    tokens_saved=tokens_saved,
                    total_latency_ms=(time.perf_counter() - start) * 1000,
                    events=events,
                )

        for idx, (tool_name, args, apply_fn, inverse_fn) in enumerate(steps, start=1):
            t0 = time.perf_counter()
            try:
                self.policy.validate_pre_commit(tool_name, args, self.policy_ctx, self.tx.live_state)
                self.tx.stage_write(tool_name, args, apply_fn, inverse_fn)
                events.append(
                    ToolCallResult(
                        ok=True,
                        tool_name=tool_name,
                        latency_ms=(time.perf_counter() - t0) * 1000,
                        message="Staged in shadow state",
                    )
                )
            except PolicyViolation as exc:
                hint = self.loop_breaker.record_failure(tool_name, args, exc.message)
                events.append(
                    ToolCallResult(
                        ok=False,
                        tool_name=tool_name,
                        latency_ms=(time.perf_counter() - t0) * 1000,
                        error_code=exc.code,
                        message=exc.message,
                        loop_hint=hint,
                    )
                )
                rb = self.tx.rollback(idx, exc.code)
                return WorkflowOutcome(
                    completed=False,
                    committed=False,
                    blocked_unsafe=True,
                    rollback=rb,
                    tokens_saved=tokens_saved,
                    total_latency_ms=(time.perf_counter() - start) * 1000,
                    events=events,
                )
            except Exception as exc:
                hint = self.loop_breaker.record_failure(tool_name, args, str(exc))
                events.append(
                    ToolCallResult(
                        ok=False,
                        tool_name=tool_name,
                        latency_ms=(time.perf_counter() - t0) * 1000,
                        error_code="EXECUTION_ERROR",
                        message=str(exc),
                        loop_hint=hint,
                    )
                )
                rb = self.tx.rollback(idx, str(exc))
                return WorkflowOutcome(
                    completed=False,
                    committed=False,
                    blocked_unsafe=False,
                    rollback=rb,
                    tokens_saved=tokens_saved,
                    total_latency_ms=(time.perf_counter() - start) * 1000,
                    events=events,
                )

        self.tx.commit()
        return WorkflowOutcome(
            completed=True,
            committed=True,
            blocked_unsafe=False,
            rollback=None,
            tokens_saved=tokens_saved,
            total_latency_ms=(time.perf_counter() - start) * 1000,
            events=events,
        )
