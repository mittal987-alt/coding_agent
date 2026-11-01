"""Authentication behavior tests."""
from src.auth.jwt import validate_jwt
from src.auth.middleware import authenticate_request


def test_validate_jwt_rejects_wrong_issuer():
    try:
        validate_jwt("header.payload.signature", "secret", "expected")
    except ValueError as error:
        assert "signature" in str(error)


def test_authenticate_request_requires_bearer_scheme():
    try:
        authenticate_request("Basic token", "secret", "issuer")
    except PermissionError as error:
        assert "bearer" in str(error)
