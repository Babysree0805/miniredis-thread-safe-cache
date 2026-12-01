"""Configuration settings for the MiniRedis application."""

from __future__ import annotations

import os
from dataclasses import dataclass

CACHE_MAX_CAPACITY: int = 100
DEFAULT_HOST: str = "127.0.0.1"
DEFAULT_PORT: int = 5000


def _parse_positive_int(raw_value: str, env_name: str) -> int:
    """Parse an environment variable as a strictly positive integer."""
    try:
        parsed = int(raw_value)
    except ValueError as exc:
        raise ValueError(f"{env_name} must be an integer, got '{raw_value}'.") from exc
    if parsed <= 0:
        raise ValueError(f"{env_name} must be greater than 0, got {parsed}.")
    return parsed


@dataclass(frozen=True)
class AppConfig:
    """Runtime configuration resolved from defaults and environment variables."""

    cache_max_capacity: int = CACHE_MAX_CAPACITY
    host: str = DEFAULT_HOST
    port: int = DEFAULT_PORT
    debug: bool = False

    @classmethod
    def from_env(cls) -> "AppConfig":
        """Build configuration from environment variables with safe defaults."""
        raw_capacity = os.environ.get(
            "MINIREDIS_CAPACITY",
            os.environ.get("CACHE_MAX_CAPACITY", str(CACHE_MAX_CAPACITY)),
        )
        raw_port = os.environ.get(
            "MINIREDIS_PORT",
            os.environ.get("PORT", str(DEFAULT_PORT)),
        )
        host = os.environ.get("MINIREDIS_HOST", DEFAULT_HOST)
        debug = os.environ.get("MINIREDIS_DEBUG", "false").strip().lower() in {
            "1",
            "true",
            "yes",
        }

        capacity = _parse_positive_int(raw_capacity, "MINIREDIS_CAPACITY")
        port = _parse_positive_int(raw_port, "MINIREDIS_PORT")

        return cls(
            cache_max_capacity=capacity,
            host=host,
            port=port,
            debug=debug,
        )
