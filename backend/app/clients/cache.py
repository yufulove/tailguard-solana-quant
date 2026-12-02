"""SQLite TTL response cache to respect CoinGecko & Solana RPC rate limits."""

from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path
from typing import Any


class SqliteTtlCache:
    """Thread-safe lightweight SQLite key-value cache with per-entry expiration."""

    def __init__(self, db_path: Path, default_ttl: int = 120) -> None:
        self.db_path = db_path
        self.default_ttl = default_ttl
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _init_db(self) -> None:
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS http_cache (
                    cache_key TEXT PRIMARY KEY,
                    payload_json TEXT NOT NULL,
                    expires_at REAL NOT NULL
                )
                """
            )
            conn.commit()

    def get(self, key: str) -> Any | None:
        now = time.time()
        with sqlite3.connect(self.db_path) as conn:
            row = conn.execute(
                "SELECT payload_json, expires_at FROM http_cache WHERE cache_key = ?",
                (key,),
            ).fetchone()
            if row is None:
                return None
            payload_json, expires_at = row
            if float(expires_at) < now:
                return None
            return json.loads(payload_json)

    def set(self, key: str, value: Any, ttl: int | None = None) -> None:
        effective_ttl = self.default_ttl if ttl is None else ttl
        expires_at = time.time() + effective_ttl
        serialized = json.dumps(value)
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                """
                INSERT INTO http_cache (cache_key, payload_json, expires_at)
                VALUES (?, ?, ?)
                ON CONFLICT(cache_key) DO UPDATE SET
                    payload_json = excluded.payload_json,
                    expires_at = excluded.expires_at
                """,
                (key, serialized, expires_at),
            )
            conn.commit()
