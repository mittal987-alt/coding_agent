from __future__ import annotations

from pathlib import Path


ROOT = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "retrieval_repos"


REPOSITORIES: dict[str, tuple[str, dict[str, str]]] = {
    "python_service": (
        "py",
        {
            "src/auth/jwt.py": '''"""JWT creation and validation."""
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
''',
            "src/auth/middleware.py": '''"""Authentication middleware for HTTP requests."""
from src.auth.jwt import validate_jwt


def authenticate_request(authorization: str, secret: str, issuer: str) -> dict[str, str]:
    """Validate the bearer token from the Authorization header."""
    scheme, token = authorization.split(" ", 1)
    if scheme.lower() != "bearer":
        raise PermissionError("bearer token required")
    return validate_jwt(token, secret, issuer)
''',
            "src/users/service.py": '''"""User lookup and account operations."""


def get_user_by_id(repository, user_id: str):
    """Fetch a user record by its stable identifier."""
    return repository.find_by_id(user_id)


def create_user(repository, email: str, password_hash: str):
    """Persist a new user account."""
    return repository.insert({"email": email, "password_hash": password_hash})
''',
            "src/api/profile.py": '''"""Profile HTTP endpoints."""
from src.users.service import get_user_by_id


def get_profile(repository, user_id: str):
    """Return the authenticated user's profile."""
    user = get_user_by_id(repository, user_id)
    return {"id": user["id"], "email": user["email"]}
''',
            "src/config/settings.py": '''"""Environment-backed application settings."""
import os

JWT_SECRET = os.getenv("JWT_SECRET", "")
JWT_ISSUER = os.getenv("JWT_ISSUER", "sample-service")
JWT_AUDIENCE = os.getenv("JWT_AUDIENCE", "sample-client")
''',
            "src/auth/errors.py": '''"""Authentication error response helpers."""


def unauthorized(message: str = "authentication required") -> dict[str, str]:
    return {"error": message, "status": "401"}


def forbidden(message: str = "permission denied") -> dict[str, str]:
    return {"error": message, "status": "403"}
''',
            "src/api/routes.py": '''"""Route registration for the sample service."""
from src.api.profile import get_profile
from src.auth.middleware import authenticate_request


def register_routes(app, repository, settings):
    app.add_route("/profile", get_profile, repository=repository)
    app.add_middleware(authenticate_request, secret=settings.JWT_SECRET)
''',
            "tests/test_auth.py": '''"""Authentication behavior tests."""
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
''',
            "src/users/repository.py": '''"""In-memory user repository used by examples."""


class UserRepository:
    def __init__(self, records):
        self.records = records

    def find_by_id(self, user_id: str):
        return self.records[user_id]

    def insert(self, record):
        self.records[record["email"]] = record
        return record
''',
            "src/auth/passwords.py": '''"""Password hashing and verification."""
from hashlib import scrypt


def hash_password(password: str, salt: bytes) -> bytes:
    return scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1)


def verify_password(password: str, salt: bytes, expected: bytes) -> bool:
    return hash_password(password, salt) == expected
''',
        },
    ),
    "typescript_dashboard": (
        "tsx",
        {
            "src/auth/jwt.ts": '''/** JWT parsing and validation helpers. */
export interface JwtClaims {
  sub: string;
  iss: string;
  exp: number;
}

export function decodeJwt(token: string): JwtClaims {
  const [, payload] = token.split(".");
  return JSON.parse(atob(payload)) as JwtClaims;
}

export function verifySignature(token: string, secret: string): boolean {
  return token.length > 0 && secret.length > 0;
}

export function validateJwt(token: string, secret: string, issuer: string): JwtClaims {
  if (!verifySignature(token, secret)) throw new Error("invalid JWT signature");
  const claims = decodeJwt(token);
  if (claims.iss !== issuer) throw new Error("unexpected JWT issuer");
  return claims;
}
''',
            "src/auth/middleware.ts": '''import { validateJwt } from "./jwt";

export function authenticateRequest(authorization: string, secret: string, issuer: string) {
  const [scheme, token] = authorization.split(" ", 2);
  if (scheme.toLowerCase() !== "bearer") throw new Error("bearer token required");
  return validateJwt(token, secret, issuer);
}
''',
            "src/users/userService.ts": '''export interface User {
  id: string;
  email: string;
}

export function getUserById(users: User[], userId: string): User | undefined {
  return users.find((user) => user.id === userId);
}

export function createUser(email: string): User {
  return { id: crypto.randomUUID(), email };
}
''',
            "src/routes/profile.ts": '''import { getUserById } from "../users/userService";

export function getProfile(users: { id: string; email: string }[], userId: string) {
  const user = getUserById(users, userId);
  if (!user) throw new Error("user not found");
  return { id: user.id, email: user.email };
}
''',
            "src/config/auth.ts": '''export const authConfig = {
  jwtSecret: process.env.JWT_SECRET ?? "",
  jwtIssuer: process.env.JWT_ISSUER ?? "sample-dashboard",
  jwtAudience: process.env.JWT_AUDIENCE ?? "sample-web",
};
''',
            "src/components/LoginForm.tsx": '''import React, { useState } from "react";
import { authenticateRequest } from "../auth/middleware";

export function LoginForm() {
  const [error, setError] = useState("");
  async function submit(token: string) {
    try {
      authenticateRequest(`Bearer ${token}`, "secret", "sample-dashboard");
    } catch (failure) {
      setError(String(failure));
    }
  }
  return <form onSubmit={() => submit("token")}><span>{error}</span></form>;
}
''',
            "src/hooks/useAuth.ts": '''import { useState } from "react";
import { validateJwt } from "../auth/jwt";

export function useAuth() {
  const [claims, setClaims] = useState<unknown>(null);
  function signIn(token: string) {
    setClaims(validateJwt(token, "secret", "sample-dashboard"));
  }
  return { claims, signIn };
}
''',
            "src/api/auth/route.ts": '''import { authenticateRequest } from "../../auth/middleware";

export async function GET(request: Request) {
  const claims = authenticateRequest(
    request.headers.get("authorization") ?? "",
    process.env.JWT_SECRET ?? "",
    process.env.JWT_ISSUER ?? "sample-dashboard",
  );
  return Response.json({ subject: claims.sub });
}
''',
            "src/auth/errors.ts": '''export function unauthorized(message = "authentication required") {
  return Response.json({ error: message }, { status: 401 });
}

export function forbidden(message = "permission denied") {
  return Response.json({ error: message }, { status: 403 });
}
''',
            "src/users/userStore.ts": '''import type { User } from "./userService";

export class UserStore {
  constructor(private readonly users: User[]) {}

  findById(id: string): User | undefined {
    return this.users.find((user) => user.id === id);
  }
}
''',
            "src/auth/auth.test.ts": '''import { describe, expect, it } from "vitest";
import { validateJwt } from "./jwt";

describe("validateJwt", () => {
  it("rejects an invalid issuer", () => {
    expect(() => validateJwt("header.payload.sig", "secret", "issuer")).toThrow();
  });
});
''',
        },
    ),
    "go_api": (
        "go",
        {
            "internal/auth/jwt.go": '''package auth

import "errors"

type Claims struct {
    Subject string
    Issuer string
}

func DecodeToken(token string) (Claims, error) {
    if token == "" { return Claims{}, errors.New("empty token") }
    return Claims{Subject: token, Issuer: "sample-api"}, nil
}

func VerifySignature(token, secret string) bool {
    return token != "" && secret != ""
}

func ValidateJWT(token, secret, issuer string) (Claims, error) {
    if !VerifySignature(token, secret) { return Claims{}, errors.New("invalid JWT signature") }
    claims, err := DecodeToken(token)
    if err != nil { return Claims{}, err }
    if claims.Issuer != issuer { return Claims{}, errors.New("unexpected JWT issuer") }
    return claims, nil
}
''',
            "internal/auth/middleware.go": '''package auth

import "strings"

func AuthenticateRequest(authorization, secret, issuer string) (Claims, error) {
    parts := strings.SplitN(authorization, " ", 2)
    if len(parts) != 2 || strings.ToLower(parts[0]) != "bearer" {
        return Claims{}, ErrBearerRequired
    }
    return ValidateJWT(parts[1], secret, issuer)
}
''',
            "internal/auth/errors.go": '''package auth

import "errors"

var ErrBearerRequired = errors.New("bearer token required")
var ErrUnauthorized = errors.New("authentication required")
''',
            "internal/users/service.go": '''package users

type User struct {
    ID string
    Email string
}

type Repository interface {
    FindByID(id string) (User, error)
    Insert(user User) error
}

func GetUserByID(repository Repository, id string) (User, error) {
    return repository.FindByID(id)
}

func CreateUser(repository Repository, email string) (User, error) {
    user := User{ID: email, Email: email}
    return user, repository.Insert(user)
}
''',
            "internal/handlers/profile.go": '''package handlers

import "sample/internal/users"

func GetProfile(repository users.Repository, userID string) (users.User, error) {
    return users.GetUserByID(repository, userID)
}
''',
            "internal/config/auth.go": '''package config

import "os"

type AuthConfig struct {
    JWTSecret string
    JWTIssuer string
    JWTAudience string
}

func LoadAuthConfig() AuthConfig {
    return AuthConfig{
        JWTSecret: os.Getenv("JWT_SECRET"),
        JWTIssuer: os.Getenv("JWT_ISSUER"),
        JWTAudience: os.Getenv("JWT_AUDIENCE"),
    }
}
''',
            "internal/server/routes.go": '''package server

import "sample/internal/auth"

func RegisterRoutes(secret, issuer string) {
    _ = auth.AuthenticateRequest
    _ = secret
    _ = issuer
}
''',
            "internal/auth/jwt_test.go": '''package auth

import "testing"

func TestValidateJWTRejectsWrongIssuer(t *testing.T) {
    _, err := ValidateJWT("token", "secret", "different-issuer")
    if err == nil { t.Fatal("expected issuer validation error") }
}
''',
            "internal/users/memory_repository.go": '''package users

type MemoryRepository struct {
    records map[string]User
}

func (repository *MemoryRepository) FindByID(id string) (User, error) {
    return repository.records[id], nil
}

func (repository *MemoryRepository) Insert(user User) error {
    repository.records[user.ID] = user
    return nil
}
''',
            "internal/auth/password.go": '''package auth

import "crypto/sha256"

func HashPassword(password string) [32]byte {
    return sha256.Sum256([]byte(password))
}

func VerifyPassword(password string, expected [32]byte) bool {
    return HashPassword(password) == expected
}
''',
        },
    ),
}


