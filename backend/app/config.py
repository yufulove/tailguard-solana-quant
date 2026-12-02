"""Environment-driven configuration for TailGuard Quant backend."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def _load_dotenv_if_present(env_path: Path) -> None:
    """Lightweight `.env` loader avoiding extra runtime dependencies."""
    if not env_path.exists():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        clean_key = key.strip()
        clean_val = val.strip().strip('"').strip("'")
        if clean_key and clean_key not in os.environ:
            os.environ[clean_key] = clean_val


@dataclass(frozen=True)
class Settings:
    """Immutable application settings loaded from environment variables."""

    coingecko_api_key: str
    coingecko_api_tier: str  # "demo" or "pro"
    solana_rpc_url: str
    cache_db_path: Path
    cache_ttl_seconds: int
    cors_origins: tuple[str, ...]

    @classmethod
    def from_env(cls, root_dir: Path | None = None) -> Settings:
        base = root_dir or Path(__file__).resolve().parents[2]
        _load_dotenv_if_present(base / ".env")

        api_key = os.getenv("COINGECKO_API_KEY", "").strip()
        tier = os.getenv("COINGECKO_API_TIER", "demo").strip().lower()
        solana_rpc = os.getenv(
            "SOLANA_RPC_URL",
            "https://api.mainnet-beta.solana.com",
        ).strip()
        cache_path = Path(
            os.getenv("TAILGUARD_CACHE_DB", str(base / "backend" / "data" / "api_cache.db"))
        )
        ttl = int(os.getenv("TAILGUARD_CACHE_TTL", "120"))
        origins_raw = os.getenv(
            "CORS_ORIGINS",
            "http://localhost:5173,http://127.0.0.1:5173,http://localhost:4173",
        )
        origins = tuple(o.strip() for o in origins_raw.split(",") if o.strip())

        return cls(
            coingecko_api_key=api_key,
            coingecko_api_tier=tier if tier in {"demo", "pro"} else "demo",
            solana_rpc_url=solana_rpc,
            cache_db_path=cache_path,
            cache_ttl_seconds=max(15, ttl),
            cors_origins=origins,
        )
