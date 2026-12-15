from __future__ import annotations

import hashlib
import hmac
import os
import secrets
import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import jwt
from app.db import database
from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field

router = APIRouter(prefix="/auth", tags=["auth"])
bearer = HTTPBearer(auto_error=False)


class Credentials(BaseModel):
    username: str = Field(min_length=3, max_length=64, pattern=r"^[a-zA-Z0-9_.-]+$")
    password: str = Field(min_length=8, max_length=128)


def password_hash(password: str, salt: str) -> str:
    return hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 600_000).hex()


def signing_key() -> str:
    configured = os.environ.get("JWT_SECRET")
    if configured is not None:
        if len(configured.encode()) < 32:
            raise RuntimeError("JWT_SECRET must contain at least 32 bytes")
        return configured
    path = Path(__file__).resolve().parents[2] / ".jwt-signing.key"
    try:
        with path.open("x", encoding="utf-8") as key_file:
            key_file.write(secrets.token_urlsafe(48))
    except FileExistsError:
        pass
    return path.read_text(encoding="utf-8").strip()


def token_claims(token: str) -> dict:
    try:
        claims = jwt.decode(
            token,
            signing_key(),
            algorithms=["HS256"],
            options={"require": ["sub", "exp", "iat", "jti"]},
        )
        with database._connection() as db:
            revoked = db.execute(
                "SELECT 1 FROM revoked_jwts WHERE jti = ?", (claims["jti"],)
            ).fetchone()
        if revoked:
            raise jwt.InvalidTokenError("Token revoked")
        return claims
    except jwt.InvalidTokenError as exc:
        raise HTTPException(status_code=401, detail="Войдите в аккаунт") from exc


def user_from_token(token: str) -> dict:
    claims = token_claims(token)
    with database._connection() as db:
        user = db.execute(
            "SELECT id, username FROM users WHERE id = ?", (claims["sub"],)
        ).fetchone()
    if user is None:
        raise HTTPException(status_code=401, detail="Войдите в аккаунт")
    return dict(user)


def current_user(credentials: HTTPAuthorizationCredentials | None = Depends(bearer)) -> dict:
    if credentials:
        return user_from_token(credentials.credentials)
    raise HTTPException(status_code=401, detail="Войдите в аккаунт")


def issue_token(user_id: str) -> str:
    now = datetime.now(UTC)
    return jwt.encode(
        {"sub": user_id, "iat": now, "exp": now + timedelta(hours=8), "jti": str(uuid4())},
        signing_key(),
        algorithm="HS256",
    )


@router.post("/register", status_code=201)
def register(credentials: Credentials) -> dict:
    username = credentials.username.lower()
    salt = secrets.token_hex(16)
    user_id = str(uuid4())
    try:
        with database._connection() as db:
            db.execute(
                "INSERT INTO users VALUES (?, ?, ?)",
                (user_id, username, salt + "$" + password_hash(credentials.password, salt)),
            )
    except sqlite3.IntegrityError as exc:
        raise HTTPException(status_code=409, detail="Имя пользователя уже занято") from exc
    return {"accessToken": issue_token(user_id), "user": {"id": user_id, "username": username}}


@router.post("/login")
def login(credentials: Credentials) -> dict:
    with database._connection() as db:
        row = db.execute(
            "SELECT * FROM users WHERE username = ?", (credentials.username.lower(),)
        ).fetchone()
    if not row:
        raise HTTPException(status_code=401, detail="Неверный логин или пароль")
    salt, stored = row["password_hash"].split("$", 1)
    if not hmac.compare_digest(password_hash(credentials.password, salt), stored):
        raise HTTPException(status_code=401, detail="Неверный логин или пароль")
    return {
        "accessToken": issue_token(row["id"]),
        "user": {"id": row["id"], "username": row["username"]},
    }


@router.get("/me")
def me(user: dict = Depends(current_user)) -> dict:
    return user


@router.post("/logout", status_code=204)
def logout(credentials: HTTPAuthorizationCredentials | None = Depends(bearer)) -> None:
    if not credentials:
        raise HTTPException(status_code=401, detail="Войдите в аккаунт")
    claims = token_claims(credentials.credentials)
    with database._connection() as db:
        db.execute(
            "DELETE FROM revoked_jwts WHERE expires_at <= ?", (int(datetime.now(UTC).timestamp()),)
        )
        db.execute(
            "INSERT OR IGNORE INTO revoked_jwts VALUES (?, ?)", (claims["jti"], claims["exp"])
        )


@router.get("/history")
def history(user: dict = Depends(current_user)) -> list[dict]:
    return database.game_history(user["id"])


@router.get("/player-history")
def player_history(user: dict = Depends(current_user)) -> list[dict]:
    return database.player_history(user["id"])
