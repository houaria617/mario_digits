"""Database layer supporting local SQLite and Vercel PostgreSQL (Neon/Vercel Postgres)."""

from __future__ import annotations

import re
import sqlite3
import threading
from contextlib import contextmanager
from typing import Any, Iterator, Optional

from backend import config

_INIT_LOCK = threading.Lock()
_INITIALIZED_KEY: Optional[str] = None


def is_postgres() -> bool:
    """Return True when a PostgreSQL connection URL is configured."""
    return bool(config.DATABASE_URL)


def _translate_qmark_to_pyformat(sql: str) -> str:
    """Convert SQLite '?' placeholders outside single-quoted literals into '%s' for psycopg."""
    out: list[str] = []
    in_single_quote = False
    i = 0
    n = len(sql)
    while i < n:
        ch = sql[i]
        if ch == "'":
            out.append(ch)
            if in_single_quote and i + 1 < n and sql[i + 1] == "'":
                out.append("'")
                i += 2
                continue
            in_single_quote = not in_single_quote
        elif ch == "?" and not in_single_quote:
            out.append("%s")
        else:
            out.append(ch)
        i += 1
    return "".join(out)


class CompatConnection:
    """Unified DB connection wrapper over sqlite3.Connection or psycopg.Connection."""

    def __init__(self, raw_conn: Any, postgres: bool) -> None:
        self._conn = raw_conn
        self.postgres = postgres

    def execute(self, sql: str, params: tuple[Any, ...] = ()) -> Any:
        if self.postgres:
            pg_sql = _translate_qmark_to_pyformat(sql)
            return self._conn.execute(pg_sql, params)
        return self._conn.execute(sql, params)

    def executescript(self, script: str) -> None:
        if self.postgres:
            # Split statements cleanly on semicolons for Postgres initialization
            statements = [s.strip() for s in re.split(r";\s*(?:\n|$)", script) if s.strip()]
            for stmt in statements:
                self._conn.execute(stmt)
        else:
            self._conn.executescript(script)

    def commit(self) -> None:
        self._conn.commit()

    def rollback(self) -> None:
        self._conn.rollback()

    def close(self) -> None:
        self._conn.close()


def get_connection() -> CompatConnection:
    """Open a database connection (PostgreSQL if configured, otherwise SQLite)."""
    if is_postgres():
        import psycopg
        from psycopg.rows import dict_row

        raw = psycopg.connect(config.DATABASE_URL, row_factory=dict_row)
        return CompatConnection(raw, postgres=True)

    config.ensure_data_dirs()
    raw_sqlite = sqlite3.connect(str(config.DB_PATH), timeout=15.0, check_same_thread=False)
    raw_sqlite.row_factory = sqlite3.Row
    raw_sqlite.execute("PRAGMA foreign_keys = ON;")
    raw_sqlite.execute("PRAGMA journal_mode = WAL;")
    return CompatConnection(raw_sqlite, postgres=False)


def _current_target_key() -> str:
    return f"pg:{config.DATABASE_URL}" if is_postgres() else f"sqlite:{config.DB_PATH}"


