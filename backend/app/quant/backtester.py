"""Pure NumPy/Pandas vectorized spot DEX backtester & 2D matrix capacity sweep."""

from __future__ import annotations

from typing import Sequence

import numpy as np
import pandas as pd

from app.quant.slippage import compute_one_way_cost_pct
from app.schemas import BacktestResult, CapacityPoint, EquityPoint, OhlcvBar, PoolSummary

ANNUALIZATION_FACTORS: dict[str, float] = {
    "minute": 365.0 * 24.0 * 60.0,
    "hour": 365.0 * 24.0,
    "day": 365.0,
}


def generate_spot_signals(
    closes: pd.Series,
    strategy: str,
    fast_window: int = 8,
    slow_window: int = 24,
    z_threshold: float = 1.75,
) -> np.ndarray:
    """Generate long-only (`0.0` or `1.0`) spot DEX signals without Python row loops.

    Long-tail SPL tokens cannot be shorted on spot AMMs without borrow liquidity,
    so long/flat regime switching accurately models realizable on-chain execution.
    """
    n = len(closes)
    if n < max(slow_window + 2, 10):
        return np.zeros(n, dtype=np.float64)

    if strategy == "ema_momentum":
        fast_ema = closes.ewm(span=fast_window, adjust=False).mean()
        slow_ema = closes.ewm(span=slow_window, adjust=False).mean()
        raw = (fast_ema > slow_ema).astype(np.float64).to_numpy()
    elif strategy == "volatility_breakout":
        rolling_high = closes.shift(1).rolling(window=slow_window, min_periods=fast_window).max()
        rolling_mid = closes.shift(1).rolling(window=fast_window, min_periods=2).mean()
        entries = (closes > rolling_high).to_numpy()
        exits = (closes < rolling_mid).to_numpy()
        # Vectorized state latch via forward-filled NaN array
        state = np.full(n, np.nan, dtype=np.float64)
        state[0] = 0.0
        state[exits] = 0.0
        state[entries] = 1.0
        raw = pd.Series(state).ffill().fillna(0.0).to_numpy()
    else:
        # Default: Bollinger Z-score mean reversion
        mean = closes.rolling(window=slow_window, min_periods=fast_window).mean()
        std = closes.rolling(window=slow_window, min_periods=fast_window).std(ddof=0).replace(0.0, np.nan)
        z_score = ((closes - mean) / std).fillna(0.0).to_numpy()
        entries = z_score < -abs(z_threshold)
        exits = z_score >= 0.0
        state = np.full(n, np.nan, dtype=np.float64)
        state[0] = 0.0
        state[exits] = 0.0
        state[entries] = 1.0
        raw = pd.Series(state).ffill().fillna(0.0).to_numpy()

    # Shift signals forward by 1 bar to eliminate look-ahead bias
    positions = np.roll(raw, 1)
    positions[0] = 0.0
    return positions


