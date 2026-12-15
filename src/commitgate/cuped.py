"""CUPED (Controlled-experiment Using Pre-Experiment Data) variance-reduction calculator."""

from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass
class CupedResult:
    raw_lift: float
    cuped_lift: float
    theta: float
    variance_reduction_pct: float
    z_score: float


def compute_cuped_lift(
    control_y: list[float],
    control_x: list[float],
    treat_y: list[float],
    treat_x: list[float],
) -> CupedResult:
    """Computes CUPED-adjusted lift and variance reduction using pre-experiment covariates."""
    if not (len(control_y) == len(control_x) and len(treat_y) == len(treat_x)):
        raise ValueError("Metric and covariate vectors must have equal length.")

    all_x = control_x + treat_x
    all_y = control_y + treat_y
    mean_x = sum(all_x) / len(all_x)
    mean_y = sum(all_y) / len(all_y)

    cov_xy = sum((x - mean_x) * (y - mean_y) for x, y in zip(all_x, all_y))
    var_x = sum((x - mean_x) ** 2 for x in all_x)
    theta = (cov_xy / var_x) if var_x > 1e-12 else 0.0

    c_adj = [y - theta * (x - mean_x) for y, x in zip(control_y, control_x)]
    t_adj = [y - theta * (x - mean_x) for y, x in zip(treat_y, treat_x)]

    raw_c_mean = sum(control_y) / len(control_y)
    raw_t_mean = sum(treat_y) / len(treat_y)
    raw_lift = raw_t_mean - raw_c_mean

    adj_c_mean = sum(c_adj) / len(c_adj)
    adj_t_mean = sum(t_adj) / len(t_adj)
    cuped_lift = adj_t_mean - adj_c_mean

    def sample_var(vals: list[float], m: float) -> float:
        return sum((v - m) ** 2 for v in vals) / max(1, len(vals) - 1)

    raw_se2 = sample_var(control_y, raw_c_mean) / len(control_y) + sample_var(treat_y, raw_t_mean) / len(treat_y)
    adj_se2 = sample_var(c_adj, adj_c_mean) / len(c_adj) + sample_var(t_adj, adj_t_mean) / len(t_adj)

    var_red = ((raw_se2 - adj_se2) / raw_se2 * 100.0) if raw_se2 > 1e-12 else 0.0
    z_score = cuped_lift / math.sqrt(adj_se2) if adj_se2 > 1e-12 else 0.0

    return CupedResult(
        raw_lift=raw_lift,
        cuped_lift=cuped_lift,
        theta=theta,
        variance_reduction_pct=max(0.0, var_red),
        z_score=z_score,
    )
