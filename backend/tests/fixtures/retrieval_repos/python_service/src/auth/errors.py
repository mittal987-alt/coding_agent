"""Authentication error response helpers."""


def unauthorized(message: str = "authentication required") -> dict[str, str]:
    return {"error": message, "status": "401"}


def forbidden(message: str = "permission denied") -> dict[str, str]:
    return {"error": message, "status": "403"}
