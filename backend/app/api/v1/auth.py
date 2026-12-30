from __future__ import annotations

import re
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.orm import Session

from app.core.security import (
    ACCESS_TOKEN_EXPIRE_MINUTES,
    create_access_token,
    get_current_user,
    hash_password,
    verify_password,
)
from app.database.session import get_db
from app.models.user import User
from app.schema.response import ApiResponse

router = APIRouter()


class RegisterBody(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    email: EmailStr
    password: str = Field(min_length=6, max_length=128)


class LoginBody(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


def _user_dict(user: User) -> dict:
    return {
        "id": str(user.id),
        "name": user.full_name,
        "email": user.email,
        "username": user.username,
        "role": user.role,
    }


def _make_username(db: Session, email: str, name: str) -> str:
    base = re.sub(r"[^a-zA-Z0-9_-]", "", email.split("@")[0] or name).lower() or "user"
    candidate = base[:40]
    while db.query(User).filter(User.username == candidate).first() is not None:
        candidate = f"{base[:30]}-{uuid.uuid4().hex[:6]}"
    return candidate


@router.post("/register", response_model=ApiResponse, status_code=status.HTTP_201_CREATED)
def register(body: RegisterBody, db: Session = Depends(get_db)):
    email_norm = body.email.strip().lower()
    existing = db.query(User).filter(User.email == email_norm).first()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    user = User(
        email=email_norm,
        username=_make_username(db, email_norm, body.name),
        password_hash=hash_password(body.password),
        full_name=body.name.strip(),
        role="developer",
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    token = create_access_token(str(user.id), user.email)
    return ApiResponse(
        success=True,
        message="Account created successfully.",
        data={
            "access_token": token,
            "token_type": "Bearer",
            "expires_in": ACCESS_TOKEN_EXPIRE_MINUTES * 60,
            "user": _user_dict(user),
        },
    )


@router.post("/login", response_model=ApiResponse)
def login(body: LoginBody, db: Session = Depends(get_db)):
    email_norm = body.email.strip().lower()
    user = db.query(User).filter(User.email == email_norm).first()
    if user is None or not verify_password(body.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is disabled.",
        )

    token = create_access_token(str(user.id), user.email)
    return ApiResponse(
        success=True,
        message="Signed in successfully.",
        data={
            "access_token": token,
            "token_type": "Bearer",
            "expires_in": ACCESS_TOKEN_EXPIRE_MINUTES * 60,
            "user": _user_dict(user),
        },
    )


@router.get("/me", response_model=ApiResponse)
def me(current_user: User = Depends(get_current_user)):
    return ApiResponse(
        success=True,
        message="Authenticated user fetched.",
        data=_user_dict(current_user),
    )
