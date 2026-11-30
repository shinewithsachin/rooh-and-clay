class AppError(Exception):
    """An expected error that maps to a JSON response: {"error": {"code", "message", "fields"?}}."""

    def __init__(self, status: int, code: str, message: str, fields: list[dict] | None = None) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.fields = fields or []


def bad_request(message: str) -> AppError:
    return AppError(400, "BAD_REQUEST", message)


def field_error(path: str, message: str) -> AppError:
    """A validation error tied to one form field, so the storefront can highlight it."""
    return AppError(400, "VALIDATION_FAILED", message, fields=[{"path": path, "message": message}])


def unauthorized(message: str = "Please sign in to continue", code: str = "UNAUTHORIZED") -> AppError:
    return AppError(401, code, message)


def forbidden(message: str = "You do not have access to this resource") -> AppError:
    return AppError(403, "FORBIDDEN", message)


def not_found(message: str = "Not found") -> AppError:
    return AppError(404, "NOT_FOUND", message)


def conflict(message: str) -> AppError:
    return AppError(409, "CONFLICT", message)


def rate_limited() -> AppError:
    return AppError(429, "RATE_LIMITED", "Too many requests, please slow down and try again shortly")
