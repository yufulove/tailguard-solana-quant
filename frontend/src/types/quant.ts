export interface PoolSummary {
  pool_address: string;
  name: string;
  dex_id: string;
  base_token_address: string;
  quote_token_address: string;
  base_token_symbol: string;
  quote_token_symbol: string;
  price_usd: number;
  reserve_usd: number;
  volume_24h_usd: number;
  price_change_24h_pct: number;
  fdv_usd: number | null;
  pool_fee_pct: number;
}

export interface HolderEntry {
  token_account: string;
  ui_amount: number;
  pct_of_supply: number;
}

export interface SolanaSafetyAudit {
  mint_address: string;
  decimals: number;
  total_supply_ui: number;
  mint_authority_active: boolean;
  mint_authority: string | null;
  freeze_authority_active: boolean;
  freeze_authority: string | null;
  top5_holders_pct: number;
  top10_holders_pct: number;
  largest_holders: HolderEntry[];
  safety_score: number;
  risk_tier: 'LOW' | 'MODERATE' | 'HIGH' | 'CRITICAL';
  warnings: string[];
}

export interface SlippageCurvePoint {
  order_size_usd: number;
  price_impact_pct: number;
  total_execution_cost_pct: number;
  effective_loss_usd: number;
}

export interface SlippagePlan {
  order_size_usd: number;
  pool_reserve_usd: number;
  single_shot_impact_pct: number;
  recommended_twap_chunks: number;
  chunk_size_usd: number;
  twap_per_chunk_impact_pct: number;
  estimated_savings_usd: number;
  recommended_max_slippage_bps: number;
  jupiter_swap_url: string;
  impact_curve: SlippageCurvePoint[];
}

export interface EquityPoint {
  timestamp: number;
  price: number;
  naive_equity_usd: number;
  realizable_equity_usd: number;
}

export interface CapacityPoint {
  order_size_usd: number;
  net_return_pct: number;
  sharpe_ratio: number;
}

export interface BacktestResult {
  strategy: string;
  bars_analyzed: number;
  trades_count: number;
  naive_return_pct: number;
  realizable_return_pct: number;
  liquidity_drag_pct: number;
  sharpe_ratio: number;
  sortino_ratio: number;
  max_drawdown_pct: number;
  win_rate_pct: number;
  max_profitable_capacity_usd: number;
  equity_curve: EquityPoint[];
  capacity_curve: CapacityPoint[];
}

export interface LpScenarioBucket {
  price_change_pct: number;
  impermanent_loss_pct: number;
  fee_yield_pct: number;
  net_lp_pnl_pct: number;
}

export interface LpRiskResult {
  annualized_volatility_pct: number;
  estimated_fee_apr_pct: number;
  expected_net_pnl_usd: number;
  expected_net_pnl_pct: number;
  prob_profitable_pct: number;
  var_95_usd: number;
  cvar_95_usd: number;
  breakeven_price_drop_pct: number;
  breakeven_price_rally_pct: number;
  il_curve: LpScenarioBucket[];
}

export interface FullPoolAnalysisResponse {
  data_source_mode: string;
  pool: PoolSummary;
  solana_audit: SolanaSafetyAudit;
  slippage_plan: SlippagePlan;
  backtest: BacktestResult;
  lp_risk: LpRiskResult;
}

export interface WalletTokenStress {
  mint_address: string;
  symbol: string;
  ui_amount: number;
  spot_value_usd: number;
  best_pool_reserve_usd: number;
  liquidation_slippage_pct: number;
  realizable_exit_usd: number;
  risk_flag: string;
}

export interface WalletScanResponse {
  wallet_address: string;
  sol_balance: number;
  sol_value_usd: number;
  total_spot_usd: number;
  total_realizable_usd: number;
  portfolio_slippage_haircut_pct: number;
  holdings: WalletTokenStress[];
}

export type StrategyId = 'bollinger_mean_reversion' | 'ema_momentum' | 'volatility_breakout';
export type TimeframeId = 'hour' | 'minute' | 'day';
