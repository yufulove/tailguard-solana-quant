"""Hierarchical logging setup for TailGuard Quant backend."""

from __future__ import annotations

import logging
import traceback
from datetime import datetime
from pathlib import Path
from typing import Any, Optional


def setup_logging(log_root: Optional[Path] = None) -> Path:
    """Initialize INFO/ERROR/DEBUG file logs plus console output."""
    base = log_root or (Path(__file__).resolve().parents[2] / "logs")
    day_dir = base / datetime.now().strftime("%Y-%m-%d")
    day_dir.mkdir(parents=True, exist_ok=True)

    fmt = logging.Formatter(
        "[%(asctime)s.%(msecs)03d] [%(levelname)s] [%(name)s] %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    root = logging.getLogger("tailguard")
    root.setLevel(logging.DEBUG)
    root.propagate = False

    for h in list(root.handlers):
        root.removeHandler(h)
        h.close()

    for filename, level in (
        ("main.log", logging.INFO),
        ("error.log", logging.ERROR),
        ("debug.log", logging.DEBUG),
    ):
        fh = logging.FileHandler(day_dir / filename, encoding="utf-8")
        fh.setLevel(level)
        fh.setFormatter(fmt)
        root.addHandler(fh)

    ch = logging.StreamHandler()
    ch.setLevel(logging.INFO)
    ch.setFormatter(fmt)
    root.addHandler(ch)

    root.info("TailGuard logging active at %s", day_dir)
    return day_dir


def log_exception(
    logger: logging.Logger,
    exc: BaseException,
    context: Optional[dict[str, Any]] = None,
) -> None:
    """Record full exception traceback and contextual metadata."""
    logger.error("%s: %s\n%s", type(exc).__name__, exc, traceback.format_exc())
    if context:
        logger.error("Context: %s", context)
