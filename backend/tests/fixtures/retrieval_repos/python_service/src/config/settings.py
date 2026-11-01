"""Environment-backed application settings."""
import os

JWT_SECRET = os.getenv("JWT_SECRET", "")
JWT_ISSUER = os.getenv("JWT_ISSUER", "sample-service")
JWT_AUDIENCE = os.getenv("JWT_AUDIENCE", "sample-client")
