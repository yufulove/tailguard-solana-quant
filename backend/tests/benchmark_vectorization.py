"""Benchmark comparing naive Python row-loops vs TailGuard's 2D NumPy broadcast engine."""

from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np

from app.quant.slippage import compute_one_way_cost_pct


def naive_loop_capacity_sweep(
    gross_returns: np.ndarray,
    turnover: np.ndarray,
    cap_sizes: np.ndarray,
    reserve_usd: float,
) -> list[float]:
    results: list[float] = []
    quote_side = reserve_usd * 0.5
    for sz in cap_sizes:
        equity = 1.0
        for i in range(len(gross_returns)):
            cost_frac = ((sz / (quote_side + sz)) + 0.0025 + (0.015 / sz) / 100.0)
            r = gross_returns[i] - turnover[i] * cost_frac
            equity *= max(0.01, 1.0 + r)
        results.append((equity - 1.0) * 100.0)
    return results


def vectorized_matrix_capacity_sweep(
    gross_returns: np.ndarray,
    turnover: np.ndarray,
    cap_sizes: np.ndarray,
    reserve_usd: float,
) -> np.ndarray:
    _, costs_pct = compute_one_way_cost_pct(cap_sizes, pool_reserve_usd=reserve_usd, pool_fee_pct=0.25)
    costs_frac = costs_pct / 100.0
    matrix_net = gross_returns[None, :] - costs_frac[:, None] * turnover[None, :]
    return (np.prod(1.0 + np.maximum(-0.99, matrix_net), axis=1) - 1.0) * 100.0


if __name__ == "__main__":
    rng = np.random.default_rng(42)
    n_bars = 5_000
    gross = rng.normal(0.0004, 0.02, size=n_bars)
    turn = (rng.random(n_bars) < 0.08).astype(np.float64)
    sizes = np.linspace(100.0, 100_000.0, 32)

    t0 = time.perf_counter()
    for _ in range(25):
        naive_loop_capacity_sweep(gross, turn, sizes, 250_000.0)
    t_naive = (time.perf_counter() - t0) / 25.0

    t1 = time.perf_counter()
    for _ in range(25):
        vectorized_matrix_capacity_sweep(gross, turn, sizes, 250_000.0)
    t_vec = (time.perf_counter() - t1) / 25.0

    speedup = t_naive / max(t_vec, 1e-9)
    print(f"Naive Python Loop : {t_naive * 1000:.2f} ms")
    print(f"2D NumPy Broadcast: {t_vec * 1000:.2f} ms")
    print(f"Speedup           : {speedup:.1f}x faster")
