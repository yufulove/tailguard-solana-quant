"""FastAPI REST & Solana Actions server for TailGuard Quant."""

from __future__ import annotations

import asyncio
import logging
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.clients.cache import SqliteTtlCache
from app.clients.coingecko import CoinGeckoClient
from app.clients.solana_rpc import SolanaRpcClient, WRAPPED_SOL_MINT
from app.config import Settings
from app.logger import log_exception, setup_logging
from app.quant.backtester import run_vectorized_backtest
from app.quant.lp_risk import simulate_lp_risk
from app.quant.slippage import build_slippage_plan, compute_one_way_cost_pct
from app.schemas import (
    BacktestRequest,
    FullPoolAnalysisResponse,
    PoolSummary,
    WalletScanResponse,
    WalletTokenStress,
)

import numpy as np

setup_logging()
logger = logging.getLogger("tailguard.api")

settings = Settings.from_env()
cache = SqliteTtlCache(settings.cache_db_path, default_ttl=settings.cache_ttl_seconds)
cg_client = CoinGeckoClient(settings=settings, cache=cache)
solana_client = SolanaRpcClient(rpc_url=settings.solana_rpc_url, cache=cache)

app = FastAPI(
    title="TailGuard Quant API",
    description="Solana Long-Tail Liquidity Risk, Slippage-Aware Vectorized Backtester & LP Planner powered by CoinGecko API",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=list(settings.cors_origins) + ["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
async def health_check() -> dict[str, Any]:
    return {
        "status": "ok",
        "coingecko_mode": cg_client.mode_label,
        "solana_rpc": settings.solana_rpc_url,
        "attribution": "Data powered by CoinGecko API (https://www.coingecko.com/en/api)",
    }


@app.get("/api/pools/trending", response_model=list[PoolSummary])
async def list_trending_pools(limit: int = Query(default=12, ge=1, le=25)) -> list[PoolSummary]:
    try:
        return await cg_client.get_trending_solana_pools(limit=limit)
    except Exception as exc:
        log_exception(logger, exc, {"endpoint": "trending"})
        raise HTTPException(status_code=502, detail=f"CoinGecko upstream error: {exc}") from exc


@app.get("/api/pools/search", response_model=list[PoolSummary])
async def search_pools(
    q: str = Query(default="", description="Token ticker, RWA name, or Solana pool address"),
    limit: int = Query(default=12, ge=1, le=25),
) -> list[PoolSummary]:
    try:
        return await cg_client.search_solana_pools(query=q, limit=limit)
    except Exception as exc:
        log_exception(logger, exc, {"endpoint": "search", "q": q})
        raise HTTPException(status_code=502, detail=f"CoinGecko search error: {exc}") from exc


@app.post("/api/analyze", response_model=FullPoolAnalysisResponse)
async def analyze_pool(
    req: BacktestRequest,
    lp_deposit_usd: float = Query(default=5000.0, gt=10.0, le=5_000_000.0),
    lp_horizon_days: int = Query(default=30, ge=1, le=365),
) -> FullPoolAnalysisResponse:
    """Run unified CoinGecko + Solana RPC + Vectorized Backtest + Monte Carlo LP analysis."""
    try:
        pool, bars = await asyncio.gather(
            cg_client.get_pool_by_address(req.pool_address),
            cg_client.get_pool_ohlcv(req.pool_address, timeframe=req.timeframe, limit=168),
        )
        effective_timeframe = req.timeframe
        # Newly launched Solana long-tail pools (<12h old) may have <12 hourly/daily bars;
        # automatically fall back to 1-minute candles so brand-new launches analyze cleanly.
        if len(bars) < 12 and req.timeframe != "minute":
            bars = await cg_client.get_pool_ohlcv(req.pool_address, timeframe="minute", limit=180)
            effective_timeframe = "minute"
    except Exception as exc:
        log_exception(logger, exc, {"pool_address": req.pool_address})
        raise HTTPException(status_code=404, detail=f"Failed to load pool/OHLCV data: {exc}") from exc

    if len(bars) < 12:
        raise HTTPException(
            status_code=422,
            detail=f"Pool {pool.name} only has {len(bars)} candles; at least 12 bars required for quantitative modeling.",
        )

    try:
        solana_audit = await solana_client.audit_spl_mint(pool.base_token_address)
    except Exception as exc:
        log_exception(logger, exc, {"mint": pool.base_token_address})
        raise HTTPException(status_code=502, detail=f"Solana Mainnet RPC audit error: {exc}") from exc

    slippage_plan = build_slippage_plan(pool=pool, order_size_usd=req.order_size_usd)
    backtest_res = run_vectorized_backtest(
        bars=bars,
        pool=pool,
        timeframe=effective_timeframe,
        strategy=req.strategy,
        order_size_usd=req.order_size_usd,
        fast_window=req.fast_window,
        slow_window=req.slow_window,
        z_threshold=req.z_threshold,
    )
    lp_res = simulate_lp_risk(
        bars=bars,
        pool=pool,
        timeframe=effective_timeframe,
        deposit_usd=lp_deposit_usd,
        horizon_days=lp_horizon_days,
    )

    return FullPoolAnalysisResponse(
        data_source_mode=cg_client.mode_label,
        pool=pool,
        solana_audit=solana_audit,
        slippage_plan=slippage_plan,
        backtest=backtest_res,
        lp_risk=lp_res,
    )


@app.get("/api/solana/wallet/{wallet_address}/stress-test", response_model=WalletScanResponse)
async def stress_test_wallet(wallet_address: str) -> WalletScanResponse:
    """Scan any Solana wallet's real SPL token holdings and compute exit-liquidity haircuts."""
    addr = wallet_address.strip()
    if len(addr) < 32 or len(addr) > 48:
        raise HTTPException(status_code=400, detail="Invalid Solana base58 wallet address.")

    try:
        sol_bal, spl_balances = await solana_client.get_wallet_balances(addr)
        sol_pools = await cg_client.get_top_pools_for_token(WRAPPED_SOL_MINT)
        sol_price = sol_pools[0].price_usd if sol_pools else 150.0
    except Exception as exc:
        log_exception(logger, exc, {"wallet": addr})
        raise HTTPException(status_code=502, detail=f"Wallet RPC scan failed: {exc}") from exc

    sol_usd = round(sol_bal * sol_price, 2)
    stressed_holdings: list[WalletTokenStress] = []

    for mint, ui_amt in spl_balances[:6]:
        try:
            pools = await cg_client.get_top_pools_for_token(mint)
            if not pools:
                continue
            best_pool = max(pools, key=lambda p: p.reserve_usd)
            spot_usd = ui_amt * best_pool.price_usd
            if spot_usd < 0.50:
                continue
            _, cost_arr = compute_one_way_cost_pct(
                np.array([spot_usd], dtype=np.float64),
                pool_reserve_usd=best_pool.reserve_usd,
                pool_fee_pct=best_pool.pool_fee_pct,
            )
            slip_pct = min(99.0, float(cost_arr[0]))
            exit_usd = max(0.0, spot_usd * (1.0 - slip_pct / 100.0))
            flag = "ILLIQUID_TRAP" if slip_pct >= 15.0 else ("SLIPPAGE_CAUTION" if slip_pct >= 3.0 else "LIQUID")
            stressed_holdings.append(
                WalletTokenStress(
                    mint_address=mint,
                    symbol=best_pool.base_token_symbol,
                    ui_amount=round(ui_amt, 4),
                    spot_value_usd=round(spot_usd, 2),
                    best_pool_reserve_usd=round(best_pool.reserve_usd, 2),
                    liquidation_slippage_pct=round(slip_pct, 2),
                    realizable_exit_usd=round(exit_usd, 2),
                    risk_flag=flag,
                )
            )
        except Exception as exc:
            logger.warning("Skipping token %s during wallet stress scan: %s", mint, exc)

    total_spot = round(sol_usd + sum(h.spot_value_usd for h in stressed_holdings), 2)
    total_realizable = round(sol_usd + sum(h.realizable_exit_usd for h in stressed_holdings), 2)
    haircut_pct = round(((total_spot - total_realizable) / total_spot * 100.0), 2) if total_spot > 0 else 0.0

    return WalletScanResponse(
        wallet_address=addr,
        sol_balance=sol_bal,
        sol_value_usd=sol_usd,
        total_spot_usd=total_spot,
        total_realizable_usd=total_realizable,
        portfolio_slippage_haircut_pct=haircut_pct,
        holdings=stressed_holdings,
    )


@app.get("/api/actions/guarded-swap/{pool_address}")
async def solana_blink_action_metadata(
    pool_address: str,
    amount_usd: float = Query(default=1000.0, gt=1.0),
) -> dict[str, Any]:
    """Solana Actions / Blink-compatible metadata endpoint for slippage-guarded swap routing."""
    pool = await cg_client.get_pool_by_address(pool_address)
    plan = build_slippage_plan(pool, order_size_usd=amount_usd)
    return {
        "icon": "https://static.coingecko.com/s/coingecko-branding-guide-8447de673439420efa0ab1e0e03a1f8b0137270fbc9c0b7c086ee284bd417fa1.png",
        "title": f"TailGuard Guarded Swap: {pool.name}",
        "description": (
            f"Pool Reserve: ${pool.reserve_usd:,.0f} | Recommended TWAP: {plan.recommended_twap_chunks}x "
            f"${plan.chunk_size_usd:,.0f} | Max Slippage Guard: {plan.recommended_max_slippage_bps} bps"
        ),
        "label": f"Swap via Jupiter ({plan.recommended_max_slippage_bps} bps Guard)",
        "links": {
            "actions": [
                {
                    "label": f"Execute Slice (${plan.chunk_size_usd:,.0f})",
                    "href": plan.jupiter_swap_url,
                }
            ]
        },
    }


_FRONTEND_DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"
if _FRONTEND_DIST.exists():
    app.mount("/", StaticFiles(directory=str(_FRONTEND_DIST), html=True), name="frontend")

