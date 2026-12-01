# MiniRedis Architecture

## Overview

MiniRedis is structured with strict separation between the **in-memory cache engine** (`app/cache.py`), **data models** (`app/models.py`), **domain exceptions** (`app/exceptions.py`), and the **HTTP transport layer** (`app/routes.py`, `app/__init__.py`). This decoupling lets the cache engine be unit-tested, benchmarked, or embedded in a non-HTTP interface (such as a CLI or worker) without importing Flask.

## Component Diagram

```mermaid
flowchart TD
    Client["HTTP Client / curl / pytest"] -->|"JSON over HTTP"| FlaskApp["Flask App Factory (app/__init__.py)"]
    FlaskApp --> Routes["REST Blueprint (app/routes.py)"]
    Routes -->|"Handles HTTPException & MiniRedisError"| ErrorHandlers["Centralized Error Handlers"]
    Routes -->|"Thread-safe calls"| CacheEngine["Cache Engine (app/cache.py)"]
    CacheEngine -->|"Acquires threading.Lock"| OrderedDict["OrderedDict[str, CacheEntry]"]
    CacheEngine -->|"Monotonic clock checks"| Clock["time.monotonic()"]
    CacheEngine -->|"Tracks metrics"| Stats["CacheStats (app/models.py)"]
    Config["AppConfig (config.py)"] -->|"Capacity, Host, Port"| FlaskApp
```

## Module Responsibilities

| Module | Responsibility |
|---|---|
| `app/cache.py` | Core `Cache` class managing `OrderedDict` storage, LRU eviction, lazy TTL expiration, thread synchronization (`threading.Lock`), input validation, and statistics. |
| `app/models.py` | `@dataclass` definitions for `CacheEntry` (value + monotonic expiration/timestamps) and `CacheStats` (immutable telemetry snapshot). |
| `app/exceptions.py` | Typed exception hierarchy (`MiniRedisError`, `ValidationError`, `InvalidCapacityError`, `InvalidKeyError`, `InvalidValueError`, `InvalidTTLError`, `KeyNotFoundError`) mapped cleanly to HTTP status codes. |
| `app/routes.py` | Flask `Blueprint` implementing `/health`, `/api/keys`, `/api/keys/<key>`, `/api/keys/<key>/exists`, and `/api/stats`, plus centralized error handlers that hide internal tracebacks. |
| `app/__init__.py` | `create_app()` factory injecting configuration and a `Cache` instance into `app.extensions`. |
| `config.py` | Loads defaults (`CACHE_MAX_CAPACITY=100`, `DEFAULT_HOST="127.0.0.1"`, `DEFAULT_PORT=5000`) and validates environment variable overrides. |
| `run.py` | CLI entrypoint starting the threaded Flask development server. |

## Request & Concurrency Lifecycle

1. **Pre-lock validation**: Key type/blank checks, JSON-serializability validation, and TTL validation happen before acquiring `self._lock` so invalid requests fail fast without blocking other threads.
2. **Critical section**: Every cache operation (`set`, `get`, `get_or_raise`, `delete`, `exists`, `clear`, `keys`, `stats`) enters `with self._lock:` before reading or mutating `self._store` or any telemetry counter.
3. **Atomic expiration + cleanup**: If an entry's `expires_at <= now`, expiration detection, deletion from `_store`, and incrementing `_total_expirations` happen inside the same lock acquisition.
4. **O(1) LRU maintenance**:
   - Cache hits in `get` / `get_or_raise` call `self._store.move_to_end(key)`.
   - Updates in `set` overwrite the entry in place and call `self._store.move_to_end(key)` without evicting any key.
   - New insertions when `len(self._store) >= self._capacity` call `self._store.popitem(last=False)` to remove the least recently used entry in O(1) time.
