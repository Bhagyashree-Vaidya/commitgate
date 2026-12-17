"""Generates a clean SVG benchmark comparison chart from real run_benchmark() output."""

from __future__ import annotations

from pathlib import Path
from evals.run_benchmark import run_benchmark


def generate_svg(out_path: Path) -> None:
    res = run_benchmark()
    metrics = [
        ("End-to-End Reliability", res["raw_reliability_pct"], res["commitgate_reliability_pct"]),
        ("Unsafe Commit Block Rate", 0.0, res["commitgate_unsafe_block_pct"]),
        ("Rollback Recovery Rate", 0.0, res["commitgate_rollback_recovery_pct"]),
        ("Context Token Savings", 0.0, res["token_savings_pct"]),
    ]

    width, height = 740, 290
    bar_max_w = 240
    lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="#ffffff" rx="8"/>',
        '<text x="24" y="34" font-family="system-ui, -apple-system, sans-serif" font-size="16" font-weight="700" fill="#111827">CommitGate 50-Scenario Benchmark (Baseline vs. CommitGate)</text>',
        '<rect x="24" y="48" width="12" height="12" fill="#9ca3af" rx="2"/><text x="42" y="59" font-family="system-ui, sans-serif" font-size="12" fill="#374151">Baseline Raw Agent</text>',
        '<rect x="180" y="48" width="12" height="12" fill="#2563eb" rx="2"/><text x="198" y="59" font-family="system-ui, sans-serif" font-size="12" fill="#111827" font-weight="600">CommitGate</text>',
    ]

    y = 92
    for label, base_val, cg_val in metrics:
        bw = max(2, int((base_val / 100.0) * bar_max_w)) if base_val > 0 else 2
        cw = max(2, int((cg_val / 100.0) * bar_max_w)) if cg_val > 0 else 2
        lines.append(f'<text x="24" y="{y+14}" font-family="system-ui, sans-serif" font-size="13" font-weight="600" fill="#1f2937">{label}</text>')
        lines.append(f'<rect x="230" y="{y-4}" width="{bw}" height="14" fill="#9ca3af" rx="3"/>')
        lines.append(f'<text x="{236+bw}" y="{y+7}" font-family="system-ui, sans-serif" font-size="11" fill="#4b5563">{base_val:.1f}%</text>')
        lines.append(f'<rect x="230" y="{y+14}" width="{cw}" height="14" fill="#2563eb" rx="3"/>')
        lines.append(f'<text x="{236+cw}" y="{y+25}" font-family="system-ui, sans-serif" font-size="11" font-weight="700" fill="#1d4ed8">{cg_val:.1f}%</text>')
        y += 48

    lines.append("</svg>")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines), encoding="utf-8")
    print("Wrote", out_path)


if __name__ == "__main__":
    generate_svg(Path(__file__).resolve().parent.parent / "docs" / "benchmark_chart.svg")
