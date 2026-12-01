"""Entrypoint to launch the MiniRedis Flask server."""

from __future__ import annotations

from app import create_app
from config import AppConfig


def main() -> None:
    """Load runtime configuration and start the threaded Flask server."""
    cfg = AppConfig.from_env()
    app = create_app()
    app.run(host=cfg.host, port=cfg.port, debug=cfg.debug, threaded=True)


if __name__ == "__main__":
    main()