def run_vectorized_backtest(
    bars: Sequence[OhlcvBar],
    pool: PoolSummary,
    timeframe: str = "hour",
    strategy: str = "bollinger_mean_reversion",
    order_size_usd: float = 2500.0,
    fast_window: int = 8,
    slow_window: int = 24,
    z_threshold: float = 1.75,
) -> BacktestResult:
    """Execute zero-loop vectorized backtest and 16-point trade capacity matrix sweep."""
    if len(bars) < 12:
        raise ValueError("Insufficient OHLCV history (need at least 12 bars) to run backtest.")

    timestamps = np.array([b.timestamp for b in bars], dtype=np.int64)
    prices = np.array([b.close for b in bars], dtype=np.float64)
    close_series = pd.Series(prices)

    bar_returns = np.zeros_like(prices)
    bar_returns[1:] = (prices[1:] / prices[:-1]) - 1.0
    # Clamp extreme data glitches (> +400% or < -95% in single bar) for numerical stability
    bar_returns = np.clip(bar_returns, -0.95, 4.0)

    positions = generate_spot_signals(
        close_series,
        strategy=strategy,
        fast_window=fast_window,
        slow_window=slow_window,
        z_threshold=z_threshold,
    )
    turnover = np.abs(np.diff(positions, prepend=0.0))
    trades_count = int(np.sum(turnover > 0.0))

    _, one_way_cost_pct_arr = compute_one_way_cost_pct(
        np.array([order_size_usd], dtype=np.float64),
        pool_reserve_usd=pool.reserve_usd,
        pool_fee_pct=pool.pool_fee_pct,
    )
    one_way_cost_frac = float(one_way_cost_pct_arr[0]) / 100.0

    gross_strat_ret = positions * bar_returns
    net_strat_ret = gross_strat_ret - turnover * one_way_cost_frac

    naive_equity = order_size_usd * np.cumprod(1.0 + gross_strat_ret)
    real_equity = order_size_usd * np.cumprod(1.0 + np.maximum(-0.99, net_strat_ret))

    naive_ret_pct = ((float(naive_equity[-1]) / order_size_usd) - 1.0) * 100.0
    real_ret_pct = ((float(real_equity[-1]) / order_size_usd) - 1.0) * 100.0
    drag_pct = max(0.0, naive_ret_pct - real_ret_pct)

    ann_factor = ANNUALIZATION_FACTORS.get(timeframe, 365.0 * 24.0)
    std_all = float(np.std(net_strat_ret))
    mean_all = float(np.mean(net_strat_ret))
    sharpe = (mean_all / std_all * np.sqrt(ann_factor)) if std_all > 1e-9 else 0.0

    downside = net_strat_ret[net_strat_ret < 0.0]
    down_std = float(np.std(downside)) if len(downside) > 1 else 0.0
    sortino = (mean_all / down_std * np.sqrt(ann_factor)) if down_std > 1e-9 else sharpe

    running_max = np.maximum.accumulate(real_equity)
    drawdowns = (real_equity - running_max) / np.maximum(running_max, 1e-9)
    max_dd_pct = abs(float(np.min(drawdowns))) * 100.0

    active_bars = net_strat_ret[positions > 0.0]
    win_rate_pct = (float(np.mean(active_bars > 0.0)) * 100.0) if len(active_bars) > 0 else 0.0

    # 2D Matrix Broadcast Capacity Sweep across 14 order sizes simultaneously
    cap_sizes = np.array(
        [100, 250, 500, 1000, 2500, 5000, 10000, 15000, 25000, 40000, 60000, 100000],
        dtype=np.float64,
    )
    _, cap_costs_pct = compute_one_way_cost_pct(
        cap_sizes,
        pool_reserve_usd=pool.reserve_usd,
        pool_fee_pct=pool.pool_fee_pct,
    )
    cap_costs_frac = cap_costs_pct / 100.0

    # Shape: (n_sizes, n_bars)
    matrix_net_ret = gross_strat_ret[None, :] - cap_costs_frac[:, None] * turnover[None, :]
    matrix_cum_ret_pct = (np.prod(1.0 + np.maximum(-0.99, matrix_net_ret), axis=1) - 1.0) * 100.0
    matrix_means = np.mean(matrix_net_ret, axis=1)
    matrix_stds = np.std(matrix_net_ret, axis=1)
    matrix_sharpes = np.where(
        matrix_stds > 1e-9,
        (matrix_means / np.maximum(matrix_stds, 1e-9)) * np.sqrt(ann_factor),
        0.0,
    )

    profitable_sizes = cap_sizes[matrix_cum_ret_pct > 0.0]
    max_capacity = float(profitable_sizes[-1]) if len(profitable_sizes) > 0 else 0.0

    capacity_curve = [
        CapacityPoint(
            order_size_usd=float(sz),
            net_return_pct=round(float(ret), 2),
            sharpe_ratio=round(float(sh), 2),
        )
        for sz, ret, sh in zip(cap_sizes, matrix_cum_ret_pct, matrix_sharpes)
    ]

    # Downsample equity curve cleanly to <= 120 points for crisp frontend SVG rendering
    step = max(1, len(bars) // 120)
    idxs = list(range(0, len(bars), step))
    if idxs[-1] != len(bars) - 1:
        idxs.append(len(bars) - 1)

    equity_curve = [
        EquityPoint(
            timestamp=int(timestamps[i]),
            price=float(prices[i]),
            naive_equity_usd=round(float(naive_equity[i]), 2),
            realizable_equity_usd=round(float(real_equity[i]), 2),
        )
        for i in idxs
    ]

    return BacktestResult(
        strategy=strategy,
        bars_analyzed=len(bars),
        trades_count=trades_count,
        naive_return_pct=round(naive_ret_pct, 2),
        realizable_return_pct=round(real_ret_pct, 2),
        liquidity_drag_pct=round(drag_pct, 2),
        sharpe_ratio=round(float(np.clip(sharpe, -20.0, 20.0)), 2),
        sortino_ratio=round(float(np.clip(sortino, -25.0, 25.0)), 2),
        max_drawdown_pct=round(max_dd_pct, 2),
        win_rate_pct=round(win_rate_pct, 1),
        max_profitable_capacity_usd=max_capacity,
        equity_curve=equity_curve,
        capacity_curve=capacity_curve,
    )
