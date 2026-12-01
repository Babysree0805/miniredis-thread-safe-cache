"""Custom domain and HTTP exceptions for MiniRedis."""

from __future__ import annotations


class MiniRedisError(Exception):
    """Base exception for all MiniRedis domain and API errors."""

    status_code: int = 500
    error_code: str = "INTERNAL_ERROR"

    def __init__(
        self,
        message: str,
        status_code: int | None = None,
        error_code: str | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        if status_code is not None:
            self.status_code = status_code
        if error_code is not None:
            self.error_code = error_code


class ValidationError(MiniRedisError):
    """Raised when input arguments or request payloads fail validation."""

    status_code = 400
    error_code = "VALIDATION_ERROR"


class InvalidCapacityError(ValidationError):
    """Raised when cache capacity is not a strictly positive integer."""

    error_code = "INVALID_CAPACITY"


class InvalidKeyError(ValidationError):
    """Raised when a cache key is missing, non-string, or blank."""

    error_code = "INVALID_KEY"


class InvalidValueError(ValidationError):
    """Raised when a cache value is not JSON-serializable."""

    error_code = "INVALID_VALUE"


class InvalidTTLError(ValidationError):
    """Raised when a TTL value is not a strictly positive finite number."""

    error_code = "INVALID_TTL"


class KeyNotFoundError(MiniRedisError):
    """Raised when a requested key does not exist or has expired."""

    status_code = 404
    error_code = "KEY_NOT_FOUND"

    def __init__(self, key: str) -> None:
        super().__init__(f"Key '{key}' does not exist or has expired.")
        self.key = key
