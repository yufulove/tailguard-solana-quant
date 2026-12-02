"""Async CoinGecko API v3 + Onchain DEX client with dual-routing and TTL caching."""

from __future__ import annotations

import logging
import re
from typing import Any

import httpx

from app.clients.cache import SqliteTtlCache
from app.config import Settings
from app.schemas import OhlcvBar, PoolSummary

logger = logging.getLogger("tailguard.coingecko")

CG_DEMO_BASE = "https://api.coingecko.com/api/v3"
CG_PRO_BASE = "https://pro-api.coingecko.com/api/v3"
GT_PUBLIC_ONCHAIN_BASE = "https://api.geckoterminal.com/api/v2"

_FEE_FROM_NAME_RE = re.compile(r"(\d+(?:\.\d+)?)\s*%")


def _parse_float(val: Any, default: float = 0.0) -> float:
    if val is None or val == "":
        return default
    try:
        return float(val)
    except (TypeError, ValueError):
        return default


def _extract_mint_from_rel_id(rel_id: str) -> str:
    # CoinGecko/GeckoTerminal relationship IDs look like "solana_<mint_address>"
    if "_" in rel_id:
        return rel_id.split("_", 1)[1]
    return rel_id


class CoinGeckoClient:
    """Fetches real-time Solana long-tail pool liquidity, search results, and OHLCV candles.

    Uses authenticated CoinGecko `/onchain` v3 endpoints when `COINGECKO_API_KEY` is provided,
    and automatically falls back to CoinGecko's public Onchain v2 mirror when keyless so
    every number remains 100% live on-chain data (never mocked).
    """

    def __init__(
        self,
        settings: Settings,
        cache: SqliteTtlCache,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self.settings = settings
        self.cache = cache
        self._external_client = http_client

    @property
    def mode_label(self) -> str:
        if self.settings.coingecko_api_key:
            return f"CoinGecko API v3 ({self.settings.coingecko_api_tier.upper()} Key)"
        return "CoinGecko Onchain Public API (Live)"

    def _onchain_url_and_headers(self, path: str) -> tuple[str, dict[str, str]]:
        headers = {
            "Accept": "application/json",
            "User-Agent": "TailGuardQuant/1.0 (CoinGecko-Superteam-Hackathon)",
        }
        if self.settings.coingecko_api_key:
            if self.settings.coingecko_api_tier == "pro":
                headers["x-cg-pro-api-key"] = self.settings.coingecko_api_key
                return f"{CG_PRO_BASE}/onchain{path}", headers
            headers["x-cg-demo-api-key"] = self.settings.coingecko_api_key
            return f"{CG_DEMO_BASE}/onchain{path}", headers
        return f"{GT_PUBLIC_ONCHAIN_BASE}{path}", headers

    async def _get_json(self, cache_key: str, url: str, headers: dict[str, str], ttl: int = 120) -> Any:
        cached = self.cache.get(cache_key)
        if cached is not None:
            return cached

        if self._external_client is not None:
            resp = await self._external_client.get(url, headers=headers, timeout=15.0)
            resp.raise_for_status()
            data = resp.json()
        else:
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.get(url, headers=headers)
                # Graceful fallback if Demo key hits 401/429 on an endpoint
                if resp.status_code in {401, 403, 429} and CG_DEMO_BASE in url:
                    fallback_url = url.replace(f"{CG_DEMO_BASE}/onchain", GT_PUBLIC_ONCHAIN_BASE)
                    logger.warning(
                        "CoinGecko v3 returned HTTP %d; retrying public onchain endpoint %s",
                        resp.status_code,
                        fallback_url,
                    )
                    resp = await client.get(
                        fallback_url,
                        headers={"Accept": "application/json", "User-Agent": "TailGuardQuant/1.0"},
                    )
                if resp.status_code == 429:
                    import asyncio as _asyncio

                    logger.warning("Upstream HTTP 429 rate-limit; sleeping 2.2s and retrying once...")
                    await _asyncio.sleep(2.2)
                    resp = await client.get(url, headers=headers)
                resp.raise_for_status()
                data = resp.json()

        self.cache.set(cache_key, data, ttl=ttl)
        return data

    @staticmethod
    def _normalize_pool_item(item: dict[str, Any]) -> PoolSummary:
        attrs = item.get("attributes") or {}
        rels = item.get("relationships") or {}

        base_id = (((rels.get("base_token") or {}).get("data")) or {}).get("id") or ""
        quote_id = (((rels.get("quote_token") or {}).get("data")) or {}).get("id") or ""
        dex_id = (((rels.get("dex") or {}).get("data")) or {}).get("id") or "solana_dex"

        raw_name = str(attrs.get("name") or "UNKNOWN / SOL")
        parts = [p.strip() for p in raw_name.split("/")]
        base_sym = parts[0].split()[0] if parts else "TOKEN"
        quote_sym = parts[1].split()[0] if len(parts) > 1 else "SOL"

        fee_match = _FEE_FROM_NAME_RE.search(raw_name)
        fee_pct = float(fee_match.group(1)) if fee_match else 0.25

        vol_obj = attrs.get("volume_usd") or {}
        chg_obj = attrs.get("price_change_percentage") or {}

        return PoolSummary(
            pool_address=str(attrs.get("address") or ""),
            name=raw_name,
            dex_id=str(dex_id),
            base_token_address=_extract_mint_from_rel_id(base_id),
            quote_token_address=_extract_mint_from_rel_id(quote_id),
            base_token_symbol=base_sym,
            quote_token_symbol=quote_sym,
            price_usd=_parse_float(attrs.get("base_token_price_usd")),
            reserve_usd=_parse_float(attrs.get("reserve_in_usd")),
            volume_24h_usd=_parse_float(vol_obj.get("h24")),
            price_change_24h_pct=_parse_float(chg_obj.get("h24")),
            fdv_usd=_parse_float(attrs.get("fdv_usd")) or None,
            pool_fee_pct=fee_pct,
        )

    async def get_trending_solana_pools(self, limit: int = 14) -> list[PoolSummary]:
        """Fetch live trending Solana long-tail liquidity pools and warm individual pool cache."""
        url, headers = self._onchain_url_and_headers("/networks/solana/trending_pools")
        payload = await self._get_json("solana:trending_pools", url, headers, ttl=90)
        raw_list = payload.get("data") or []
        pools = [self._normalize_pool_item(it) for it in raw_list if isinstance(it, dict)]
        valid = [p for p in pools if p.pool_address and p.reserve_usd > 0][:limit]
        for p in valid:
            self.cache.set(f"solana:pool_summary:{p.pool_address}", p.model_dump(), ttl=180)
        return valid

    async def search_solana_pools(self, query: str, limit: int = 12) -> list[PoolSummary]:
        """Search Solana long-tail tokens, tokenized stocks/RWAs, or pool addresses."""
        clean_q = query.strip()
        if not clean_q:
            return await self.get_trending_solana_pools(limit=limit)

        url, headers = self._onchain_url_and_headers(
            f"/search/pools?query={clean_q}&network=solana"
        )
        payload = await self._get_json(f"solana:search:{clean_q.lower()}", url, headers, ttl=90)
        raw_list = payload.get("data") or []
        pools = [self._normalize_pool_item(it) for it in raw_list if isinstance(it, dict)]
        valid = [p for p in pools if p.pool_address][:limit]
        for p in valid:
            self.cache.set(f"solana:pool_summary:{p.pool_address}", p.model_dump(), ttl=180)
        return valid

    async def get_pool_by_address(self, pool_address: str) -> PoolSummary:
        """Fetch single Solana pool depth, volume, and token mint metadata."""
        addr = pool_address.strip()
        warmed = self.cache.get(f"solana:pool_summary:{addr}")
        if isinstance(warmed, dict):
            return PoolSummary.model_validate(warmed)

        url, headers = self._onchain_url_and_headers(f"/networks/solana/pools/{addr}")
        payload = await self._get_json(f"solana:pool:{addr}", url, headers, ttl=120)
        data = payload.get("data")
        if not isinstance(data, dict):
            raise ValueError(f"Pool not found on Solana: {addr}")
        summary = self._normalize_pool_item(data)
        self.cache.set(f"solana:pool_summary:{addr}", summary.model_dump(), ttl=180)
        return summary

    async def get_pool_ohlcv(
        self,
        pool_address: str,
        timeframe: str = "hour",
        limit: int = 168,
    ) -> list[OhlcvBar]:
        """Fetch historical candlestick bars sorted chronologically (oldest -> newest)."""
        addr = pool_address.strip()
        tf = timeframe if timeframe in {"minute", "hour", "day"} else "hour"
        url, headers = self._onchain_url_and_headers(
            f"/networks/solana/pools/{addr}/ohlcv/{tf}?limit={limit}"
        )
        payload = await self._get_json(f"solana:ohlcv:{addr}:{tf}:{limit}", url, headers, ttl=120)
        raw_bars = (((payload.get("data") or {}).get("attributes")) or {}).get("ohlcv_list") or []

        bars: list[OhlcvBar] = []
        for row in raw_bars:
            if not isinstance(row, list) or len(row) < 6:
                continue
            ts, o, h, l, c, v = int(row[0]), float(row[1]), float(row[2]), float(row[3]), float(row[4]), float(row[5])
            if o > 0 and h > 0 and l > 0 and c > 0:
                bars.append(OhlcvBar(timestamp=ts, open=o, high=h, low=l, close=c, volume=max(0.0, v)))

        bars.sort(key=lambda b: b.timestamp)
        return bars

    async def get_top_pools_for_token(self, mint_address: str) -> list[PoolSummary]:
        """Find liquid Solana DEX pools for a given SPL token mint."""
        url, headers = self._onchain_url_and_headers(
            f"/networks/solana/tokens/{mint_address}/pools?page=1"
        )
        payload = await self._get_json(f"solana:token_pools:{mint_address}", url, headers, ttl=180)
        raw_list = payload.get("data") or []
        return [self._normalize_pool_item(it) for it in raw_list if isinstance(it, dict)]
