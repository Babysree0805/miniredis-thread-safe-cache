"""Data models for cache entries and operational telemetry."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(slots=True)
class CacheEntry:
    """Represents a stored value and its optional monotonic expiration timestamp."""

    value: Any
    expires_at: float | None
    created_at: float
    updated_at: float

    def is_expired(self, now: float) -> bool:
        """Return True if the entry has an expiration timestamp that has elapsed."""
        return self.expires_at is not None and now >= self.expires_at


@dataclass(frozen=True, slots=True)
class CacheStats:
    """Immutable snapshot of MiniRedis cache statistics."""

    total_gets: int
    cache_hits: int
    cache_misses: int
    total_sets: int
    total_deletes: int
    total_evictions: int
    total_expirations: int
    current_size: int
    capacity: int
    hit_ratio: float

    def to_dict(self) -> dict[str, int | float]:
        """Serialize statistics into a JSON-compatible dictionary."""
        return {
            "total_gets": self.total_gets,
            "cache_hits": self.cache_hits,
            "cache_misses": self.cache_misses,
            "total_sets": self.total_sets,
            "total_deletes": self.total_deletes,
            "total_evictions": self.total_evictions,
            "total_expirations": self.total_expirations,
            "current_size": self.current_size,
            "capacity": self.capacity,
            "hit_ratio": self.hit_ratio,
        }
