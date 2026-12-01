# MiniRedis – Thread-Safe In-Memory Key-Value Cache

A lightweight Redis-inspired in-memory key-value database implemented from scratch in Python 3.12 and Flask. MiniRedis features **O(1) average-time LRU eviction**, **monotonic TTL expiration**, **thread-safe concurrent operations**, **runtime cache statistics**, **RESTful JSON APIs**, **automated unit/API/concurrency tests**, and **performance benchmarking**.

> **Scope Note:** MiniRedis is an educational, Redis-inspired caching engine built over HTTP/JSON. It does **not** claim feature parity with production Redis and does **not** implement the Redis Serialization Protocol (RESP).

---

## Table of Contents

- [Project Overview](#project-overview)
- [Problem Statement](#problem-statement)
- [Project Objectives](#project-objectives)
- [Features](#features)
- [Technology Stack](#technology-stack)
- [Architecture](#architecture)
- [Folder Structure](#folder-structure)
- [Installation](#installation)
- [Running the Server](#running-the-server)
- [API Documentation](#api-documentation)
- [Example Requests & Responses](#example-requests--responses)
- [Core Algorithms & Design](#core-algorithms--design)
- [Complexity Analysis](#complexity-analysis)
- [Testing](#testing)
- [Benchmarking](#benchmarking)
- [Limitations](#limitations)
- [Future Improvements](#future-improvements)

---

## Project Overview

In-memory caches sit on the critical path of low-latency backend systems to absorb expensive database or network lookups. MiniRedis implements a bounded, thread-safe in-memory key-value store with deterministic Least Recently Used (LRU) eviction, lazy Time-To-Live (TTL) expiration using monotonic time, and real-time operational telemetry exposed through a clean Flask REST API.

## Problem Statement

Unbounded in-memory dictionaries grow until they exhaust host RAM, naive wall-clock TTL checks break under system clock adjustments, and unprotected shared dictionaries corrupt state or miscount metrics under concurrent requests. MiniRedis solves these challenges cleanly in a decoupled, interview-ready Python architecture.

## Project Objectives

- Build a modular, framework-independent `Cache` engine (`app/cache.py`) separated from the HTTP transport layer (`app/routes.py`).
- Guarantee **O(1)** average-time `GET`, `SET`, `DELETE`, `EXISTS`, and LRU eviction using `collections.OrderedDict`.
- Support optional per-key TTL expiration using `time.monotonic()` with atomic check-and-delete semantics.
- Guarantee thread-safe reads, writes, evictions, expirations, and telemetry updates via `threading.Lock`.
- Validate the system with deterministic unit tests, Flask integration tests, multithreaded stress tests, and reproducible benchmarks.

## Features

- **In-Memory Key-Value Storage:** `SET`, `GET`, `DELETE`, `EXISTS`, `CLEAR`, and `KEYS` supporting string keys and JSON-serializable values (including `null`, numbers, booleans, lists, and nested objects).
- **LRU Cache Eviction:** Automatic eviction of the least recently used entry when capacity is reached; reads and in-place updates promote keys to most recently used (MRU) without unnecessary eviction.
- **TTL Expiration:** Optional strictly positive TTL (`ttl > 0`) per key using `time.monotonic()`, lazy cleanup on access, and atomic expiration tracking.
- **Thread Safety:** All shared state and statistics counters are protected by a `threading.Lock` with validation performed outside the critical section.
- **Operational Telemetry:** Tracks `total_gets`, `cache_hits`, `cache_misses`, `total_sets`, `total_deletes`, `total_evictions`, `total_expirations`, `current_size`, `capacity`, and `hit_ratio`.
- **REST API & Centralized Error Handling:** Clean HTTP status codes (`200`, `201`, `400`, `404`, `405`, `500`) with structured JSON error payloads that never expose internal stack traces.
- **CI Integration:** GitHub Actions workflow running `pytest` on every push and pull request targeting `main`.

## Technology Stack

- **Language:** Python 3.11+ (verified on Python 3.12.5)
- **Web Framework:** Flask 3.x
- **Core Standard Library:** `collections.OrderedDict`, `threading.Lock`, `time.monotonic`, `time.perf_counter`, `statistics`, `dataclasses`, `json`
- **Testing:** `pytest` + Flask test client + `threading.Barrier`
- **CI/CD & Containerization:** GitHub Actions, Docker

## Architecture

```mermaid
flowchart TD
    Client["HTTP Client / curl / Test Client"] -->|"JSON over HTTP"| Flask["Flask App Factory (app/__init__.py)"]
    Flask --> Routes["REST Blueprint (app/routes.py)"]
    Routes -->|"Typed exceptions"| Errors["Centralized Error Handlers"]
    Routes -->|"Calls Cache API"| Cache["Cache Engine (app/cache.py)"]
    Cache -->|"Acquires threading.Lock"| Store["OrderedDict[str, CacheEntry]"]
    Cache -->|"Elapsed time"| Clock["time.monotonic()"]
    Cache -->|"Snapshots metrics"| Stats["CacheStats (app/models.py)"]
    Config["AppConfig (config.py)"] -->|"Capacity / Host / Port"| Flask
```

Further architectural details and trade-offs are documented in:
- [`docs/architecture.md`](docs/architecture.md)
- [`docs/design-decisions.md`](docs/design-decisions.md)

## Folder Structure

```text
miniredis-thread-safe-cache/
├── .github/
│   └── workflows/
│       └── ci.yml
├── app/
│   ├── __init__.py
│   ├── cache.py
│   ├── exceptions.py
│   ├── models.py
│   └── routes.py
├── benchmarks/
│   └── benchmark.py
├── docs/
│   ├── architecture.md
│   └── design-decisions.md
├── tests/
│   ├── __init__.py
│   ├── test_api.py
│   ├── test_cache.py
│   └── test_concurrency.py
├── .gitignore
├── config.py
├── Dockerfile
├── LICENSE
├── README.md
├── requirements.txt
└── run.py
```

## Installation

1. **Clone the repository**

   ```bash
   git clone https://github.com/Babysree0805/miniredis-thread-safe-cache.git
   cd miniredis-thread-safe-cache
   ```

2. **Create and activate a virtual environment**

   On Windows (PowerShell):

   ```powershell
   python -m venv venv
   .\venv\Scripts\Activate.ps1
   ```

   On macOS / Linux:

   ```bash
   python3 -m venv venv
   source venv/bin/activate
   ```

3. **Install dependencies**

   ```bash
   pip install -r requirements.txt
   ```

## Running the Server

Start the Flask server with default configuration (`capacity=100`, `host=127.0.0.1`, `port=5000`):

```bash
python run.py
```

Configure capacity, host, or port via environment variables:

```powershell
# Windows PowerShell
$env:MINIREDIS_CAPACITY="500"
$env:MINIREDIS_PORT="8080"
python run.py
```

```bash
# macOS / Linux
MINIREDIS_CAPACITY=500 MINIREDIS_PORT=8080 python run.py
```

## API Documentation

| Method | Endpoint | Description | Success Status |
|---|---|---|---|
| `GET` | `/` | Service overview and endpoint index | `200 OK` |
| `GET` | `/health` | Service health check | `200 OK` |
| `POST` | `/api/keys` | Create or update a key (optional `ttl`) | `201 Created` / `200 OK` |
| `GET` | `/api/keys/{key}` | Retrieve value for a key | `200 OK` |
| `DELETE` | `/api/keys/{key}` | Delete a specific key | `200 OK` |
| `GET` | `/api/keys/{key}/exists` | Check if a key is active | `200 OK` |
| `GET` | `/api/keys` | List all active (non-expired) keys | `200 OK` |
| `DELETE` | `/api/keys` | Clear all keys from the cache | `200 OK` |
| `GET` | `/api/stats` | Retrieve cache statistics | `200 OK` |

**Error Responses:**
- `400 Bad Request`: Malformed JSON, missing `key`/`value` field, blank/non-string key, non-JSON-serializable value, or invalid TTL (`ttl <= 0`, boolean, non-numeric, `NaN`/`Infinity`).
- `404 Not Found`: Key does not exist or has expired.
- `405 Method Not Allowed`: Unsupported HTTP method.
- `500 Internal Server Error`: Safe generic JSON message with no stack trace exposure.

## Example Requests & Responses

**Health Check**

```bash
curl http://127.0.0.1:5000/health
```

```json
{
  "service": "MiniRedis",
  "status": "healthy"
}
```

**Set Key with Optional TTL**

```bash
curl -X POST http://127.0.0.1:5000/api/keys \
  -H "Content-Type: application/json" \
  -d '{"key": "username", "value": "Baby Sree", "ttl": 60}'
```

```json
{
  "created": true,
  "key": "username",
  "ttl": 60.0,
  "value": "Baby Sree"
}
```

**Get Key**

```bash
curl http://127.0.0.1:5000/api/keys/username
```

```json
{
  "key": "username",
  "value": "Baby Sree"
}
```

**Check Existence**

```bash
curl http://127.0.0.1:5000/api/keys/username/exists
```

```json
{
  "exists": true,
  "key": "username"
}
```

**List Active Keys**

```bash
curl http://127.0.0.1:5000/api/keys
```

```json
{
  "count": 1,
  "keys": ["username"]
}
```

**Get Cache Statistics**

```bash
curl http://127.0.0.1:5000/api/stats
```

```json
{
  "cache_hits": 1,
  "cache_misses": 0,
  "capacity": 100,
  "current_size": 1,
  "hit_ratio": 1.0,
  "total_deletes": 0,
  "total_evictions": 0,
  "total_expirations": 0,
  "total_gets": 1,
  "total_sets": 1
}
```

**Delete Key & Clear Cache**

```bash
curl -X DELETE http://127.0.0.1:5000/api/keys/username
curl -X DELETE http://127.0.0.1:5000/api/keys
```

## Core Algorithms & Design

### 1. LRU Eviction Algorithm

MiniRedis uses `collections.OrderedDict`, which pairs a hash table with an internal doubly-linked list to preserve access order in **O(1)** average time:

- The **front** (`last=False`) holds the **Least Recently Used (LRU)** entry.
- The **back** (`last=True`) holds the **Most Recently Used (MRU)** entry.
- On `GET` hit or `SET` update, `move_to_end(key)` promotes the entry to the MRU end without triggering eviction.
- On inserting a new key when `len(store) == capacity`, `popitem(last=False)` evicts the LRU entry in O(1) time.

**Example (`capacity = 3`):**

1. `SET A 10` -> Order (LRU -> MRU): `[A]`
2. `SET B 20` -> Order (LRU -> MRU): `[A, B]`
3. `SET C 30` -> Order (LRU -> MRU): `[A, B, C]`
4. `GET A` -> Promotes `A` to MRU: `[B, C, A]`
5. `SET D 40` -> Capacity reached; `B` (at LRU head) is evicted: `[C, A, D]`

Result: `A = 10`, `C = 30`, `D = 40`, and `B` has been evicted.

### 2. TTL Expiration

- Every key accepts an optional `ttl` in seconds (`ttl > 0`; `0` and negative values are rejected with `InvalidTTLError` rather than silently disabling expiration).
- Expiration timestamps are computed as `expires_at = time.monotonic() + ttl`. Using `time.monotonic()` prevents wall-clock shifts (NTP sync or manual clock changes) from corrupting expiration windows.
- Expiration is enforced **lazily** on `GET`, `EXISTS`, `DELETE`, `KEYS`, `stats`, and when popping an LRU entry during `SET`. Updating a key replaces its TTL (or clears it if `ttl=None`).

### 3. Thread Synchronization & Statistics Semantics

- All reads and writes to `_store` and telemetry counters execute inside a single `threading.Lock` (`with self._lock:`).
- Without synchronization, concurrent threads could interleave a `GET` expiration check and deletion, overwrite `OrderedDict` links mid-mutation, or lose counter increments under read-modify-write races.
- Input validation (key type/blank check, JSON serializability, TTL range) is performed **before** acquiring the lock to keep critical sections short.
- **`CLEAR` behavior:** `clear()` removes all keys (`current_size` resets to `0`) while preserving cumulative lifetime counters (`total_gets`, `cache_hits`, `cache_misses`, `total_sets`, `total_deletes`, `total_evictions`, `total_expirations`), matching Redis `FLUSHDB`/`INFO` semantics.

## Complexity Analysis

| Operation | Average Time Complexity | Notes |
|---|---|---|
| `SET` | **O(1)** | Hash lookup/insert + `move_to_end` / `popitem(last=False)`. Complex nested values also incur serialization validation proportional to value size. |
| `GET` | **O(1)** | Hash lookup + monotonic expiration check + `move_to_end`. |
| `DELETE` | **O(1)** | Hash pop + monotonic expiration check. |
| `EXISTS` | **O(1)** | Hash lookup + lazy delete if expired. |
| `LRU Eviction` | **O(1)** | `OrderedDict.popitem(last=False)`. |
| `CLEAR` | **O(n)** | Clears `n` entries from the underlying `OrderedDict`. |
| `KEYS` / `STATS` | **O(n)** | Scans `n` stored entries to purge expired keys so stale entries are never exposed. |

*Note:* Lazy expiration keeps `GET` and `SET` average-case O(1), while operations that sweep expired keys (`KEYS`, `STATS`) scale linearly with the number of currently stored entries `n` (bounded by `capacity`).

## Testing

Run the full automated test suite (unit tests, Flask REST API tests, and multithreaded concurrency tests):

```bash
pytest -v
```

Test modules:
- `tests/test_cache.py` — Core CRUD, LRU ordering, deterministic TTL tests via `FakeClock`, validation rules, and telemetry accuracy.
- `tests/test_api.py` — All REST endpoints, HTTP status codes, malformed payloads, `null` value handling, and centralized error handling.
- `tests/test_concurrency.py` — Synchronized multithreaded stress tests (`threading.Barrier`) verifying capacity bounds and counter invariants.

## Benchmarking

Run the reproducible benchmark suite across capacities `100`, `1,000`, and `10,000`:

```bash
python benchmarks/benchmark.py
```

### Measured Benchmark Results

Observed on **Python 3.12.5 | Windows 11 | AMD64** (20,000 operations per workload, mean across 3 repeats, seed `42`; results depend on host CPU and Python runtime):

| Capacity | Workload | Total Ops | Mean Time (s) | Avg Latency (us) | Ops / sec |
|---:|---|---:|---:|---:|---:|
| 100 | `SET` | 20,000 | 0.0970 | 4.85 | 206,131 |
| 100 | `GET` | 20,000 | 0.0386 | 1.93 | 518,538 |
| 100 | `DELETE` | 20,000 | 0.0249 | 1.24 | 804,269 |
| 100 | `MIXED (70R/25W/5D)` | 20,000 | 0.0537 | 2.69 | 372,192 |
| 1,000 | `SET` | 20,000 | 0.0839 | 4.19 | 238,485 |
| 1,000 | `GET` | 20,000 | 0.0525 | 2.63 | 380,829 |
| 1,000 | `DELETE` | 20,000 | 0.0246 | 1.23 | 814,433 |
| 1,000 | `MIXED (70R/25W/5D)` | 20,000 | 0.0557 | 2.79 | 358,787 |
| 10,000 | `SET` | 20,000 | 0.1225 | 6.12 | 163,324 |
| 10,000 | `GET` | 20,000 | 0.0614 | 3.07 | 325,923 |
| 10,000 | `DELETE` | 20,000 | 0.0296 | 1.48 | 674,863 |
| 10,000 | `MIXED (70R/25W/5D)` | 20,000 | 0.0606 | 3.03 | 330,005 |

## Limitations

- **Single-Process In-Memory Only:** Data is not persisted to disk (no RDB/AOF) and is lost when the process stops.
- **Coarse-Grained Locking:** A single `threading.Lock` serializes concurrent cache access; under heavy multi-core contention, lock striping would improve scaling.
- **Lazy Expiration Memory Retention:** Unaccessed expired keys remain in memory until evicted by LRU or swept by `KEYS` / `STATS`.
- **No RESP Protocol / Clustering:** Exposes an HTTP/JSON REST API rather than Redis's TCP RESP protocol or distributed sharding.

## Future Improvements

- **Active Probabilistic TTL Expiration:** Periodic background sampling (similar to Redis's active expire cycle) to bound stale memory usage.
- **Sharded / Striped Locking:** Partition key space across `N` independent lock-protected shards to reduce contention.
- **Optional Snapshot / AOF Persistence:** Periodic or append-only durability for restart recovery.
- **Production WSGI Server:** Run behind `waitress` or `gunicorn` for production-grade HTTP concurrency.
