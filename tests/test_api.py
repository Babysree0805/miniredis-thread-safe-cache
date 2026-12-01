"""REST API integration tests using Flask's test client."""

from __future__ import annotations

import pytest

from app import create_app
from app.cache import Cache


class FakeClock:
    """Deterministic clock for API TTL tests."""

    def __init__(self, initial: float = 100.0) -> None:
        self.now = initial

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


@pytest.fixture()
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture()
def client(clock: FakeClock):
    cache = Cache(capacity=3, time_func=clock)
    app = create_app(cache=cache)
    app.config["TESTING"] = True
    return app.test_client()


def test_root_index(client) -> None:
    resp = client.get("/")
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["service"] == "MiniRedis"
    assert data["status"] == "running"
    assert "/health" in data["endpoints"]["health"]
    assert "/api/stats" in data["endpoints"]["stats"]


def test_health_check(client) -> None:
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.get_json() == {"status": "healthy", "service": "MiniRedis"}


def test_post_create_and_update_key(client) -> None:
    create_resp = client.post(
        "/api/keys",
        json={"key": "username", "value": "Baby Sree", "ttl": 60},
    )
    assert create_resp.status_code == 201
    assert create_resp.get_json()["created"] is True

    update_resp = client.post(
        "/api/keys",
        json={"key": "username", "value": "Vardhan"},
    )
    assert update_resp.status_code == 200
    assert update_resp.get_json()["created"] is False


def test_post_and_get_null_value(client) -> None:
    resp = client.post("/api/keys", json={"key": "nullable", "value": None})
    assert resp.status_code == 201

    get_resp = client.get("/api/keys/nullable")
    assert get_resp.status_code == 200
    assert get_resp.get_json() == {"key": "nullable", "value": None}


def test_get_key_and_ttl_expiration(client, clock: FakeClock) -> None:
    client.post("/api/keys", json={"key": "otp", "value": 9876, "ttl": 5})

    ok_resp = client.get("/api/keys/otp")
    assert ok_resp.status_code == 200
    assert ok_resp.get_json() == {"key": "otp", "value": 9876}

    clock.advance(5.0)
    expired_resp = client.get("/api/keys/otp")
    assert expired_resp.status_code == 404
    assert expired_resp.get_json()["code"] == "KEY_NOT_FOUND"


def test_delete_key_and_missing_key(client) -> None:
    client.post("/api/keys", json={"key": "k1", "value": "v1"})

    del_resp = client.delete("/api/keys/k1")
    assert del_resp.status_code == 200
    assert del_resp.get_json() == {"key": "k1", "deleted": True}

    missing_resp = client.delete("/api/keys/k1")
    assert missing_resp.status_code == 404
    assert missing_resp.get_json()["code"] == "KEY_NOT_FOUND"


def test_exists_endpoint(client, clock: FakeClock) -> None:
    client.post("/api/keys", json={"key": "session", "value": "active", "ttl": 3})

    assert client.get("/api/keys/session/exists").get_json() == {
        "key": "session",
        "exists": True,
    }
    clock.advance(4.0)
    assert client.get("/api/keys/session/exists").get_json() == {
        "key": "session",
        "exists": False,
    }
    assert client.get("/api/keys/unknown/exists").get_json() == {
        "key": "unknown",
        "exists": False,
    }


def test_stats_endpoint(client) -> None:
    client.post("/api/keys", json={"key": "a", "value": 1})
    client.get("/api/keys/a")
    client.get("/api/keys/missing")

    resp = client.get("/api/stats")
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["total_sets"] == 1
    assert data["total_gets"] == 2
    assert data["cache_hits"] == 1
    assert data["cache_misses"] == 1
    assert data["current_size"] == 1
    assert data["capacity"] == 3
    assert data["hit_ratio"] == 0.5


def test_list_keys_excludes_expired_and_clear_cache(client, clock: FakeClock) -> None:
    client.post("/api/keys", json={"key": "live", "value": 1})
    client.post("/api/keys", json={"key": "temp", "value": 2, "ttl": 2})

    clock.advance(3.0)
    list_resp = client.get("/api/keys")
    assert list_resp.status_code == 200
    assert list_resp.get_json() == {"keys": ["live"], "count": 1}

    clear_resp = client.delete("/api/keys")
    assert clear_resp.status_code == 200
    assert clear_resp.get_json()["cleared"] == 1
    assert client.get("/api/keys").get_json() == {"keys": [], "count": 0}


@pytest.mark.parametrize(
    "raw_body,content_type",
    [
        ("{invalid json", "application/json"),
        ("[]", "application/json"),
        ('"just a string"', "application/json"),
        ("", "text/plain"),
    ],
)
def test_invalid_json_payloads_return_400(client, raw_body: str, content_type: str) -> None:
    resp = client.post("/api/keys", data=raw_body, content_type=content_type)
    assert resp.status_code == 400
    assert resp.get_json()["code"] == "INVALID_JSON"


@pytest.mark.parametrize(
    "payload,expected_code",
    [
        ({"value": "v"}, "MISSING_KEY"),
        ({"key": "k"}, "MISSING_VALUE"),
        ({"key": "", "value": "v"}, "INVALID_KEY"),
        ({"key": "   ", "value": "v"}, "INVALID_KEY"),
        ({"key": 123, "value": "v"}, "INVALID_KEY"),
        ({"key": "k", "value": "v", "ttl": 0}, "INVALID_TTL"),
        ({"key": "k", "value": "v", "ttl": -5}, "INVALID_TTL"),
        ({"key": "k", "value": "v", "ttl": True}, "INVALID_TTL"),
        ({"key": "k", "value": "v", "ttl": "10"}, "INVALID_TTL"),
    ],
)
def test_validation_errors_return_400(client, payload: dict, expected_code: str) -> None:
    resp = client.post("/api/keys", json=payload)
    assert resp.status_code == 400
    body = resp.get_json()
    assert body["code"] == expected_code
    assert "error" in body


def test_nonexistent_key_and_method_not_allowed(client) -> None:
    not_found = client.get("/api/keys/does_not_exist")
    assert not_found.status_code == 404

    wrong_method = client.put("/health")
    assert wrong_method.status_code == 405
    assert wrong_method.get_json()["code"] == "METHOD_NOT_ALLOWED"


def test_unexpected_internal_error_does_not_leak_traceback() -> None:
    class BrokenCache(Cache):
        def get_or_raise(self, key: str):
            raise RuntimeError("sensitive internal DB detail")

    app = create_app(cache=BrokenCache(capacity=5))
    client = app.test_client()
    resp = client.get("/api/keys/any")
    assert resp.status_code == 500
    body = resp.get_json()
    assert body == {
        "error": "An unexpected internal error occurred.",
        "code": "INTERNAL_SERVER_ERROR",
    }
    assert "sensitive" not in str(body)
