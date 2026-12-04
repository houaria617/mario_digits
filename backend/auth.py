"""Authentication, password hashing, and session helpers."""

from __future__ import annotations

import hashlib
import hmac
import secrets
import sqlite3
from datetime import datetime, timedelta, timezone
from typing import Optional

from starlette.requests import Request

from backend import config

SESSION_TTL_DAYS = 14


def utc_now_iso() -> str:
    """Return current UTC timestamp in ISO-8601 format."""
    return datetime.now(timezone.utc).isoformat()


def hash_password(password: str) -> str:
    """Hash a password using PBKDF2-HMAC-SHA256 with a random 16-byte salt."""
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120_000)
    return f"pbkdf2_sha256${salt}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify a plaintext password against a stored PBKDF2-HMAC-SHA256 hash."""
    try:
        algo, salt, hex_digest = stored_hash.split("$", 2)
        if algo != "pbkdf2_sha256":
            return False
        dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120_000)
        return hmac.compare_digest(dk.hex(), hex_digest)
    except ValueError:
        return False


def create_session(
    conn: sqlite3.Connection,
    participant_id: Optional[str] = None,
    is_admin: bool = False,
) -> str:
    """Create and persist a new session token."""
    token = secrets.token_urlsafe(32)
    now = datetime.now(timezone.utc)
    expires = now + timedelta(days=SESSION_TTL_DAYS)
    conn.execute(
        """
        INSERT INTO sessions (token, participant_id, is_admin, created_at, expires_at)
        VALUES (?, ?, ?, ?, ?)
        """,
        (token, participant_id, 1 if is_admin else 0, now.isoformat(), expires.isoformat()),
    )
    return token


def extract_token(request: Request) -> Optional[str]:
    """Extract bearer token from Authorization header or cookie or query param."""
    auth_header = request.headers.get("authorization", "")
    if auth_header.lower().startswith("bearer "):
        return auth_header[7:].strip()
    cookie_token = request.cookies.get("mario_token")
    if cookie_token:
        return cookie_token.strip()
    query_token = request.query_params.get("token")
    if query_token:
        return query_token.strip()
    return None


def get_session_record(conn: sqlite3.Connection, token: Optional[str]) -> Optional[sqlite3.Row]:
    """Look up a non-expired session by token."""
    if not token:
        return None
    row = conn.execute(
        """
        SELECT token, participant_id, is_admin, expires_at
        FROM sessions
        WHERE token = ?
        """,
        (token,),
    ).fetchone()
    if row is None:
        return None
    if row["expires_at"] < utc_now_iso():
        conn.execute("DELETE FROM sessions WHERE token = ?", (token,))
        return None
    return row


def verify_admin_passcode(passcode: str) -> bool:
    """Check whether the provided passcode matches the configured admin key."""
    return hmac.compare_digest(passcode.strip(), config.ADMIN_PASSCODE)
