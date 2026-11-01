"""Password hashing and verification."""
from hashlib import scrypt


def hash_password(password: str, salt: bytes) -> bytes:
    return scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1)


def verify_password(password: str, salt: bytes, expected: bytes) -> bool:
    return hash_password(password, salt) == expected
