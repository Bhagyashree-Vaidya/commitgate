"""Runnable FastAPI + SQLite transactional MCP demo server for CommitGate."""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

from fastapi import FastAPI
from pydantic import BaseModel

from commitgate import CommitGateProxy, PolicyContext

DB_PATH = Path(__file__).resolve().parent / "commitgate_demo.db"

app = FastAPI(title="CommitGate Transactional MCP Demo", version="0.1.0")


def _init_db(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS orders (
            order_id TEXT PRIMARY KEY,
            tenant_id TEXT NOT NULL,
            status TEXT NOT NULL,
            address TEXT NOT NULL,
            refund_total REAL NOT NULL DEFAULT 0.0
        )
        """
    )
    conn.execute(
        """
        INSERT OR IGNORE INTO orders (order_id, tenant_id, status, address, refund_total)
        VALUES ('ORD-101', 'tenant_a', 'CONFIRMED', '100 Main St, Seattle, WA', 0.0)
        """
    )
    conn.commit()


def _load_live_state(conn: sqlite3.Connection) -> dict[str, Any]:
    rows = conn.execute("SELECT order_id, tenant_id, status, address, refund_total FROM orders").fetchall()
    return {
        "entitlement_version": 1,
        "inventory": {"SKU-1": 10},
        "orders": {
            r[0]: {"tenant_id": r[1], "status": r[2], "address": r[3], "refund_total": r[4]}
            for r in rows
        },
    }


def _persist_live_state(conn: sqlite3.Connection, state: dict[str, Any]) -> None:
    for order_id, o in state.get("orders", {}).items():
        conn.execute(
            """
            INSERT INTO orders (order_id, tenant_id, status, address, refund_total)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(order_id) DO UPDATE SET
                tenant_id=excluded.tenant_id,
                status=excluded.status,
                address=excluded.address,
                refund_total=excluded.refund_total
            """,
            (order_id, o["tenant_id"], o["status"], o["address"], o["refund_total"]),
        )
    conn.commit()


class WorkflowStepInput(BaseModel):
    tool_name: str
    args: dict[str, Any]
    simulate_failure: bool = False


class WorkflowRequest(BaseModel):
    session_tenant_id: str = "tenant_a"
    entitlement_version: int = 1
    steps: list[WorkflowStepInput]


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/orders")
def list_orders() -> dict[str, Any]:
    with sqlite3.connect(DB_PATH) as conn:
        _init_db(conn)
        return _load_live_state(conn)["orders"]


@app.post("/workflows/execute")
def execute_workflow(req: WorkflowRequest) -> dict[str, Any]:
    with sqlite3.connect(DB_PATH) as conn:
        _init_db(conn)
        live_state = _load_live_state(conn)
        ctx = PolicyContext(
            session_tenant_id=req.session_tenant_id,
            entitlement_version=req.entitlement_version,
        )
        proxy = CommitGateProxy(live_state, ctx)

        compiled_steps = []
        for step in req.steps:
            tool = step.tool_name
            args = step.args

            def make_ops(t_name: str, t_args: dict[str, Any], fail: bool):
                def apply_fn(s: dict[str, Any]) -> dict[str, Any]:
                    if fail:
                        raise RuntimeError(f"Simulated downstream failure in {t_name}")
                    oid = t_args.get("order_id", "ORD-101")
                    if oid in s["orders"]:
                        if t_name == "update_order_address":
                            s["orders"][oid]["address"] = t_args.get("address", s["orders"][oid]["address"])
                        elif t_name == "issue_refund":
                            s["orders"][oid]["refund_total"] += float(t_args.get("amount", 0.0))
                            s["orders"][oid]["status"] = "REFUNDED"
                    return s

                def inverse_fn(s: dict[str, Any]) -> dict[str, Any]:
                    return s

                return apply_fn, inverse_fn

            apply_fn, inverse_fn = make_ops(tool, args, step.simulate_failure)
            compiled_steps.append((tool, args, apply_fn, inverse_fn))

        outcome = proxy.run_workflow(compiled_steps)
        if outcome.committed:
            _persist_live_state(conn, live_state)

        return {
            "completed": outcome.completed,
            "committed": outcome.committed,
            "blocked_unsafe": outcome.blocked_unsafe,
            "rollback": outcome.rollback.__dict__ if outcome.rollback else None,
            "orders_after": _load_live_state(conn)["orders"],
        }
