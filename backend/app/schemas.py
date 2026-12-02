"""Pydantic v2 domain and API schemas for TailGuard Quant."""

from __future__ import annotations

from typing import Literal, Optional
from pydantic import BaseModel, Field


class PoolSummary(BaseModel):
    """Normalized Solana liquidity pool metadata from CoinGecko Onchain API."""

    pool_address: str = Field(..., description="Solana on-chain AMM/CLMM pool address")
    name: str = Field(..., description="Trading pair label, e.g. 'POPCAT / SOL'")
    dex_id: str = Field(..., description="DEX identifier such as raydium, orca, meteora")
    base_token_address: str = Field(..., description="Base SPL token mint address")
    quote_token_address: str = Field(..., description="Quote SPL token mint address")
    base_token_symbol: str = Field(..., description="Ticker symbol of the base asset")
    quote_token_symbol: str = Field(..., description="Ticker symbol of the quote asset")
    price_usd: float = Field(..., ge=0.0, description="Latest base token spot price in USD")
    reserve_usd: float = Field(..., ge=0.0, description="Total pool reserve depth in USD")
    volume_24h_usd: float = Field(..., ge=0.0, description="24-hour pool swap volume in USD")
    price_change_24h_pct: float = Field(..., description="24-hour price change percentage")
    fdv_usd: Optional[float] = Field(default=None, description="Fully diluted valuation in USD")
    pool_fee_pct: float = Field(default=0.25, ge=0.0, description="Estimated DEX swap fee percentage")


class OhlcvBar(BaseModel):
    """Single OHLCV candlestick bar."""

    timestamp: int = Field(..., description="Unix epoch timestamp in seconds")
    open: float = Field(..., gt=0.0)
    high: float = Field(..., gt=0.0)
    low: float = Field(..., gt=0.0)
    close: float = Field(..., gt=0.0)
    volume: float = Field(..., ge=0.0)


class HolderEntry(BaseModel):
    """Top SPL token account concentration entry from Solana RPC."""

    token_account: str = Field(..., description="SPL token account address")
    ui_amount: float = Field(..., ge=0.0, description="Human-readable token balance")
    pct_of_supply: float = Field(..., ge=0.0, le=100.0, description="Share of total supply (%)")


class SolanaSafetyAudit(BaseModel):
    """Live Solana Mainnet on-chain SPL mint authority and whale concentration audit."""

    mint_address: str = Field(..., description="Audited SPL token mint address")
    decimals: int = Field(..., ge=0, le=18)
    total_supply_ui: float = Field(..., ge=0.0)
    mint_authority_active: bool = Field(..., description="True if supply can still be inflated")
    mint_authority: Optional[str] = Field(default=None)
    freeze_authority_active: bool = Field(..., description="True if accounts can be frozen")
    freeze_authority: Optional[str] = Field(default=None)
    top5_holders_pct: float = Field(..., ge=0.0, le=100.0)
    top10_holders_pct: float = Field(..., ge=0.0, le=100.0)
    largest_holders: list[HolderEntry] = Field(default_factory=list)
    safety_score: float = Field(..., ge=0.0, le=100.0, description="Composite 0-100 on-chain safety score")
    risk_tier: Literal["LOW", "MODERATE", "HIGH", "CRITICAL"]
    warnings: list[str] = Field(default_factory=list)


class SlippageCurvePoint(BaseModel):
    """Single point on the nonlinear trade-size vs slippage impact curve."""

    order_size_usd: float = Field(..., gt=0.0)
    price_impact_pct: float = Field(..., ge=0.0)
    total_execution_cost_pct: float = Field(..., ge=0.0)
    effective_loss_usd: float = Field(..., ge=0.0)


class SlippagePlan(BaseModel):
    """Execution risk profile, TWAP slicing recommendation, and guarded Jupiter link."""

    order_size_usd: float = Field(..., gt=0.0)
    pool_reserve_usd: float = Field(..., ge=0.0)
    single_shot_impact_pct: float = Field(..., ge=0.0)
    recommended_twap_chunks: int = Field(..., ge=1)
    chunk_size_usd: float = Field(..., gt=0.0)
    twap_per_chunk_impact_pct: float = Field(..., ge=0.0)
    estimated_savings_usd: float = Field(..., ge=0.0)
    recommended_max_slippage_bps: int = Field(..., ge=10, le=5000)
    jupiter_swap_url: str = Field(..., description="Pre-guarded Jupiter Swap deep link")
    impact_curve: list[SlippageCurvePoint] = Field(default_factory=list)


