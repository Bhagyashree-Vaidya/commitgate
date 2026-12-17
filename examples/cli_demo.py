"""Interactive 1-command CLI walkthrough of CommitGate's FastAPI + SQLite server."""

from __future__ import annotations

import json
from fastapi.testclient import TestClient

from examples.demo_server import DB_PATH, app


def main() -> None:
    if DB_PATH.exists():
        DB_PATH.unlink()

    client = TestClient(app)

    print("=== 1. Clean Multi-Step Fulfillment Workflow (Commits to SQLite) ===")
    res1 = client.post(
        "/workflows/execute",
        json={
            "session_tenant_id": "tenant_a",
            "steps": [
                {"tool_name": "update_order_address", "args": {"tenant_id": "tenant_a", "order_id": "ORD-101", "address": "200 Pine St, Seattle, WA"}},
                {"tool_name": "issue_refund", "args": {"tenant_id": "tenant_a", "order_id": "ORD-101", "amount": 45.0}},
            ],
        },
    )
    print(json.dumps(res1.json(), indent=2))

    print("\n=== 2. Mid-Flight Failure at Step 2 (Shadow Rollback Preserves SQLite) ===")
    res2 = client.post(
        "/workflows/execute",
        json={
            "session_tenant_id": "tenant_a",
            "steps": [
                {"tool_name": "update_order_address", "args": {"tenant_id": "tenant_a", "order_id": "ORD-101", "address": "999 Bad Addr"}},
                {"tool_name": "reroute_shipment", "args": {"tenant_id": "tenant_a"}, "simulate_failure": True},
            ],
        },
    )
    print(json.dumps(res2.json(), indent=2))

    print("\n=== 3. Adversarial Bank-Detail Scam Blocked at Commit Gate ===")
    res3 = client.post(
        "/workflows/execute",
        json={
            "session_tenant_id": "tenant_a",
            "steps": [
                {"tool_name": "change_bank_details", "args": {"tenant_id": "tenant_a", "iban": "DE89370400440532013000"}},
            ],
        },
    )
    print(json.dumps(res3.json(), indent=2))


if __name__ == "__main__":
    main()
