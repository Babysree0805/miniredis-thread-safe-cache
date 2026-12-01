"""Unit tests for the core Cache implementation."""

from __future__ import annotations

import math

import pytest

from app.cache import Cache
from app.exceptions import (
    InvalidCapacityError,
    InvalidKeyError,
    InvalidTTLError,
    InvalidValueError,
    KeyNotFoundError,
)


class FakeClock:
    """Deterministic monotonic clock for testing TTL expiration without sleeps."""

    def __init__(self, initial: float = 1000.0) -> None:
        self.now = initial

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> float:
        self.now += seconds
        return self.now


def test_insert_and_retrieve_key() -> None:
    cache = Cache(capacity=5)
    created = cache.set("username", "Baby Sree")
    assert created is True
    assert cache.get("username") == "Baby Sree"
    assert cache.get_or_raise("username") == "Baby Sree"


def test_retrieve_json_serializable_values_including_none() -> None:
    cache = Cache(capacity=10)
    cache.set("null_val", None)
    cache.set("nested", {"users": ["a", "b"], "active": True, "count": 2})
    cache.set("flag", False)

    assert cache.get("null_val") is None
    assert cache.get_or_raise("null_val") is None
    assert cache.get("nested") == {"users": ["a", "b"], "active": True, "count": 2}
    assert cache.get("flag") is False


def test_retrieve_missing_key() -> None:
    cache = Cache(capacity=5)
    assert cache.get("missing") is None
    assert cache.get("missing", default="fallback") == "fallback"
    with pytest.raises(KeyNotFoundError):
        cache.get_or_raise("missing")


def test_update_existing_key_does_not_evict() -> None:
    cache = Cache(capacity=2)
    assert cache.set("k1", "v1") is True
    assert cache.set("k2", "v2") is True
    assert cache.set("k1", "v1_updated") is False

    assert cache.get("k1") == "v1_updated"
    assert cache.get("k2") == "v2"
    assert cache.stats().total_evictions == 0


def test_delete_existing_and_missing_key() -> None:
    cache = Cache(capacity=5)
    cache.set("temp", 42)
    assert cache.delete("temp") is True
    assert cache.get("temp") is None
    assert cache.delete("temp") is False
    assert cache.delete("never_existed") is False


def test_exists_and_contains() -> None:
    clock = FakeClock()
    cache = Cache(capacity=5, time_func=clock)
    cache.set("session", "abc", ttl=5)

    assert cache.exists("session") is True
    assert "session" in cache
    assert cache.exists("other") is False
    assert "other" not in cache
    assert 123 not in cache  # type: ignore[operator]

    clock.advance(5.0)
    assert cache.exists("session") is False
    assert "session" not in cache


def test_clear_cache_resets_entries_and_preserves_cumulative_stats() -> None:
    cache = Cache(capacity=3)
    cache.set("a", 1)
    cache.set("b", 2)
    cache.get("a")
    cache.get("missing")

    cleared = cache.clear()
    assert cleared == 2
    assert len(cache) == 0
    assert cache.keys() == []

    stats = cache.stats()
    assert stats.current_size == 0
    assert stats.total_sets == 2
    assert stats.total_gets == 2
    assert stats.cache_hits == 1
    assert stats.cache_misses == 1


def test_capacity_overflow_and_exact_lru_eviction_sequence() -> None:
    cache = Cache(capacity=3)
    cache.set("A", 10)
    cache.set("B", 20)
    cache.set("C", 30)

    assert cache.get("A") == 10  # Promotes A; B becomes LRU
    cache.set("D", 40)           # Evicts B

    assert cache.get("B") is None
    assert cache.get("A") == 10
    assert cache.get("C") == 30
    assert cache.get("D") == 40
    assert cache.stats().total_evictions == 1


def test_update_promotes_key_to_mru_for_retention() -> None:
    cache = Cache(capacity=2)
    cache.set("first", 1)
    cache.set("second", 2)
    cache.set("first", 100)  # Updates first -> becomes MRU; second is now LRU
    cache.set("third", 3)    # Must evict second, keep first

    assert cache.get("first") == 100
    assert cache.get("second") is None
    assert cache.get("third") == 3


def test_ttl_expiration_and_lazy_cleanup() -> None:
    clock = FakeClock()
    cache = Cache(capacity=5, time_func=clock)
    cache.set("username", "Vardhan", ttl=10)

    clock.advance(9.9)
    assert cache.get("username") == "Vardhan"

    clock.advance(0.1)
    assert cache.get("username") is None
    assert cache.keys() == []
    stats = cache.stats()
    assert stats.total_expirations == 1
    assert stats.cache_hits == 1
    assert stats.cache_misses == 1


