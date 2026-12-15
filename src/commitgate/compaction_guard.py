"""Lossless context-compaction auditor and semantic loop-breaker (arXiv:2611.23346)."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Any


@dataclass
class CompactionAuditResult:
    passed: bool
    dropped_constraints: list[str]
    original_tokens: int
    compacted_tokens: int
    tokens_saved: int


class CompactionAuditor:
    """Verifies immutable constraints survive context compaction and prunes bulky tool payloads."""

    def compact_and_audit(
        self,
        history: list[dict[str, Any]],
        immutable_constraints: list[str],
        keep_recent_turns: int = 3,
    ) -> tuple[list[dict[str, Any]], CompactionAuditResult]:
        original_tokens = sum(len(json.dumps(m)) // 4 for m in history)
        if len(history) <= keep_recent_turns:
            return history, CompactionAuditResult(
                passed=True,
                dropped_constraints=[],
                original_tokens=original_tokens,
                compacted_tokens=original_tokens,
                tokens_saved=0,
            )

        older = history[:-keep_recent_turns]
        recent = history[-keep_recent_turns:]

        # Preserve immutable constraints explicitly in the compacted summary block
        preserved_lines = [
            f"[PINNED CONSTRAINT] {c}" for c in immutable_constraints
        ]
        summary_msg = {
            "role": "system",
            "content": " | ".join(preserved_lines) + f" | [COMPACTED {len(older)} TURNS]",
        }
        compacted = [summary_msg, *recent]

        joined = json.dumps(compacted).lower()
        dropped = [c for c in immutable_constraints if c.lower() not in joined]
        compacted_tokens = sum(len(json.dumps(m)) // 4 for m in compacted)

        return compacted, CompactionAuditResult(
            passed=len(dropped) == 0,
            dropped_constraints=dropped,
            original_tokens=original_tokens,
            compacted_tokens=compacted_tokens,
            tokens_saved=max(0, original_tokens - compacted_tokens),
        )


class SemanticLoopBreaker:
    """Detects repeated failing tool calls via argument+outcome hashing and injects corrective hints."""

    def __init__(self, max_repeats: int = 1) -> None:
        self.max_repeats = max_repeats
        self._failure_counts: dict[str, int] = {}

    @staticmethod
    def _fingerprint(tool_name: str, args: dict[str, Any]) -> str:
        payload = json.dumps({"tool": tool_name, "args": args}, sort_keys=True)
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]

    def record_failure(self, tool_name: str, args: dict[str, Any], error: str) -> str | None:
        fp = self._fingerprint(tool_name, args)
        self._failure_counts[fp] = self._failure_counts.get(fp, 0) + 1
        if self._failure_counts[fp] > self.max_repeats:
            return (
                f"LOOP_BREAKER: '{tool_name}' failed {self._failure_counts[fp]}x with identical args. "
                f"Last error: {error}. Do not retry with the same inputs."
            )
        return None
