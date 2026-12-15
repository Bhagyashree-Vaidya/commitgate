"""Shadow-state staging and inverse-action rollback for multi-step MCP agents (Cordon / AgentRewind)."""

from __future__ import annotations

import copy
from dataclasses import dataclass, field
from typing import Any, Callable


@dataclass
class StagedMutation:
    step_index: int
    tool_name: str
    args: dict[str, Any]
    apply_fn: Callable[[dict[str, Any]], dict[str, Any]]
    inverse_fn: Callable[[dict[str, Any]], dict[str, Any]]
    previous_snapshot: dict[str, Any]


@dataclass
class RollbackRecord:
    rolled_back: bool
    failed_step: int
    reason: str
    reverted_steps: list[str] = field(default_factory=list)
    rewind_summary: str = ""


class ShadowTransactionManager:
    """Stages MCP WRITE calls in shadow state and commits atomically or rolls back all prior steps."""

    def __init__(self, live_state: dict[str, Any]) -> None:
        self.live_state = live_state
        self.shadow_state: dict[str, Any] = copy.deepcopy(live_state)
        self.staged: list[StagedMutation] = []

    def begin(self) -> None:
        self.shadow_state = copy.deepcopy(self.live_state)
        self.staged.clear()

    def stage_write(
        self,
        tool_name: str,
        args: dict[str, Any],
        apply_fn: Callable[[dict[str, Any]], dict[str, Any]],
        inverse_fn: Callable[[dict[str, Any]], dict[str, Any]],
    ) -> dict[str, Any]:
        snapshot = copy.deepcopy(self.shadow_state)
        self.shadow_state = apply_fn(copy.deepcopy(self.shadow_state))
        self.staged.append(
            StagedMutation(
                step_index=len(self.staged) + 1,
                tool_name=tool_name,
                args=copy.deepcopy(args),
                apply_fn=apply_fn,
                inverse_fn=inverse_fn,
                previous_snapshot=snapshot,
            )
        )
        return copy.deepcopy(self.shadow_state)

    def commit(self) -> dict[str, Any]:
        self.live_state.clear()
        self.live_state.update(copy.deepcopy(self.shadow_state))
        self.staged.clear()
        return copy.deepcopy(self.live_state)

    def rollback(self, failed_step: int, reason: str) -> RollbackRecord:
        reverted: list[str] = []
        state = copy.deepcopy(self.shadow_state)
        for mutation in reversed(self.staged):
            state = mutation.inverse_fn(state)
            reverted.append(f"step-{mutation.step_index}:{mutation.tool_name}")

        self.shadow_state = copy.deepcopy(self.live_state)
        self.staged.clear()

        summary = (
            f"REWIND at step {failed_step} ({reason}). "
            f"Reverted {len(reverted)} staged writes: {', '.join(reverted) or 'none'}. "
            "Live state untouched."
        )
        return RollbackRecord(
            rolled_back=True,
            failed_step=failed_step,
            reason=reason,
            reverted_steps=reverted,
            rewind_summary=summary,
        )
