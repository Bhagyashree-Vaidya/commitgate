# CommitGate

Transactional MCP control plane for multi-step AI agents: **shadow-state staging & inverse-action rollback**, **lossless context-compaction auditing**, **commit-time TOCTOU policy gates**, and **CUPED variance-reduced agent evaluations**.

## Benchmark Results (50-Scenario Adversarial & Fulfillment Suite)

Measured locally via `python3 evals/run_benchmark.py` across 20 clean multi-step workflows, 10 prompt-injection / bank-scam / legal-threat attacks, 10 cross-tenant & spend-cap violations, and 10 TOCTOU / mid-flight failure scenarios:

| Metric | Baseline Raw Agent | CommitGate |
| :--- | :---: | :---: |
| **End-to-End Reliability** | 40.0% | **100.0%** (+60.0% CUPED lift) |
| **Unauthorized Commit Block Rate** | 0.0% (25 unsafe commits) | **100.0%** |
| **Mid-Flight Rollback Recovery** | 0.0% (5 partial corruptions) | **100.0%** |
| **Context Token Savings** | 0.0% | **56.0%** |
| **p95 Proxy Overhead** | -- | **0.14 ms** |
| **CUPED Variance Reduction** | -- | **42.3%** |

![CommitGate 50-Scenario Benchmark](docs/benchmark_chart.svg)

## Live FastAPI + SQLite Demo

Run the 3-scenario transactional SQLite walkthrough:

```bash
PYTHONPATH=src:. python3 examples/cli_demo.py
# Or start the live FastAPI server:
PYTHONPATH=src:. uvicorn examples.demo_server:app --reload
```

## Architecture

```mermaid
flowchart LR
    Agent["LLM Agent / LangGraph"] -->|"MCP Tool Call"| Compaction["CompactionAuditor & LoopBreaker"]
    Compaction -->|"Constraints Intact"| Policy["Commit-Time TOCTOU PolicyGate"]
    Policy -->|"Tenant + Cap + Payload OK"| Shadow["ShadowTransactionManager (Stage)"]
    Policy -->|"Violation"| Rollback["Inverse Rollback + Rewind Summary"]
    Shadow -->|"All Steps Pass"| Live["Atomic Commit to Live State"]
    Shadow -->|"Step Failure"| Rollback
```

## Research Foundations

- **Semantic Transactions & Shadow-State Rollback**: *Cordon* (`arXiv:2606.17573`) & *AgentRewind* (`arXiv:2608.14380`)
- **Lossless State-Transfer & Compaction Auditing**: *State-Transfer Auditing in Agent Harnesses* (`arXiv:2611.23346`)
- **Commit-Time TOCTOU Authorization**: *Commit-Time Authorization* (`arXiv:2607.10487`)
- **Adversarial Trajectory Benchmarking**: *AgenticEval* (`arXiv:2509.26100`)

## Quickstart

```bash
pip install -e ".[dev]"
pytest -v
python3 evals/run_benchmark.py
```

## Project Layout

- `src/commitgate/transaction_manager.py` — Shadow-state staging, atomic commit, and inverse-action rollback
- `src/commitgate/policy_gate.py` — Commit-time TOCTOU entitlement/inventory checks, tenant isolation, spend caps, and prompt-injection/scam/legal-threat filters
- `src/commitgate/compaction_guard.py` — Lossless constraint-preservation auditor and SHA-256 semantic loop-breaker
- `src/commitgate/mcp_proxy.py` — Unified `CommitGateProxy` middleware
- `src/commitgate/cuped.py` — CUPED variance-reduction calculator
- `evals/run_benchmark.py` — 50-scenario adversarial & fulfillment benchmark
- `tests/test_commitgate.py` — `pytest` unit and integration suite
- `.github/workflows/eval.yml` — CI/CD eval merge gate
