"""Database connection, migration runner, and audit logging for MediVault AI."""
from __future__ import annotations

import json
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Generator

from . import config


def utcnow_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _sqlite_path_from_url(url: str) -> Path:
    if url.startswith("sqlite:///"):
        raw = url[len("sqlite:///") :]
        p = Path(raw)
        if not p.is_absolute():
            p = (config.BASE_DIR / p).resolve()
        p.parent.mkdir(parents=True, exist_ok=True)
        return p
    raise ValueError(
        "Local runner uses sqlite:///... DATABASE_URL. "
        "For PostgreSQL/Supabase deployments, apply database/migrations/001_initial_schema.sql."
    )


def get_db_path() -> Path:
    return _sqlite_path_from_url(config.DATABASE_URL)


@contextmanager
def get_db() -> Generator[sqlite3.Connection, None, None]:
    conn = sqlite3.connect(str(get_db_path()), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    migration_file = config.MIGRATIONS_DIR / "001_initial_schema_sqlite.sql"
    sql = migration_file.read_text(encoding="utf-8")
    with get_db() as conn:
        conn.executescript(sql)


def write_audit_log(
    conn: sqlite3.Connection,
    *,
    user_id: str | None,
    actor_role: str,
    action: str,
    resource_type: str,
    resource_id: str = "",
    status: str = "success",
    ip_address: str = "",
    metadata: dict[str, Any] | None = None,
) -> None:
    """Persist a privacy-safe audit entry (never store PHI/PII payloads in metadata)."""
    conn.execute(
        """
        INSERT INTO audit_logs
            (id, user_id, actor_role, action, resource_type, resource_id, status, ip_address, metadata_json, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            str(uuid.uuid4()),
            user_id,
            actor_role,
            action,
            resource_type,
            resource_id,
            status,
            ip_address,
            json.dumps(metadata or {}),
            utcnow_iso(),
        ),
    )


def row_to_dict(row: sqlite3.Row | None) -> dict[str, Any] | None:
    if row is None:
        return None
    return dict(row)
