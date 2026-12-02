"""Vectorized Monte Carlo LP Impermanent Loss vs Fee Yield risk planner."""

from __future__ import annotations

import hashlib
from typing import Sequence

import numpy as np

from app.quant.backtester import ANNUALIZATION_FACTORS
from app.schemas import LpRiskResult, LpScenarioBucket, OhlcvBar, PoolSummary


def impermanent_loss_fraction(price_ratio: np.ndarray) -> np.ndarray:
    """Exact 50/50 constant-product Impermanent Loss relative to HODL: `2*sqrt(R)/(1+R) - 1`."""
    safe_r = np.maximum(price_ratio, 1e-8)
    return (2.0 * np.sqrt(safe_r) / (1.0 + safe_r)) - 1.0


def simulate_lp_risk(
    bars: Sequence[OhlcvBar],
    pool: PoolSummary,
    timeframe: str = "hour",
    deposit_usd: float = 5000.0,
    horizon_days: int = 30,
    num_paths: int = 2500,
) -> LpRiskResult:
    """Run 2,500-path vectorized GBM simulation comparing LP fee accrual against Impermanent Loss."""
    closes = np.array([b.close for b in bars], dtype=np.float64)
    if len(closes) >= 3:
        log_rets = np.diff(np.log(np.maximum(closes, 1e-12)))
        log_rets = np.clip(log_rets, -1.2, 1.2)
        ann_factor = ANNUALIZATION_FACTORS.get(timeframe, 365.0 * 24.0)
        ann_vol = float(np.std(log_rets) * np.sqrt(ann_factor))
    else:
        ann_vol = 1.20  # 120% conservative fallback annualized vol for Solana long-tail

    ann_vol = float(np.clip(ann_vol, 0.15, 6.0))

    # Estimate annualized LP fee APR with realistic decay factor (0.55x of 24h peak turnover)
    effective_reserve = max(pool.reserve_usd + deposit_usd, 100.0)
    daily_fee_rate = (pool.volume_24h_usd * (pool.pool_fee_pct / 100.0) / effective_reserve) * 0.55
    # Cap annualized fee APR projection at 365% to avoid misleading launch-day spikes
    daily_fee_rate = min(daily_fee_rate, 0.01)
    est_fee_apr_pct = daily_fee_rate * 365.0 * 100.0
    horizon_fee_frac = daily_fee_rate * horizon_days

    # Deterministic seed derived from pool address for reproducible Monte Carlo results
    seed = int(hashlib.sha256(pool.pool_address.encode("utf-8")).hexdigest()[:8], 16)
    rng = np.random.default_rng(seed)

    t_years = horizon_days / 365.0
    z = rng.standard_normal(num_paths)
    terminal_ratios = np.exp((-0.5 * ann_vol**2) * t_years + ann_vol * np.sqrt(t_years) * z)

    il_fracs = impermanent_loss_fraction(terminal_ratios)
    # Net LP excess return relative to 50/50 HODL benchmark
    net_vs_hodl_frac = il_fracs + horizon_fee_frac
    # Total USD PnL including underlying 50/50 portfolio mark-to-market + fees
    hodl_multiplier = 0.5 * (1.0 + terminal_ratios)
    lp_terminal_multiplier = hodl_multiplier * (1.0 + il_fracs) + horizon_fee_frac
    pnl_usd_paths = deposit_usd * (lp_terminal_multiplier - 1.0)

    expected_pnl_usd = float(np.mean(pnl_usd_paths))
    expected_pnl_pct = (expected_pnl_usd / deposit_usd) * 100.0
    prob_profitable_pct = float(np.mean(net_vs_hodl_frac > 0.0)) * 100.0

    # 95% Value-at-Risk & Conditional VaR (losses expressed as positive USD risk numbers)
    p5_pnl = float(np.percentile(pnl_usd_paths, 5.0))
    var_95 = max(0.0, -p5_pnl)
    tail_losses = pnl_usd_paths[pnl_usd_paths <= p5_pnl]
    cvar_95 = max(0.0, -float(np.mean(tail_losses))) if len(tail_losses) > 0 else var_95

    # Vectorized fine grid to find exact breakeven price drop & rally vs HODL (`IL + Fee >= 0`)
    ratio_grid = np.linspace(0.05, 8.0, 2000)
    net_grid = impermanent_loss_fraction(ratio_grid) + horizon_fee_frac
    be_mask = net_grid >= 0.0
    if np.any(be_mask):
        valid_ratios = ratio_grid[be_mask]
        be_drop_pct = (float(valid_ratios[0]) - 1.0) * 100.0
        be_rally_pct = (float(valid_ratios[-1]) - 1.0) * 100.0
    else:
        be_drop_pct, be_rally_pct = 0.0, 0.0

    scenario_pcts = np.array([-75, -50, -35, -20, -10, 0, 15, 35, 60, 100, 200], dtype=np.float64)
    scenario_ratios = 1.0 + (scenario_pcts / 100.0)
    scenario_il_pct = impermanent_loss_fraction(scenario_ratios) * 100.0
    fee_pct = horizon_fee_frac * 100.0

    il_curve = [
        LpScenarioBucket(
            price_change_pct=float(chg),
            impermanent_loss_pct=round(float(il), 2),
            fee_yield_pct=round(fee_pct, 2),
            net_lp_pnl_pct=round(float(il + fee_pct), 2),
        )
        for chg, il in zip(scenario_pcts, scenario_il_pct)
    ]

    return LpRiskResult(
        annualized_volatility_pct=round(ann_vol * 100.0, 1),
        estimated_fee_apr_pct=round(est_fee_apr_pct, 1),
        expected_net_pnl_usd=round(expected_pnl_usd, 2),
        expected_net_pnl_pct=round(expected_pnl_pct, 2),
        prob_profitable_pct=round(prob_profitable_pct, 1),
        var_95_usd=round(var_95, 2),
        cvar_95_usd=round(cvar_95, 2),
        breakeven_price_drop_pct=round(be_drop_pct, 1),
        breakeven_price_rally_pct=round(be_rally_pct, 1),
        il_curve=il_curve,
    )