def init_db() -> None:
    """Create database tables and indexes idempotently."""
    global _INITIALIZED_KEY
    pg = is_postgres()
    blob_type = "BYTEA" if pg else "BLOB"

    conn = get_connection()
    try:
        conn.executescript(
            f"""
            CREATE TABLE IF NOT EXISTS participants (
                id TEXT PRIMARY KEY,
                username TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL DEFAULT '',
                avatar TEXT NOT NULL DEFAULT 'mario',
                score INTEGER NOT NULL DEFAULT 0,
                coins INTEGER NOT NULL DEFAULT 0,
                streak INTEGER NOT NULL DEFAULT 0,
                best_streak INTEGER NOT NULL DEFAULT 0,
                bonus_digits_count INTEGER NOT NULL DEFAULT 0,
                invalid_attempts INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL
            );

            CREATE UNIQUE INDEX IF NOT EXISTS idx_participants_username_lower
                ON participants (LOWER(username));

            CREATE TABLE IF NOT EXISTS sessions (
                token TEXT PRIMARY KEY,
                participant_id TEXT,
                is_admin INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                FOREIGN KEY (participant_id) REFERENCES participants(id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_sessions_participant
                ON sessions (participant_id);

            CREATE TABLE IF NOT EXISTS samples (
                id TEXT PRIMARY KEY,
                participant_id TEXT NOT NULL,
                digit INTEGER NOT NULL CHECK (digit >= 0 AND digit <= 9),
                original_path TEXT NOT NULL,
                preprocessed_path TEXT NOT NULL,
                original_blob {blob_type},
                preprocessed_blob {blob_type},
                original_sha256 TEXT NOT NULL,
                preprocessed_sha256 TEXT NOT NULL,
                original_width INTEGER NOT NULL,
                original_height INTEGER NOT NULL,
                active_pixel_ratio REAL NOT NULL,
                stroke_count INTEGER NOT NULL DEFAULT 0,
                draw_duration_ms INTEGER NOT NULL DEFAULT 0,
                points_awarded INTEGER NOT NULL DEFAULT 0,
                coins_awarded INTEGER NOT NULL DEFAULT 0,
                is_bonus_need INTEGER NOT NULL DEFAULT 0,
                status TEXT NOT NULL DEFAULT 'valid' CHECK (status IN ('valid', 'removed')),
                removal_reason TEXT,
                created_at TEXT NOT NULL,
                FOREIGN KEY (participant_id) REFERENCES participants(id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_samples_participant_status
                ON samples (participant_id, status);

            CREATE INDEX IF NOT EXISTS idx_samples_digit_status
                ON samples (digit, status);

            CREATE INDEX IF NOT EXISTS idx_samples_sha_participant
                ON samples (participant_id, original_sha256);

            CREATE TABLE IF NOT EXISTS player_challenges (
                participant_id TEXT NOT NULL,
                challenge_id TEXT NOT NULL,
                completed_at TEXT NOT NULL,
                PRIMARY KEY (participant_id, challenge_id),
                FOREIGN KEY (participant_id) REFERENCES participants(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS player_achievements (
                participant_id TEXT NOT NULL,
                achievement_id TEXT NOT NULL,
                unlocked_at TEXT NOT NULL,
                PRIMARY KEY (participant_id, achievement_id),
                FOREIGN KEY (participant_id) REFERENCES participants(id) ON DELETE CASCADE
            );
            """
        )
        conn.commit()
        _INITIALIZED_KEY = _current_target_key()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def ensure_initialized() -> None:
    """Lazy-initialize schema once per database target (safe for serverless cold starts)."""
    key = _current_target_key()
    if _INITIALIZED_KEY == key:
        return
    with _INIT_LOCK:
        if _INITIALIZED_KEY != key:
            init_db()


@contextmanager
def db_session() -> Iterator[CompatConnection]:
    """Context manager yielding a database connection that commits or rolls back."""
    ensure_initialized()
    conn = get_connection()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def save_sample_files(
    orig_rel: str,
    prep_rel: str,
    original_bytes: bytes,
    preprocessed_bytes: bytes,
) -> None:
    """Write sample PNG files locally when running on SQLite filesystem storage."""
    if is_postgres():
        return
    config.ensure_data_dirs()
    (config.DATA_DIR / orig_rel).write_bytes(original_bytes)
    (config.DATA_DIR / prep_rel).write_bytes(preprocessed_bytes)


def load_sample_bytes(row: Any, kind: str) -> Optional[bytes]:
    """Load PNG bytes from DB blob (Postgres/fallback) or local filesystem (SQLite)."""
    blob_key = "original_blob" if kind == "original" else "preprocessed_blob"
    path_key = "original_path" if kind == "original" else "preprocessed_path"

    blob_val = row[blob_key] if blob_key in row.keys() else None
    if blob_val is not None:
        return bytes(blob_val)

    rel_path = str(row[path_key])
    full_path = (config.DATA_DIR / rel_path).resolve()
    if str(full_path).startswith(str(config.DATA_DIR.resolve())) and full_path.exists():
        return full_path.read_bytes()
    return None
