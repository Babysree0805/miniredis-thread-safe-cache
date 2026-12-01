"""Flask application factory for the MiniRedis service."""

from __future__ import annotations

from typing import Any

from flask import Flask

from app.cache import Cache
from app.routes import api_bp, register_error_handlers
from config import AppConfig


def create_app(
    cache: Cache | None = None,
    config_overrides: dict[str, Any] | None = None,
) -> Flask:
    """Create and configure the MiniRedis Flask application."""
    app = Flask(__name__)
    app_config = AppConfig.from_env()

    app.config["CACHE_MAX_CAPACITY"] = app_config.cache_max_capacity
    if config_overrides:
        app.config.update(config_overrides)

    cache_instance = (
        cache
        if cache is not None
        else Cache(capacity=app.config["CACHE_MAX_CAPACITY"])
    )
    app.extensions["miniredis_cache"] = cache_instance

    app.register_blueprint(api_bp)
    register_error_handlers(app)
    return app
