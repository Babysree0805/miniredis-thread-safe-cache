"""Concurrency and thread-safety tests for MiniRedis Cache."""

from __future__ import annotations

import threading

from app.cache import Cache


def _run_workers(worker_fn, num_threads: int) -> None:
    """Launch worker threads synchronized on a Barrier and fail on any exception."""
    barrier = threading.Barrier(num_threads)
    errors: list[BaseException] = []
    errors_lock = threading.Lock()

    def target(worker_id: int) -> None:
        try:
            barrier.wait(timeout=5.0)
            worker_fn(worker_id)
        except BaseException as exc:  # pragma: no cover - surfaced via assertion
            with errors_lock:
                errors.append(exc)

    threads = [
        threading.Thread(target=target, args=(i,)) for i in range(num_threads)
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=10.0)
        assert not thread.is_alive(), "Worker thread failed to finish in time."

    assert not errors, f"Worker threads raised exceptions: {errors}"


def test_concurrent_insertions_within_capacity() -> None:
    num_threads = 10
    ops_per_thread = 100
    cache = Cache(capacity=num_threads * ops_per_thread)

    def worker(worker_id: int) -> None:
        for i in range(ops_per_thread):
            cache.set(f"t{worker_id}:k{i}", i)

    _run_workers(worker, num_threads)

    stats = cache.stats()
    assert stats.total_sets == num_threads * ops_per_thread
    assert stats.current_size == num_threads * ops_per_thread
    assert stats.total_evictions == 0


def test_concurrent_insertions_beyond_capacity_enforce_limit() -> None:
    capacity = 50
    num_threads = 12
    ops_per_thread = 150
    cache = Cache(capacity=capacity)

    def worker(worker_id: int) -> None:
        for i in range(ops_per_thread):
            cache.set(f"worker:{worker_id}:{i}", {"worker": worker_id, "idx": i})

    _run_workers(worker, num_threads)

    stats = cache.stats()
    expected_sets = num_threads * ops_per_thread
    assert stats.total_sets == expected_sets
    assert stats.current_size == capacity
    assert len(cache.keys()) == capacity
    assert stats.total_evictions == expected_sets - capacity


def test_concurrent_reads_and_updates_on_shared_keys() -> None:
    cache = Cache(capacity=20)
    for i in range(20):
        cache.set(f"shared:{i}", 0)

    num_threads = 16
    iterations = 200

    def worker(worker_id: int) -> None:
        for i in range(iterations):
            key = f"shared:{i % 20}"
            if (worker_id + i) % 2 == 0:
                cache.set(key, worker_id * 1000 + i)
            else:
                val = cache.get(key)
                assert val is not None
                assert isinstance(val, int)

    _run_workers(worker, num_threads)

    stats = cache.stats()
    assert stats.current_size == 20
    assert stats.total_gets + stats.total_sets == num_threads * iterations + 20
    assert stats.total_gets == stats.cache_hits + stats.cache_misses
    assert stats.cache_misses == 0


def test_mixed_concurrent_workload_and_stats_consistency() -> None:
    cache = Cache(capacity=40)
    num_threads = 12
    iterations = 250

    def worker(worker_id: int) -> None:
        for i in range(iterations):
            key = f"k:{(worker_id * 7 + i) % 60}"
            op = i % 4
            if op == 0:
                ttl = 60 if i % 8 == 0 else None
                cache.set(key, i, ttl=ttl)
            elif op == 1:
                cache.get(key)
            elif op == 2:
                cache.exists(key)
            else:
                cache.delete(key)

    _run_workers(worker, num_threads)

    stats = cache.stats()
    assert stats.current_size <= cache.capacity
    assert len(cache.keys()) == stats.current_size
    assert stats.total_gets == stats.cache_hits + stats.cache_misses
    assert stats.total_evictions >= 0
    assert stats.total_expirations >= 0
    expected_hit_ratio = (
        round(stats.cache_hits / stats.total_gets, 4) if stats.total_gets > 0 else 0.0
    )
    assert stats.hit_ratio == expected_hit_ratio
