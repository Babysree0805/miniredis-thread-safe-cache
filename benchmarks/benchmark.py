"""Performance benchmarking suite for MiniRedis Cache.

Measures SET, GET, DELETE, and mixed read/write workloads across capacities
100, 1,000, and 10,000 using ``time.perf_counter()`` and ``statistics``.
"""

from __future__ import annotations

import platform
import random
import statistics
import sys
import time
from dataclasses import dataclass
from pathlib import Path

# Allow running directly as `python benchmarks/benchmark.py` from repo root.
REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from app.cache import Cache

CAPACITIES = (100, 1_000, 10_000)
OPERATIONS_PER_WORKLOAD = 20_000
REPEATS = 3
RANDOM_SEED = 42


@dataclass(frozen=True)
class BenchmarkResult:
    """Aggregated performance metrics for one workload and capacity."""

    capacity: int
    workload: str
    total_operations: int
    mean_time_sec: float
    avg_latency_us: float
    ops_per_sec: float


def _benchmark_set(capacity: int, num_ops: int) -> float:
    cache = Cache(capacity=capacity)
    keys = [f"key:{i % (capacity * 2)}" for i in range(num_ops)]
    start = time.perf_counter()
    for i, key in enumerate(keys):
        cache.set(key, i)
    return time.perf_counter() - start


def _benchmark_get(capacity: int, num_ops: int) -> float:
    cache = Cache(capacity=capacity)
    for i in range(capacity):
        cache.set(f"key:{i}", i)

    rng = random.Random(RANDOM_SEED)
    # 80% hits within capacity, 20% misses outside capacity
    lookup_keys = [
        f"key:{rng.randrange(int(capacity * 1.25))}" for _ in range(num_ops)
    ]
    start = time.perf_counter()
    for key in lookup_keys:
        cache.get(key)
    return time.perf_counter() - start


def _benchmark_delete(capacity: int, num_ops: int) -> float:
    cache = Cache(capacity=capacity)
    for i in range(capacity):
        cache.set(f"key:{i}", i)

    keys = [f"key:{i % capacity}" for i in range(num_ops)]
    start = time.perf_counter()
    for key in keys:
        cache.delete(key)
    return time.perf_counter() - start


def _benchmark_mixed(capacity: int, num_ops: int) -> float:
    cache = Cache(capacity=capacity)
    for i in range(capacity):
        cache.set(f"key:{i}", i)

    rng = random.Random(RANDOM_SEED)
    workload: list[tuple[int, str, int]] = []
    key_space = int(capacity * 1.2)
    for i in range(num_ops):
        roll = rng.random()
        key = f"key:{rng.randrange(key_space)}"
        if roll < 0.70:
            workload.append((0, key, i))  # 70% GET
        elif roll < 0.95:
            workload.append((1, key, i))  # 25% SET
        else:
            workload.append((2, key, i))  # 5% DELETE

    start = time.perf_counter()
    for op, key, val in workload:
        if op == 0:
            cache.get(key)
        elif op == 1:
            cache.set(key, val)
        else:
            cache.delete(key)
    return time.perf_counter() - start


def run_suite() -> list[BenchmarkResult]:
    """Execute all workloads across all configured capacities."""
    workloads = (
        ("SET", _benchmark_set),
        ("GET", _benchmark_get),
        ("DELETE", _benchmark_delete),
        ("MIXED (70R/25W/5D)", _benchmark_mixed),
    )
    results: list[BenchmarkResult] = []

    for capacity in CAPACITIES:
        for name, fn in workloads:
            timings = [fn(capacity, OPERATIONS_PER_WORKLOAD) for _ in range(REPEATS)]
            mean_sec = statistics.mean(timings)
            avg_latency_us = (mean_sec / OPERATIONS_PER_WORKLOAD) * 1_000_000.0
            ops_per_sec = OPERATIONS_PER_WORKLOAD / mean_sec
            results.append(
                BenchmarkResult(
                    capacity=capacity,
                    workload=name,
                    total_operations=OPERATIONS_PER_WORKLOAD,
                    mean_time_sec=mean_sec,
                    avg_latency_us=avg_latency_us,
                    ops_per_sec=ops_per_sec,
                )
            )
    return results


def print_report(results: list[BenchmarkResult]) -> None:
    """Format benchmark results into a readable console table."""
    print("MiniRedis Cache Benchmark")
    print("=" * 84)
    print(
        f"Python: {platform.python_version()} | "
        f"OS: {platform.system()} {platform.release()} | "
        f"Arch: {platform.machine()}"
    )
    print(
        f"Operations per workload: {OPERATIONS_PER_WORKLOAD:,} | "
        f"Repeats per measurement: {REPEATS} | Seed: {RANDOM_SEED}"
    )
    print("-" * 84)
    header = (
        f"{'Capacity':>10} | {'Workload':<20} | {'Total Ops':>10} | "
        f"{'Time (s)':>10} | {'Avg Lat (us)':>12} | {'Ops / sec':>12}"
    )
    print(header)
    print("-" * 84)
    for row in results:
        print(
            f"{row.capacity:>10,} | {row.workload:<20} | "
            f"{row.total_operations:>10,} | {row.mean_time_sec:>10.4f} | "
            f"{row.avg_latency_us:>12.2f} | {row.ops_per_sec:>12,.0f}"
        )
    print("=" * 84)


if __name__ == "__main__":
    print_report(run_suite())