class BacktestRequest(BaseModel):
    """Input configuration for liquidity-adjusted vectorized strategy backtest."""

    pool_address: str = Field(..., min_length=20)
    timeframe: Literal["hour", "minute", "day"] = Field(default="hour")
    strategy: Literal["ema_momentum", "bollinger_mean_reversion", "volatility_breakout"] = Field(
        default="bollinger_mean_reversion"
    )
    order_size_usd: float = Field(default=2500.0, gt=10.0, le=1_000_000.0)
    fast_window: int = Field(default=8, ge=2, le=100)
    slow_window: int = Field(default=24, ge=5, le=240)
    z_threshold: float = Field(default=1.75, gt=0.3, le=4.5)


class EquityPoint(BaseModel):
    """Time-series comparison between naive paper equity and liquidity-adjusted net equity."""

    timestamp: int
    price: float
    naive_equity_usd: float
    realizable_equity_usd: float


class CapacityPoint(BaseModel):
    """Strategy Sharpe and net return across increasing trade sizes."""

    order_size_usd: float
    net_return_pct: float
    sharpe_ratio: float


class BacktestResult(BaseModel):
    """Comprehensive vectorized backtest output exposing long-tail liquidity drag."""

    strategy: str
    bars_analyzed: int
    trades_count: int
    naive_return_pct: float = Field(..., description="Illusory paper return ignoring pool depth")
    realizable_return_pct: float = Field(..., description="Net return after AMM slippage, DEX fees & gas")
    liquidity_drag_pct: float = Field(..., description="Performance lost to slippage & fees")
    sharpe_ratio: float
    sortino_ratio: float
    max_drawdown_pct: float
    win_rate_pct: float
    max_profitable_capacity_usd: float = Field(
        ..., description="Largest trade size (USD) before net return turns negative"
    )
    equity_curve: list[EquityPoint]
    capacity_curve: list[CapacityPoint]


class LpRiskRequest(BaseModel):
    """Input parameters for LP Impermanent Loss vs Fee Yield simulation."""

    pool_address: str = Field(..., min_length=20)
    deposit_usd: float = Field(default=5000.0, gt=10.0, le=5_000_000.0)
    horizon_days: int = Field(default=30, ge=1, le=365)


class LpScenarioBucket(BaseModel):
    """Price change bucket showing deterministic IL vs projected cumulative fees."""

    price_change_pct: float
    impermanent_loss_pct: float
    fee_yield_pct: float
    net_lp_pnl_pct: float


class LpRiskResult(BaseModel):
    """Vectorized Monte Carlo LP risk and breakeven report."""

    annualized_volatility_pct: float
    estimated_fee_apr_pct: float
    expected_net_pnl_usd: float
    expected_net_pnl_pct: float
    prob_profitable_pct: float
    var_95_usd: float = Field(..., description="95% Value-at-Risk loss in USD")
    cvar_95_usd: float = Field(..., description="95% Conditional VaR (Expected Shortfall) in USD")
    breakeven_price_drop_pct: float
    breakeven_price_rally_pct: float
    il_curve: list[LpScenarioBucket]


class FullPoolAnalysisResponse(BaseModel):
    """Unified analytics payload for the TailGuard Quant terminal."""

    data_source_mode: str = Field(..., description="CoinGecko API mode used for attribution")
    pool: PoolSummary
    solana_audit: SolanaSafetyAudit
    slippage_plan: SlippagePlan
    backtest: BacktestResult
    lp_risk: LpRiskResult


class WalletTokenStress(BaseModel):
    """Exit-liquidity stress test for a single SPL holding in a user's Solana wallet."""

    mint_address: str
    symbol: str
    ui_amount: float
    spot_value_usd: float
    best_pool_reserve_usd: float
    liquidation_slippage_pct: float
    realizable_exit_usd: float
    risk_flag: str


class WalletScanResponse(BaseModel):
    """Portfolio-wide Solana long-tail exit liquidity stress test."""

    wallet_address: str
    sol_balance: float
    sol_value_usd: float
    total_spot_usd: float
    total_realizable_usd: float
    portfolio_slippage_haircut_pct: float
    holdings: list[WalletTokenStress]
