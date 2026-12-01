"""Flask REST API routes and centralized error handling for MiniRedis."""

from __future__ import annotations

from typing import Any

from flask import Blueprint, Flask, Response, current_app, jsonify, request
from werkzeug.exceptions import HTTPException

from app.cache import Cache
from app.exceptions import KeyNotFoundError, MiniRedisError, ValidationError

api_bp = Blueprint("miniredis", __name__)


def _get_cache() -> Cache:
    """Retrieve the configured Cache instance from Flask app extensions."""
    return current_app.extensions["miniredis_cache"]


def _error_response(message: str, code: str, status_code: int) -> tuple[Response, int]:
    """Build a standardized JSON error response without internal details."""
    return jsonify({"error": message, "code": code}), status_code


@api_bp.get("/")
def index() -> tuple[Response, int]:
    """Return service overview and available REST endpoints."""
    return (
        jsonify(
            {
                "service": "MiniRedis",
                "status": "running",
                "description": (
                    "Thread-safe in-memory key-value cache with LRU eviction "
                    "and TTL expiration."
                ),
                "endpoints": {
                    "health": "GET /health",
                    "set_key": "POST /api/keys",
                    "get_key": "GET /api/keys/{key}",
                    "delete_key": "DELETE /api/keys/{key}",
                    "key_exists": "GET /api/keys/{key}/exists",
                    "list_keys": "GET /api/keys",
                    "clear_keys": "DELETE /api/keys",
                    "stats": "GET /api/stats",
                },
            }
        ),
        200,
    )


@api_bp.get("/health")
def health_check() -> tuple[Response, int]:
    """Return service health status."""
    return jsonify({"status": "healthy", "service": "MiniRedis"}), 200


@api_bp.post("/api/keys")
def set_key() -> tuple[Response, int]:
    """Create or update a cache key with an optional TTL."""
    payload: Any = request.get_json(silent=True)
    if not isinstance(payload, dict):
        raise ValidationError(
            "Request body must be a valid JSON object.",
            error_code="INVALID_JSON",
        )

    if "key" not in payload:
        raise ValidationError(
            "Missing required field: 'key'.",
            error_code="MISSING_KEY",
        )
    if "value" not in payload:
        raise ValidationError(
            "Missing required field: 'value'.",
            error_code="MISSING_VALUE",
        )

    key = payload["key"]
    value = payload["value"]
    ttl = payload.get("ttl")

    created = _get_cache().set(key=key, value=value, ttl=ttl)
    status_code = 201 if created else 200
    return (
        jsonify(
            {
                "key": key,
                "value": value,
                "ttl": float(ttl) if ttl is not None else None,
                "created": created,
            }
        ),
        status_code,
    )


@api_bp.get("/api/keys")
def list_keys() -> tuple[Response, int]:
    """Return all currently active (non-expired) keys."""
    active_keys = _get_cache().keys()
    return jsonify({"keys": active_keys, "count": len(active_keys)}), 200


@api_bp.delete("/api/keys")
def clear_keys() -> tuple[Response, int]:
    """Clear all keys from the cache."""
    cleared = _get_cache().clear()
    return jsonify({"cleared": cleared, "message": "Cache cleared successfully."}), 200


@api_bp.get("/api/keys/<string:key>")
def get_key(key: str) -> tuple[Response, int]:
    """Retrieve the value for a single key, or 404 if missing/expired."""
    value = _get_cache().get_or_raise(key)
    return jsonify({"key": key, "value": value}), 200


@api_bp.delete("/api/keys/<string:key>")
def delete_key(key: str) -> tuple[Response, int]:
    """Delete a single key, or return 404 if missing/expired."""
    deleted = _get_cache().delete(key)
    if not deleted:
        raise KeyNotFoundError(key)
    return jsonify({"key": key, "deleted": True}), 200


@api_bp.get("/api/keys/<string:key>/exists")
def key_exists(key: str) -> tuple[Response, int]:
    """Check whether a key exists and has not expired."""
    exists = _get_cache().exists(key)
    return jsonify({"key": key, "exists": exists}), 200


@api_bp.get("/api/stats")
def get_stats() -> tuple[Response, int]:
    """Return current cache telemetry and statistics."""
    return jsonify(_get_cache().get_stats()), 200


def register_error_handlers(app: Flask) -> None:
    """Register centralized exception handlers on the Flask application."""

    @app.errorhandler(MiniRedisError)
    def handle_miniredis_error(exc: MiniRedisError) -> tuple[Response, int]:
        return _error_response(exc.message, exc.error_code, exc.status_code)

    @app.errorhandler(HTTPException)
    def handle_http_exception(exc: HTTPException) -> tuple[Response, int]:
        code = (exc.name or "HTTP_ERROR").upper().replace(" ", "_")
        return _error_response(exc.description or exc.name, code, exc.code or 500)

    @app.errorhandler(Exception)
    def handle_unexpected_error(_exc: Exception) -> tuple[Response, int]:
        return _error_response(
            "An unexpected internal error occurred.",
            "INTERNAL_SERVER_ERROR",
            500,
        )