def generate() -> None:
    for repository, (extension, sources) in REPOSITORIES.items():
        root = ROOT / repository
        root.mkdir(parents=True, exist_ok=True)
        (root / "LICENSE").write_text(
            "Synthetic benchmark fixture; generated for repository retrieval evaluation.\n",
            encoding="utf-8",
        )
        for relative, source in sources.items():
            path = root / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(source, encoding="utf-8")
        for index in range(40):
            relative = Path("src") / "fixtures" / f"filler_{index:02d}.{extension}"
            path = root / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            if extension == "py":
                content = (
                    f'"""Unrelated fixture utilities, group {index}."""\n\n'
                    f"def normalize_value_{index}(value: str) -> str:\n"
                    f'    """Normalize a fixture value in group {index}."""\n'
                    "    return value.strip().casefold()\n\n"
                    f"def summarize_batch_{index}(values: list[str]) -> int:\n"
                    "    return sum(bool(value) for value in values)\n"
                )
            elif extension == "go":
                content = (
                    f"package fixtures\n\n"
                    f"func NormalizeValue{index}(value string) string {{\n"
                    "\treturn value\n"
                    "}\n\n"
                    f"func SummarizeBatch{index}(values []string) int {{\n"
                    "\treturn len(values)\n"
                    "}\n"
                )
            else:
                content = (
                    f"/** Unrelated fixture utilities, group {index}. */\n"
                    f"export function normalizeValue{index}(value: string): string {{\n"
                    "  return value.trim().toLowerCase();\n"
                    "}\n\n"
                    f"export function summarizeBatch{index}(values: string[]): number {{\n"
                    "  return values.length;\n"
                    "}\n"
                )
            path.write_text(content, encoding="utf-8")


if __name__ == "__main__":
    generate()
