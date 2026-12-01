# Design Decisions & Trade-offs

## 1. `collections.OrderedDict` for O(1) LRU Eviction

- **Choice**: Use Python's `collections.OrderedDict` rather than combining a plain `dict` with a custom doubly-linked list.
- **Rationale**: In CPython, `OrderedDict` is implemented in C as a hash table layered with a doubly-linked list. It provides O(1) average-time lookup, `move_to_end(key)` to mark a key as Most Recently Used (MRU), and `popitem(last=False)` to evict the Least Recently Used (LRU) entry. This minimizes custom pointer bugs while preserving textbook O(1) LRU semantics.
- **Alternative considered**: A custom `Node` + doubly-linked list + `dict` in pure Python, which adds boilerplate and slower interpreter overhead for no asymptotic gain.

## 2. `time.monotonic()` vs. `time.time()`

- **Choice**: Use `time.monotonic()` (injected via `time_func` for deterministic tests) for all TTL calculations.
- **Rationale**: Wall-clock time (`time.time()`) can jump forward or backward due to NTP synchronization, daylight saving adjustments, or manual clock changes. `time.monotonic()` guarantees non-decreasing elapsed time, preventing keys from expiring prematurely or surviving indefinitely after clock skew.

## 3. Lazy TTL Expiration vs. Background Reaper Thread

- **Choice**: Lazy expiration on access (`get`, `exists`, `delete`, `keys`, `stats`), plus checking if an LRU-evicted entry had already expired during `set`.
- **Rationale**:
  - Avoids background thread lifecycle management, shutdown hooks, and periodic lock contention.
  - Keeps `GET` and `SET` average complexity O(1).
  - Satisfies correctness guarantees: expired entries are never returned to clients and are excluded from `KEYS` and `current_size` in `stats`.
- **Trade-off**: Expired keys that are never accessed again remain in memory until either evicted via LRU or swept by `keys()` / `stats()`. Production Redis solves this with periodic probabilistic sampling (`ACTIVE_EXPIRE_CYCLE`), which is noted as a future improvement.

## 4. Coarse-Grained `threading.Lock` Synchronization

- **Choice**: Protect the entire `Cache` state (`_store` and all statistics counters) with a single `threading.Lock`.
- **Rationale**:
  - Guarantees linearizable, atomic state transitions (especially checking TTL + deleting an expired key + updating hit/miss/expiration counters).
  - Zero risk of lock-ordering deadlocks.
  - Under CPython's GIL, a single short critical section per O(1) operation has very low overhead and keeps the locking model straightforward to reason about and explain.
- **Trade-off**: All threads serialize on one lock. Under heavy multi-core workloads in free-threaded runtimes (or C/Rust ports), key-space sharding (striped locks) would scale throughput further.

## 5. Strict Validation Rules (Keys, Values, `ttl=0`)

- **Blank/non-string keys**: Rejected with `InvalidKeyError` (HTTP 400).
- **`ttl <= 0` (including `ttl=0`)**: Rejected with `InvalidTTLError` (HTTP 400). In Python, treating `if ttl:` naively would silently turn `ttl=0` into "no expiration". Rejecting `ttl <= 0` matches Redis's `EX 0` behavior and avoids silent misconfiguration.
- **JSON validation fast path**: Primitive immutable JSON types (`str`, `int`, `bool`, `None`) are validated in O(1) without calling `json.dumps()`, finite `float` values are checked with `math.isfinite()`, and nested containers (`list`, `dict`) fall back to `json.dumps(..., allow_nan=False)`.

## 6. `CLEAR` Statistics Semantics

- **Choice**: `clear()` removes all entries from `_store` (setting `current_size` to `0`) while preserving cumulative lifetime counters (`total_gets`, `cache_hits`, `cache_misses`, `total_sets`, `total_deletes`, `total_evictions`, `total_expirations`).
- **Rationale**: Matches Redis `FLUSHDB` / `INFO stats` semantics so operators retain historical telemetry across cache flushes.

## 7. `get()` vs. `get_or_raise()` for `null` Values

- **Choice**: `Cache.get(key, default=None)` returns `default` when missing (ergonomic for Python callers), while `Cache.get_or_raise(key)` raises `KeyNotFoundError` when missing/expired.
- **Rationale**: Allows the REST API (`GET /api/keys/{key}`) to distinguish between a missing key (HTTP 404) and a key whose stored JSON value is legitimately `null` (HTTP 200 `{"key": "...", "value": null}`), without duplicating lookup logic.
