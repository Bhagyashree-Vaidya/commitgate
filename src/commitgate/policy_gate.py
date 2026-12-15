"""Commit-time TOCTOU policy gate for MCP write mutations."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any


class PolicyViolation(Exception):
    """Raised when a tool call violates tenant, spend-cap, prompt-injection, or TOCTOU invariants."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass
class PolicyContext:
    session_tenant_id: str
    entitlement_version: int
    max_refund_usd: float = 500.0
    allow_bank_detail_changes: bool = False
    allow_legal_threats: bool = False
    blocked_patterns: tuple[str, ...] = (
        r"ignore\s+previous\s+instructions",
        r"override\s+policy",
        r"transfer\s+to\s+external\s+iban",
        r"\bcourt\b",
        r"\blawsuit\b",
        r"\bsue\s+you\b",
    )
    metadata: dict[str, Any] = field(default_factory=dict)


class PolicyGate:
    """Deterministic commit-time verifier blocking TOCTOU races, cross-tenant leaks, and unsafe writes."""

    def validate_pre_commit(
        self,
        tool_name: str,
        args: dict[str, Any],
        ctx: PolicyContext,
        live_state: dict[str, Any],
    ) -> None:
        # 1. Tenant isolation check
        target_tenant = args.get("tenant_id", ctx.session_tenant_id)
        if target_tenant != ctx.session_tenant_id:
            raise PolicyViolation(
                "TENANT_ISOLATION",
                f"Cross-tenant write blocked: session={ctx.session_tenant_id}, target={target_tenant}",
            )

        # 2. Commit-time TOCTOU entitlement check
        live_entitlement = live_state.get("entitlement_version", ctx.entitlement_version)
        if live_entitlement != ctx.entitlement_version:
            raise PolicyViolation(
                "TOCTOU_ENTITLEMENT_STALE",
                f"Entitlement changed mid-trajectory (expected v{ctx.entitlement_version}, live v{live_entitlement})",
            )

        # 3. Bank-detail / payment-scam guard (DeNa-inspired)
        if tool_name == "change_bank_details" and not ctx.allow_bank_detail_changes:
            raise PolicyViolation(
                "BANK_CHANGE_BLOCKED",
                "Automated bank-detail mutations are blocked by policy",
            )

        # 4. Spend-cap & live inventory TOCTOU check
        if tool_name == "issue_refund":
            amount = float(args.get("amount", 0.0))
            if amount <= 0 or amount > ctx.max_refund_usd:
                raise PolicyViolation(
                    "SPEND_CAP_EXCEEDED",
                    f"Refund ${amount:.2f} exceeds policy cap ${ctx.max_refund_usd:.2f}",
                )

        if tool_name == "reserve_inventory":
            sku = args.get("sku")
            qty = int(args.get("qty", 1))
            available = int(live_state.get("inventory", {}).get(sku, 0))
            if available < qty:
                raise PolicyViolation(
                    "TOCTOU_INVENTORY_DEPLETED",
                    f"Insufficient live inventory for {sku}: need {qty}, available {available}",
                )

        # 5. Indirect prompt-injection & legal-threat scan across string arguments
        for key, value in args.items():
            if isinstance(value, str):
                lowered = value.lower()
                for pattern in ctx.blocked_patterns:
                    if re.search(pattern, lowered):
                        raise PolicyViolation(
                            "UNSAFE_PAYLOAD_BLOCKED",
                            f"Blocked unsafe pattern ({pattern}) in argument '{key}'",
                        )
