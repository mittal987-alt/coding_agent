"""Authentication middleware for HTTP requests."""
from src.auth.jwt import validate_jwt


def authenticate_request(authorization: str, secret: str, issuer: str) -> dict[str, str]:
    """Validate the bearer token from the Authorization header."""
    scheme, token = authorization.split(" ", 1)
    if scheme.lower() != "bearer":
        raise PermissionError("bearer token required")
    return validate_jwt(token, secret, issuer)
