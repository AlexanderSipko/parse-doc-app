"""Password hashes and opaque, expiring SQLite sessions."""

import hashlib
import hmac
import secrets
import time
from typing import Annotated

from fastapi import Cookie, HTTPException

from .config import SESSION_SECONDS

COOKIE_NAME = "fssp_session"
SessionCookie = Annotated[str | None, Cookie(alias=COOKIE_NAME)]
HASH_ROUNDS = 600_000


def password_hash(password: str, salt: bytes) -> str:
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt, HASH_ROUNDS).hex()


def set_credentials(db, profile_id: int, login: str, password: str):
    salt = secrets.token_bytes(16)
    db.execute("""
        INSERT INTO access_credentials (profile_id, login, salt, password_hash)
        VALUES (?, ?, ?, ?)
        ON CONFLICT(profile_id) DO UPDATE SET
            login = excluded.login, salt = excluded.salt, password_hash = excluded.password_hash
    """, (profile_id, login, salt, password_hash(password, salt)))
    db.execute("DELETE FROM access_sessions WHERE profile_id = ?", (profile_id,))


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def create_session(db, profile_id: int) -> str:
    token = secrets.token_urlsafe(32)
    now = int(time.time())
    db.execute("DELETE FROM access_sessions WHERE expires_at <= ?", (now,))
    db.execute("INSERT INTO access_sessions VALUES (?, ?, ?)", (
        token_hash(token), profile_id, now + SESSION_SECONDS,
    ))
    return token


def session_profile_id(db, token: str | None) -> int:
    if token:
        row = db.execute(
            "SELECT profile_id FROM access_sessions WHERE token_hash = ? AND expires_at > ?",
            (token_hash(token), int(time.time())),
        ).fetchone()
        if row:
            return row["profile_id"]
    raise HTTPException(401, "Войдите в приложение")


def authenticate(db, login: str, password: str) -> int:
    row = db.execute("SELECT * FROM access_credentials WHERE login = ?", (login,)).fetchone()
    calculated = password_hash(password, row["salt"] if row else bytes(16))
    if row is None or not hmac.compare_digest(calculated, row["password_hash"]):
        raise HTTPException(401, "Неверный логин или пароль")
    return row["profile_id"]
