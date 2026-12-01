"""Thread-safe in-memory LRU cache with lazy TTL expiration and statistics."""

from __future__ import annotations

import json
import math
import threading
import time
from collections import OrderedDict
from typing import Any, Callable

from app.exceptions import (
    InvalidCapacityError,
    InvalidKeyError,
    InvalidTTLError,
    InvalidValueError,
    KeyNotFoundError,
)
from app.models import CacheEntry, CacheStats

_MISSING = object()


class Cache:
    """Thread-safe in-memory key-value store with LRU eviction and TTL expiration.

    Notes on design:
    - Uses ``collections.OrderedDict`` for O(1) average-time lookup, recency promotion
      via ``move_to_end()``, and least-recently-used eviction via ``popitem(last=False)``.
    - Uses ``time.monotonic()`` (injectable via ``time_func`` for deterministic tests)
      so TTL calculations are immune to wall-clock adjustments.
    - Uses lazy expiration on access (``get``, ``exists``, ``delete``, ``keys``,
      ``stats``) protected by a single ``threading.Lock`` so expiration checks and
      deletions execute atomically.
    - ``clear()`` removes all stored entries (resetting ``current_size`` to 0) while
      preserving cumulative lifetime counters (``total_gets``, ``cache_hits``, etc.).
    """

    def __init__(
        self,
        capacity: int = 100,
        time_func: Callable[[], float] = time.monotonic,
    ) -> None:
        if isinstance(capacity, bool) or not isinstance(capacity, int) or capacity <= 0:
            raise InvalidCapacityError(
                f"Capacity must be a positive integer, got {capacity!r}."
            )
        if not callable(time_func):
            raise ValueError("time_func must be callable.")

        self._capacity: int = capacity
        self._time_func: Callable[[], float] = time_func
        self._store: OrderedDict[str, CacheEntry] = OrderedDict()
        self._lock = threading.Lock()

        self._total_gets: int = 0
        self._cache_hits: int = 0
        self._cache_misses: int = 0
        self._total_sets: int = 0
        self._total_deletes: int = 0
        self._total_evictions: int = 0
        self._total_expirations: int = 0

    @property
    def capacity(self) -> int:
        """Maximum number of entries the cache can hold before LRU eviction."""
        return self._capacity

    @staticmethod
    def _validate_key(key: Any) -> str:
        """Validate that a key is a non-empty string."""
        if not isinstance(key, str) or not key.strip():
            raise InvalidKeyError("Key must be a non-empty string.")
        return key

    @staticmethod
    def _validate_value(value: Any) -> Any:
        """Validate that a value is JSON-serializable without NaN/Infinity."""
        val_type = type(value)
        if val_type in (str, int, bool, type(None)):
            return value
        if val_type is float:
            if not math.isfinite(value):
                raise InvalidValueError("Float values must be finite (no NaN or Infinity).")
            return value
        try:
            json.dumps(value, allow_nan=False)
        except (TypeError, ValueError, OverflowError) as exc:
            raise InvalidValueError(
                f"Value of type '{val_type.__name__}' is not JSON-serializable."
            ) from exc
        return value

    @staticmethod
    def _validate_ttl(ttl: int | float | None) -> float | None:
        """Validate optional TTL as a strictly positive finite number of seconds."""
        if ttl is None:
            return None
        if (
            isinstance(ttl, bool)
            or not isinstance(ttl, (int, float))
            or not math.isfinite(ttl)
            or ttl <= 0
        ):
            raise InvalidTTLError(
                "TTL must be a strictly positive finite number of seconds (ttl > 0)."
            )
        return float(ttl)

    def _purge_expired_unlocked(self, now: float) -> int:
        """Remove all expired keys from the store; caller must hold ``self._lock``."""
        expired_keys = [
            k for k, entry in self._store.items() if entry.is_expired(now)
        ]
        for k in expired_keys:
            del self._store[k]
        self._total_expirations += len(expired_keys)
        return len(expired_keys)

    def _get_entry_unlocked(self, key: str) -> Any:
        """Fetch an active value or ``_MISSING``; caller must hold ``self._lock``."""
        self._total_gets += 1
        entry = self._store.get(key)
        if entry is None:
            self._cache_misses += 1
            return _MISSING

        now = self._time_func()
        if entry.is_expired(now):
            del self._store[key]
            self._total_expirations += 1
            self._cache_misses += 1
            return _MISSING

        self._store.move_to_end(key)
        self._cache_hits += 1
        return entry.value

    def set(self, key: str, value: Any, ttl: int | float | None = None) -> bool:
        """Insert or update a key with an optional TTL in seconds.

        Returns True if a new active key was created (or replaced an expired entry),
        or False if an existing active key was updated in place.
        """
        validated_key = self._validate_key(key)
        validated_value = self._validate_value(value)
        validated_ttl = self._validate_ttl(ttl)

        with self._lock:
            self._total_sets += 1
            now = self._time_func()
            expires_at = now + validated_ttl if validated_ttl is not None else None

            existing = self._store.get(validated_key)
            if existing is not None:
                created = existing.is_expired(now)
                if created:
                    self._total_expirations += 1
                    created_at = now
                else:
                    created_at = existing.created_at

                self._store[validated_key] = CacheEntry(
                    value=validated_value,
                    expires_at=expires_at,
                    created_at=created_at,
                    updated_at=now,
                )
                self._store.move_to_end(validated_key)
                return created

            if len(self._store) >= self._capacity:
                _, evicted_entry = self._store.popitem(last=False)
                if evicted_entry.is_expired(now):
                    self._total_expirations += 1
                else:
                    self._total_evictions += 1

            self._store[validated_key] = CacheEntry(
                value=validated_value,
                expires_at=expires_at,
                created_at=now,
                updated_at=now,
            )
            return True

    def get(self, key: str, default: Any = None) -> Any:
        """Retrieve a value by key, returning ``default`` if missing or expired."""
        validated_key = self._validate_key(key)
        with self._lock:
            result = self._get_entry_unlocked(validated_key)
            return default if result is _MISSING else result

    def get_or_raise(self, key: str) -> Any:
        """Retrieve a value by key or raise ``KeyNotFoundError`` if missing/expired."""
        validated_key = self._validate_key(key)
        with self._lock:
            result = self._get_entry_unlocked(validated_key)
            if result is _MISSING:
                raise KeyNotFoundError(validated_key)
            return result

    def delete(self, key: str) -> bool:
        """Delete a key if present and unexpired. Returns True if removed."""
        validated_key = self._validate_key(key)
        with self._lock:
            self._total_deletes += 1
            entry = self._store.pop(validated_key, None)
            if entry is None:
                return False

            if entry.is_expired(self._time_func()):
                self._total_expirations += 1
                return False
            return True

    def exists(self, key: str) -> bool:
        """Return True if the key exists and has not expired."""
        validated_key = self._validate_key(key)
        with self._lock:
            entry = self._store.get(validated_key)
            if entry is None:
                return False

            if entry.is_expired(self._time_func()):
                del self._store[validated_key]
                self._total_expirations += 1
                return False
            return True

    def clear(self) -> int:
        """Remove all keys from the cache while preserving lifetime statistics.

        Returns the number of entries cleared.
        """
        with self._lock:
            cleared = len(self._store)
            self._store.clear()
            return cleared

    def keys(self) -> list[str]:
        """Return a list of all currently active (non-expired) keys in LRU order."""
        with self._lock:
            self._purge_expired_unlocked(self._time_func())
            return list(self._store.keys())

    def stats(self) -> CacheStats:
        """Return a thread-safe snapshot of current cache metrics."""
        with self._lock:
            self._purge_expired_unlocked(self._time_func())
            hit_ratio = (
                round(self._cache_hits / self._total_gets, 4)
                if self._total_gets > 0
                else 0.0
            )
            return CacheStats(
                total_gets=self._total_gets,
                cache_hits=self._cache_hits,
                cache_misses=self._cache_misses,
                total_sets=self._total_sets,
                total_deletes=self._total_deletes,
                total_evictions=self._total_evictions,
                total_expirations=self._total_expirations,
                current_size=len(self._store),
                capacity=self._capacity,
                hit_ratio=hit_ratio,
            )

    def get_stats(self) -> dict[str, int | float]:
        """Return cache statistics as a JSON-serializable dictionary."""
        return self.stats().to_dict()

    def __len__(self) -> int:
        """Return the number of currently active (non-expired) entries."""
        with self._lock:
            self._purge_expired_unlocked(self._time_func())
            return len(self._store)

    def __contains__(self, key: object) -> bool:
        """Return True if ``key`` is an active string key in the cache."""
        if not isinstance(key, str) or not key.strip():
            return False
        return self.exists(key)


MiniRedisCache = Cache
