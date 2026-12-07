from __future__ import annotations

import hashlib
import hmac
import secrets
import sqlite3
from datetime import UTC, datetime, timedelta
from uuid import uuid4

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


def current_user(credentials: HTTPAuthorizationCredentials | None = Depends(bearer)) -> dict:
    if credentials:
        digest = hashlib.sha256(credentials.credentials.encode()).hexdigest()
        with database._connection() as db:
            user = db.execute(
                "SELECT u.id, u.username FROM users u JOIN auth_sessions s ON s.user_id = u.id WHERE s.token_hash = ? AND s.expires_at > ?",
                (digest, datetime.now(UTC).isoformat()),
            ).fetchone()
            if user:
                return dict(user)
    raise HTTPException(status_code=401, detail="Войдите в аккаунт")


def issue_token(user_id: str) -> str:
    token = secrets.token_urlsafe(32)
    with database._connection() as db:
        db.execute(
            "INSERT INTO auth_sessions VALUES (?, ?, ?)",
            (
                hashlib.sha256(token.encode()).hexdigest(),
                user_id,
                (datetime.now(UTC) + timedelta(days=30)).isoformat(),
            ),
        )
    return token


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
    return {"token": issue_token(user_id), "user": {"id": user_id, "username": username}}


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
    return {"token": issue_token(row["id"]), "user": {"id": row["id"], "username": row["username"]}}


@router.get("/me")
def me(user: dict = Depends(current_user)) -> dict:
    return user


@router.post("/logout", status_code=204)
def logout(credentials: HTTPAuthorizationCredentials = Depends(bearer)) -> None:
    with database._connection() as db:
        db.execute(
            "DELETE FROM auth_sessions WHERE token_hash = ?",
            (hashlib.sha256(credentials.credentials.encode()).hexdigest(),),
        )


@router.get("/history")
def history(user: dict = Depends(current_user)) -> list[dict]:
    return database.game_history(user["id"])


@router.get("/player-history")
def player_history(user: dict = Depends(current_user)) -> list[dict]:
    return database.player_history(user["id"])
