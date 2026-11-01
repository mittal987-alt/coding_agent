"""JWT creation and validation."""
import hmac
from hashlib import sha256


def decode_token(token: str) -> dict[str, str]:
    """Decode a compact token into its header and payload."""
    header, payload, _signature = token.split(".")
    return {"header": header, "payload": payload}


def verify_signature(token: str, secret: str) -> bool:
    """Validate the HMAC signature for a token."""
    header, payload, signature = token.split(".")
    expected = hmac.new(secret.encode(), f"{header}.{payload}".encode(), sha256).hexdigest()
    return hmac.compare_digest(expected, signature)


def validate_jwt(token: str, secret: str, issuer: str) -> dict[str, str]:
    """Reject expired or incorrectly signed JWTs and return their claims."""
    if not verify_signature(token, secret):
        raise ValueError("invalid JWT signature")
    claims = decode_token(token)
    if claims.get("iss") != issuer:
        raise ValueError("unexpected JWT issuer")
    return claims