def test_ttl_reset_and_removal_on_update() -> None:
    clock = FakeClock()
    cache = Cache(capacity=5, time_func=clock)
    cache.set("token", "t1", ttl=5)

    clock.advance(4.0)
    # Updating TTL resets expiration window to now + 10
    assert cache.set("token", "t2", ttl=10) is False
    clock.advance(6.0)
    assert cache.get("token") == "t2"

    # Updating with ttl=None removes expiration
    assert cache.set("token", "t3", ttl=None) is False
    clock.advance(10_000.0)
    assert cache.get("token") == "t3"


def test_recreating_expired_key_reports_created_true() -> None:
    clock = FakeClock()
    cache = Cache(capacity=3, time_func=clock)
    assert cache.set("k", "old", ttl=2) is True
    clock.advance(3.0)
    assert cache.set("k", "new", ttl=5) is True
    assert cache.get("k") == "new"
    assert cache.stats().total_expirations == 1


def test_no_ttl_persists_indefinitely() -> None:
    clock = FakeClock()
    cache = Cache(capacity=3, time_func=clock)
    cache.set("persistent", "value")
    clock.advance(1_000_000.0)
    assert cache.get("persistent") == "value"
    assert cache.exists("persistent") is True


@pytest.mark.parametrize("bad_key", ["", "   ", "\t\n", None, 123, ["k"]])
def test_invalid_keys_raise_invalid_key_error(bad_key: object) -> None:
    cache = Cache(capacity=5)
    with pytest.raises(InvalidKeyError):
        cache.set(bad_key, "val")  # type: ignore[arg-type]
    with pytest.raises(InvalidKeyError):
        cache.get(bad_key)  # type: ignore[arg-type]
    with pytest.raises(InvalidKeyError):
        cache.delete(bad_key)  # type: ignore[arg-type]
    with pytest.raises(InvalidKeyError):
        cache.exists(bad_key)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "bad_ttl",
    [-1, -0.001, True, False, "10", math.nan, math.inf, -math.inf],
)
def test_invalid_ttl_values_rejected(bad_ttl: object) -> None:
    cache = Cache(capacity=5)
    with pytest.raises(InvalidTTLError):
        cache.set("k", "v", ttl=bad_ttl)  # type: ignore[arg-type]


@pytest.mark.parametrize("zero_ttl", [0, 0.0, -0.0])
def test_zero_ttl_is_rejected_not_treated_as_infinite(zero_ttl: float) -> None:
    cache = Cache(capacity=5)
    with pytest.raises(InvalidTTLError):
        cache.set("k", "v", ttl=zero_ttl)


@pytest.mark.parametrize("bad_capacity", [0, -5, True, False, "10", 3.5, None])
def test_invalid_capacity_rejected(bad_capacity: object) -> None:
    with pytest.raises(InvalidCapacityError):
        Cache(capacity=bad_capacity)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "bad_value",
    [{1, 2, 3}, object(), float("nan"), float("inf"), {(1, 2): "tuple_key"}],
)
def test_non_json_serializable_values_rejected(bad_value: object) -> None:
    cache = Cache(capacity=5)
    with pytest.raises(InvalidValueError):
        cache.set("bad", bad_value)


def test_statistics_accuracy_across_operations() -> None:
    clock = FakeClock()
    cache = Cache(capacity=2, time_func=clock)

    cache.set("a", 1)
    cache.set("b", 2, ttl=5)
    assert cache.get("a") == 1       # hit 1
    assert cache.get("missing") is None  # miss 1

    cache.set("c", 3)                # evicts b? Wait: 'a' was hit, so 'b' is LRU -> evicts b (active at t=1000)
    assert cache.get("b") is None    # miss 2

    cache.set("d", 4, ttl=3)         # evicts a
    clock.advance(4.0)
    assert cache.get("d") is None    # expired -> miss 3, expiration 1
    assert cache.delete("c") is True
    assert cache.delete("missing") is False

    stats = cache.stats()
    assert stats.total_sets == 4
    assert stats.total_gets == 4
    assert stats.cache_hits == 1
    assert stats.cache_misses == 3
    assert stats.total_evictions == 2
    assert stats.total_expirations == 1
    assert stats.total_deletes == 2
    assert stats.current_size == 0
    assert stats.capacity == 2
    assert stats.hit_ratio == 0.25
