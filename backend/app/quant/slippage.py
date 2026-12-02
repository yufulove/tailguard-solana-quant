"""Vectorized AMM slippage curve & TWAP execution optimizer."""

from __future__ import annotations

import numpy as np

from app.schemas import PoolSummary, SlippageCurvePoint, SlippagePlan

SOLANA_PRIORITY_FEE_USD = 0.015  # Realistic Solana priority + base tx fee in USD


def compute_one_way_cost_pct(
    order_sizes_usd: np.ndarray,
    pool_reserve_usd: float,
    pool_fee_pct: float = 0.25,
) -> tuple[np.ndarray, np.ndarray]:
    """Vectorized constant-product (`x * y = k`) price impact and total one-way cost (%).

    Returns `(price_impact_pct, total_cost_pct)` arrays matching `order_sizes_usd`.
    """
    quote_side_usd = max(50.0, pool_reserve_usd * 0.5)
    safe_sizes = np.maximum(order_sizes_usd, 1e-6)

    # Exact constant-product price impact vs mid-price: dx / (R_quote + dx)
    impact_pct = (safe_sizes / (quote_side_usd + safe_sizes)) * 100.0
    tx_fee_pct = (SOLANA_PRIORITY_FEE_USD / safe_sizes) * 100.0
    total_cost_pct = impact_pct + pool_fee_pct + tx_fee_pct
    return impact_pct, total_cost_pct


def build_slippage_plan(pool: PoolSummary, order_size_usd: float) -> SlippagePlan:
    """Compute nonlinear slippage curve, optimal TWAP slice count, and guarded Jupiter URL."""
    grid_usd = np.array(
        [100.0, 250.0, 500.0, 1000.0, 2500.0, 5000.0, 10000.0, 25000.0, 50000.0],
        dtype=np.float64,
    )
    impact_arr, total_arr = compute_one_way_cost_pct(
        grid_usd,
        pool_reserve_usd=pool.reserve_usd,
        pool_fee_pct=pool.pool_fee_pct,
    )

    curve = [
        SlippageCurvePoint(
            order_size_usd=round(float(sz), 2),
            price_impact_pct=round(float(imp), 4),
            total_execution_cost_pct=round(float(tot), 4),
            effective_loss_usd=round(float(sz * tot / 100.0), 2),
        )
        for sz, imp, tot in zip(grid_usd, impact_arr, total_arr)
    ]

    single_imp_arr, single_tot_arr = compute_one_way_cost_pct(
        np.array([order_size_usd], dtype=np.float64),
        pool_reserve_usd=pool.reserve_usd,
        pool_fee_pct=pool.pool_fee_pct,
    )
    single_impact_pct = float(single_imp_arr[0])
    single_loss_usd = order_size_usd * float(single_tot_arr[0]) / 100.0

    # Evaluate N = 1..16 TWAP chunks assuming ~65% arbitrage replenishment between slices
    chunk_candidates = np.arange(1, 17, dtype=np.float64)
    chunk_sizes = order_size_usd / chunk_candidates
    per_chunk_imp, _ = compute_one_way_cost_pct(
        chunk_sizes,
        pool_reserve_usd=pool.reserve_usd,
        pool_fee_pct=pool.pool_fee_pct,
    )
    # Residual cumulative impact accounts for incomplete arbitrage recovery (35% carry)
    effective_twap_imp_pct = per_chunk_imp * (0.65 + 0.35 * np.sqrt(chunk_candidates) / chunk_candidates)
    twap_total_loss_usd = (
        order_size_usd * (effective_twap_imp_pct + pool.pool_fee_pct) / 100.0
        + chunk_candidates * (SOLANA_PRIORITY_FEE_USD + 0.08)  # extra timing/execution friction
    )

    best_idx = int(np.argmin(twap_total_loss_usd))
    best_chunks = int(chunk_candidates[best_idx])
    best_chunk_size = round(order_size_usd / best_chunks, 2)
    best_chunk_impact = float(per_chunk_imp[best_idx])
    savings_usd = max(0.0, single_loss_usd - float(twap_total_loss_usd[best_idx]))

    # Dynamic max slippage guard in basis points (1.35x expected per-chunk impact + 20 bps buffer)
    rec_bps = int(np.clip(round(best_chunk_impact * 100.0 * 1.35 + 20), 25, 2500))

    quote_mint = pool.quote_token_address or "So11111111111111111111111111111111111111112"
    base_mint = pool.base_token_address
    jupiter_url = f"https://jup.ag/swap/{quote_mint}-{base_mint}?slippageBps={rec_bps}"

    return SlippagePlan(
        order_size_usd=round(order_size_usd, 2),
        pool_reserve_usd=round(pool.reserve_usd, 2),
        single_shot_impact_pct=round(single_impact_pct, 4),
        recommended_twap_chunks=best_chunks,
        chunk_size_usd=best_chunk_size,
        twap_per_chunk_impact_pct=round(best_chunk_impact, 4),
        estimated_savings_usd=round(savings_usd, 2),
        recommended_max_slippage_bps=rec_bps,
        jupiter_swap_url=jupiter_url,
        impact_curve=curve,
    )
