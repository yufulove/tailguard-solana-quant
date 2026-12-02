"""Comprehensive Pytest unit test suite for TailGuard Quant engine & mocked clients."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import httpx
import numpy as np
import pytest

from app.clients.cache import SqliteTtlCache
from app.clients.coingecko import CoinGeckoClient
from app.clients.solana_rpc import SolanaRpcClient
from app.config import Settings
from app.quant.backtester import run_vectorized_backtest
from app.quant.lp_risk import impermanent_loss_fraction, simulate_lp_risk
from app.quant.slippage import build_slippage_plan, compute_one_way_cost_pct
from app.schemas import OhlcvBar, PoolSummary


def _sample_pool(reserve_usd: float = 100_000.0) -> PoolSummary:
    return PoolSummary(
        pool_address="Fe7bpDYCs74GqiCUF14HwgUMToPKV1d9mDYVX5BTohFr",
        name="TAIL / SOL",
        dex_id="raydium",
        base_token_address="DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263",
        quote_token_address="So11111111111111111111111111111111111111112",
        base_token_symbol="TAIL",
        quote_token_symbol="SOL",
        price_usd=0.025,
        reserve_usd=reserve_usd,
        volume_24h_usd=450_000.0,
        price_change_24h_pct=12.4,
        fdv_usd=2_500_000.0,
        pool_fee_pct=0.25,
    )


def _sample_bars(count: int = 80) -> list[OhlcvBar]:
    # Oscillating mean-reverting synthetic test fixture for deterministic unit verification
    bars: list[OhlcvBar] = []
    base_ts = 1_760_000_000
    for i in range(count):
        wave = 1.0 + 0.14 * np.sin(i * 0.45) + 0.002 * i
        c = float(0.025 * wave)
        bars.append(
            OhlcvBar(
                timestamp=base_ts + i * 3600,
                open=c * 0.99,
                high=c * 1.02,
                low=c * 0.98,
                close=c,
                volume=12_000.0,
            )
        )
    return bars


# --- 1. Slippage & Execution Plan Tests ---


def test_should_compute_monotonic_amm_slippage_as_order_size_grows() -> None:
    sizes = np.array([100.0, 1_000.0, 10_000.0, 50_000.0])
    impact, _total = compute_one_way_cost_pct(sizes, pool_reserve_usd=100_000.0, pool_fee_pct=0.25)
    assert np.all(np.diff(impact) > 0.0)
    # At dx = R_quote ($50k on a $100k pool), exact constant-product impact vs mid is 50%
    assert pytest.approx(float(impact[-1]), rel=1e-4) == 50.0


def test_should_recommend_multiple_twap_chunks_when_order_is_large_vs_pool() -> None:
    pool = _sample_pool(reserve_usd=40_000.0)
    plan = build_slippage_plan(pool, order_size_usd=10_000.0)
    assert plan.recommended_twap_chunks > 1
    assert plan.estimated_savings_usd > 0.0
    assert "jup.ag/swap/" in plan.jupiter_swap_url


# --- 2. Vectorized Backtester & Capacity Matrix Tests ---


@pytest.mark.parametrize(
    "strategy",
    ["bollinger_mean_reversion", "ema_momentum", "volatility_breakout"],
)
def test_should_penalize_realizable_return_by_liquidity_drag_across_strategies(
    strategy: str,
) -> None:
    pool = _sample_pool(reserve_usd=50_000.0)
    bars = _sample_bars(90)
    res = run_vectorized_backtest(
        bars=bars,
        pool=pool,
        timeframe="hour",
        strategy=strategy,
        order_size_usd=5_000.0,
    )
    assert res.bars_analyzed == 90
    assert res.realizable_return_pct <= res.naive_return_pct + 1e-6
    assert len(res.capacity_curve) == 12
    # Larger order sizes must strictly degrade net return whenever trades_count > 0
    if res.trades_count > 0:
        assert res.capacity_curve[0].net_return_pct > res.capacity_curve[-1].net_return_pct


def test_should_raise_value_error_when_ohlcv_bars_too_short() -> None:
    with pytest.raises(ValueError, match="Insufficient OHLCV"):
        run_vectorized_backtest(bars=_sample_bars(5), pool=_sample_pool())


# --- 3. LP Impermanent Loss & Monte Carlo Tests ---


def test_should_match_exact_constant_product_impermanent_loss_formula() -> None:
    # At 2x price ratio (R=2.0), classic constant-product IL is 2*sqrt(2)/3 - 1 = -5.719%
    il_at_2x = float(impermanent_loss_fraction(np.array([2.0]))[0]) * 100.0
    assert pytest.approx(il_at_2x, abs=0.01) == -5.72
    # At unchanged price (R=1.0), IL is strictly 0%
    il_at_1x = float(impermanent_loss_fraction(np.array([1.0]))[0])
    assert pytest.approx(il_at_1x, abs=1e-9) == 0.0


def test_should_compute_consistent_var_and_cvar_in_lp_simulation() -> None:
    res = simulate_lp_risk(
        bars=_sample_bars(72),
        pool=_sample_pool(reserve_usd=200_000.0),
        deposit_usd=10_000.0,
        horizon_days=30,
    )
    # CVaR (Expected Shortfall) must always be >= VaR at the same confidence level
    assert res.cvar_95_usd >= res.var_95_usd
    assert res.breakeven_price_drop_pct <= 0.0
    assert res.breakeven_price_rally_pct >= 0.0


# --- 4. Mocked CoinGecko & Solana RPC Client Tests ---


@pytest.mark.asyncio
async def test_should_flag_high_risk_when_mint_and_freeze_authorities_active(tmp_path: Path) -> None:
    def mock_handler(request: httpx.Request) -> httpx.Response:
        import json as _json

        payload = _json.loads(request.content.decode("utf-8"))
        if payload["method"] == "getAccountInfo":
            return httpx.Response(
                200,
                json={
                    "result": {
                        "value": {
                            "data": {
                                "parsed": {
                                    "info": {
                                        "decimals": 6,
                                        "supply": "1000000000000",
                                        "mintAuthority": "AuthMint11111111111111111111111111111",
                                        "freezeAuthority": "AuthFrez11111111111111111111111111111",
                                    }
                                }
                            }
                        }
                    }
                },
            )
        return httpx.Response(
            200,
            json={
                "result": {
                    "value": [
                        {"address": "Whale111", "uiAmount": 650000.0},
                    ]
                }
            },
        )

    transport = httpx.MockTransport(mock_handler)
    cache = SqliteTtlCache(tmp_path / "rpc_cache.db")
    async with httpx.AsyncClient(transport=transport) as client:
        sol = SolanaRpcClient("https://mock.solana.rpc", cache=cache, http_client=client)
        audit = await sol.audit_spl_mint("FakeMint11111111111111111111111111111111")

    assert audit.mint_authority_active is True
    assert audit.freeze_authority_active is True
    assert audit.top10_holders_pct == 65.0
    assert audit.risk_tier in {"HIGH", "CRITICAL"}
    assert audit.safety_score < 30.0


@pytest.mark.asyncio
async def test_should_attach_demo_api_key_header_when_configured(tmp_path: Path) -> None:
    captured_headers: dict[str, str] = {}

    def mock_cg(request: httpx.Request) -> httpx.Response:
        captured_headers.update(dict(request.headers))
        return httpx.Response(
            200,
            json={
                "data": [
                    {
                        "id": "solana_pool1",
                        "attributes": {
                            "address": "PoolAddr11111111111111111111111111",
                            "name": "BONK / SOL",
                            "base_token_price_usd": "0.000025",
                            "reserve_in_usd": "850000.0",
                            "volume_usd": {"h24": "1200000.0"},
                            "price_change_percentage": {"h24": "5.2"},
                        },
                        "relationships": {
                            "base_token": {"data": {"id": "solana_MintBonk"}},
                            "quote_token": {"data": {"id": "solana_So111111"}},
                            "dex": {"data": {"id": "orca"}},
                        },
                    }
                ]
            },
        )

    settings = Settings(
        coingecko_api_key="CG-TEST-DEMO-KEY",
        coingecko_api_tier="demo",
        solana_rpc_url="https://api.mainnet-beta.solana.com",
        cache_db_path=tmp_path / "cg.db",
        cache_ttl_seconds=60,
        cors_origins=(),
    )
    cache = SqliteTtlCache(settings.cache_db_path)
    async with httpx.AsyncClient(transport=httpx.MockTransport(mock_cg)) as client:
        cg = CoinGeckoClient(settings=settings, cache=cache, http_client=client)
        pools = await cg.get_trending_solana_pools(limit=5)

    assert captured_headers.get("x-cg-demo-api-key") == "CG-TEST-DEMO-KEY"
    assert len(pools) == 1
    assert pools[0].base_token_symbol == "BONK"
