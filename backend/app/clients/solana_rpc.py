"""Async Solana Mainnet JSON-RPC client for on-chain SPL risk audits and wallet scans."""

from __future__ import annotations

import logging
from typing import Any

import httpx

from app.clients.cache import SqliteTtlCache
from app.schemas import HolderEntry, SolanaSafetyAudit

logger = logging.getLogger("tailguard.solana_rpc")

TOKEN_PROGRAM_ID = "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA"
WRAPPED_SOL_MINT = "So11111111111111111111111111111111111111112"
FALLBACK_SOLANA_RPCS: tuple[str, ...] = (
    "https://solana-rpc.publicnode.com",
    "https://api.mainnet-beta.solana.com",
)


class SolanaRpcClient:
    """Interacts directly with Solana Mainnet RPC to verify token authorities and whale concentration."""

    def __init__(
        self,
        rpc_url: str,
        cache: SqliteTtlCache,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self.rpc_url = rpc_url
        self.cache = cache
        self._external_client = http_client

    async def _rpc_call(self, method: str, params: list[Any], ttl: int = 180) -> Any:
        cache_key = f"sol_rpc:{method}:{str(params)}"
        cached = self.cache.get(cache_key)
        if cached is not None:
            return cached

        body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
        headers = {"Content-Type": "application/json", "User-Agent": "TailGuardQuant/1.0"}

        if self._external_client is not None:
            resp = await self._external_client.post(self.rpc_url, json=body, headers=headers, timeout=15.0)
            resp.raise_for_status()
            payload = resp.json()
        else:
            rpc_candidates = [self.rpc_url, *[u for u in FALLBACK_SOLANA_RPCS if u != self.rpc_url]]
            payload = None
            last_err: Exception | None = None
            async with httpx.AsyncClient(timeout=12.0) as client:
                for candidate_url in rpc_candidates:
                    try:
                        resp = await client.post(candidate_url, json=body, headers=headers)
                        if resp.status_code in {403, 429, 502, 503}:
                            continue
                        resp.raise_for_status()
                        cand_json = resp.json()
                        if "error" not in cand_json:
                            payload = cand_json
                            break
                    except Exception as exc:
                        last_err = exc
            if payload is None:
                raise RuntimeError(f"All Solana RPC endpoints failed for {method}: {last_err}")

        if "error" in payload:
            raise RuntimeError(f"Solana RPC error ({method}): {payload['error']}")

        result = payload.get("result")
        self.cache.set(cache_key, result, ttl=ttl)
        return result

    async def audit_spl_mint(self, mint_address: str) -> SolanaSafetyAudit:
        """Verify SPL mint/freeze authorities and Top-10 holder supply concentration on Solana."""
        if mint_address == WRAPPED_SOL_MINT:
            return SolanaSafetyAudit(
                mint_address=mint_address,
                decimals=9,
                total_supply_ui=0.0,
                mint_authority_active=False,
                freeze_authority_active=False,
                top5_holders_pct=0.0,
                top10_holders_pct=0.0,
                largest_holders=[],
                safety_score=98.0,
                risk_tier="LOW",
                warnings=["Native Wrapped SOL canonical mint."],
            )

        acct_res = await self._rpc_call(
            "getAccountInfo",
            [mint_address, {"encoding": "jsonParsed"}],
            ttl=300,
        )
        val = (acct_res or {}).get("value")
        parsed_info = ((((val or {}).get("data")) or {}).get("parsed") or {}).get("info") or {}

        decimals = int(parsed_info.get("decimals") or 6)
        raw_supply = float(parsed_info.get("supply") or 0.0)
        total_supply_ui = raw_supply / (10**decimals) if raw_supply > 0 else 0.0

        mint_auth = parsed_info.get("mintAuthority")
        freeze_auth = parsed_info.get("freezeAuthority")
        mint_active = bool(mint_auth)
        freeze_active = bool(freeze_auth)

        holders_list: list[HolderEntry] = []
        top5_pct = 0.0
        top10_pct = 0.0

        try:
            largest_res = await self._rpc_call("getTokenLargestAccounts", [mint_address], ttl=240)
            accounts = (largest_res or {}).get("value") or []
            for acct in accounts[:10]:
                ui_amt = float(acct.get("uiAmount") or 0.0)
                pct = (ui_amt / total_supply_ui * 100.0) if total_supply_ui > 0 else 0.0
                pct_clamped = round(min(100.0, max(0.0, pct)), 2)
                holders_list.append(
                    HolderEntry(
                        token_account=str(acct.get("address") or ""),
                        ui_amount=round(ui_amt, 4),
                        pct_of_supply=pct_clamped,
                    )
                )
            top5_pct = round(min(100.0, sum(h.pct_of_supply for h in holders_list[:5])), 2)
            top10_pct = round(min(100.0, sum(h.pct_of_supply for h in holders_list[:10])), 2)
        except Exception as exc:
            logger.warning("getTokenLargestAccounts unavailable for %s: %s", mint_address, exc)

        # Quantitative Safety Scoring (100 baseline minus structural risk penalties)
        score = 100.0
        warnings: list[str] = []

        if mint_active:
            score -= 35.0
            warnings.append(f"Mint authority is ACTIVE ({mint_auth[:8]}...): supply inflation risk.")
        if freeze_active:
            score -= 30.0
            warnings.append(f"Freeze authority is ACTIVE ({freeze_auth[:8]}...): token freeze/honeypot risk.")

        if top10_pct >= 60.0:
            score -= 28.0
            warnings.append(f"Extreme Top-10 concentration ({top10_pct:.1f}% of supply).")
        elif top10_pct >= 35.0:
            score -= 15.0
            warnings.append(f"Elevated Top-10 holder concentration ({top10_pct:.1f}% of supply).")
        elif top10_pct > 0:
            warnings.append(f"Healthy holder distribution (Top-10 holds {top10_pct:.1f}%).")

        final_score = round(max(0.0, min(100.0, score)), 1)
        if final_score >= 80.0:
            tier = "LOW"
        elif final_score >= 60.0:
            tier = "MODERATE"
        elif final_score >= 35.0:
            tier = "HIGH"
        else:
            tier = "CRITICAL"

        return SolanaSafetyAudit(
            mint_address=mint_address,
            decimals=decimals,
            total_supply_ui=round(total_supply_ui, 2),
            mint_authority_active=mint_active,
            mint_authority=mint_auth,
            freeze_authority_active=freeze_active,
            freeze_authority=freeze_auth,
            top5_holders_pct=top5_pct,
            top10_holders_pct=top10_pct,
            largest_holders=holders_list,
            safety_score=final_score,
            risk_tier=tier,  # type: ignore[arg-type]
            warnings=warnings,
        )

    async def get_wallet_balances(self, wallet_address: str) -> tuple[float, list[tuple[str, float]]]:
        """Fetch native SOL balance and top non-zero SPL token `(mint, ui_amount)` balances."""
        bal_res = await self._rpc_call("getBalance", [wallet_address], ttl=45)
        lamports = float((bal_res or {}).get("value") or 0.0)
        sol_balance = lamports / 1e9

        tok_res = await self._rpc_call(
            "getTokenAccountsByOwner",
            [
                wallet_address,
                {"programId": TOKEN_PROGRAM_ID},
                {"encoding": "jsonParsed"},
            ],
            ttl=45,
        )
        raw_accts = (tok_res or {}).get("value") or []
        holdings: dict[str, float] = {}
        for entry in raw_accts:
            info = (((((entry.get("account") or {}).get("data")) or {}).get("parsed")) or {}).get("info") or {}
            mint = str(info.get("mint") or "")
            tok_amt = info.get("tokenAmount") or {}
            ui_amt = float(tok_amt.get("uiAmount") or 0.0)
            if mint and ui_amt > 0:
                holdings[mint] = holdings.get(mint, 0.0) + ui_amt

        sorted_holdings = sorted(holdings.items(), key=lambda kv: kv[1], reverse=True)[:8]
        return round(sol_balance, 4), sorted_holdings
