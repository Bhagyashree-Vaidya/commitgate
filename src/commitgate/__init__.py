"""CommitGate: Transactional MCP control plane with shadow-state rollback and TOCTOU policy gates."""

from commitgate.compaction_guard import CompactionAuditor, SemanticLoopBreaker
from commitgate.cuped import CupedResult, compute_cuped_lift
from commitgate.mcp_proxy import CommitGateProxy, ToolCallResult
from commitgate.policy_gate import PolicyContext, PolicyGate, PolicyViolation
from commitgate.transaction_manager import RollbackRecord, ShadowTransactionManager

__all__ = [
    "CommitGateProxy",
    "CompactionAuditor",
    "CupedResult",
    "PolicyContext",
    "PolicyGate",
    "PolicyViolation",
    "RollbackRecord",
    "SemanticLoopBreaker",
    "ShadowTransactionManager",
    "ToolCallResult",
    "compute_cuped_lift",
]
