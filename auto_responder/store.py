from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from typing import Any, Dict, Iterable, List, Optional


def _utcnow() -> str:
    return datetime.utcnow().replace(microsecond=0).isoformat() + "Z"


def get_conn(db_path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn


def init_db(db_path: str) -> None:
    with get_conn(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                channel TEXT NOT NULL,
                external_id TEXT NOT NULL,
                thread_id TEXT,
                sender TEXT,
                subject TEXT,
                body TEXT,
                received_at TEXT,
                status TEXT NOT NULL,
                draft_text TEXT,
                last_error TEXT,
                metadata TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                UNIQUE(channel, external_id)
            )
            """
        )


def insert_message(
    db_path: str,
    channel: str,
    external_id: str,
    sender: str,
    subject: str,
    body: str,
    received_at: str,
    thread_id: Optional[str] = None,
    metadata: Optional[Dict[str, Any]] = None,
) -> Optional[int]:
    metadata_json = json.dumps(metadata or {})
    now = _utcnow()
    with get_conn(db_path) as conn:
        conn.execute(
            """
            INSERT OR IGNORE INTO messages (
                channel,
                external_id,
                thread_id,
                sender,
                subject,
                body,
                received_at,
                status,
                metadata,
                created_at,
                updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                channel,
                external_id,
                thread_id,
                sender,
                subject,
                body,
                received_at,
                "new",
                metadata_json,
                now,
                now,
            ),
        )
        row = conn.execute(
            "SELECT id FROM messages WHERE channel = ? AND external_id = ?",
            (channel, external_id),
        ).fetchone()
    if row is None:
        return None
    return int(row["id"])


def get_message(db_path: str, message_id: int) -> Optional[Dict[str, Any]]:
    with get_conn(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM messages WHERE id = ?",
            (message_id,),
        ).fetchone()
    if row is None:
        return None
    return _row_to_dict(row)


def list_messages(
    db_path: str, status: Optional[str] = None, limit: int = 50
) -> List[Dict[str, Any]]:
    with get_conn(db_path) as conn:
        if status:
            rows = conn.execute(
                """
                SELECT * FROM messages
                WHERE status = ?
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (status, limit),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT * FROM messages
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
    return [_row_to_dict(row) for row in rows]


def update_draft(db_path: str, message_id: int, draft_text: str) -> None:
    now = _utcnow()
    with get_conn(db_path) as conn:
        conn.execute(
            """
            UPDATE messages
            SET draft_text = ?, status = ?, updated_at = ?
            WHERE id = ?
            """,
            (draft_text, "draft", now, message_id),
        )


def set_status(
    db_path: str,
    message_id: int,
    status: str,
    error: Optional[str] = None,
) -> None:
    now = _utcnow()
    with get_conn(db_path) as conn:
        conn.execute(
            """
            UPDATE messages
            SET status = ?, last_error = ?, updated_at = ?
            WHERE id = ?
            """,
            (status, error, now, message_id),
        )


def set_thread_id(db_path: str, message_id: int, thread_id: str) -> None:
    now = _utcnow()
    with get_conn(db_path) as conn:
        conn.execute(
            """
            UPDATE messages
            SET thread_id = ?, updated_at = ?
            WHERE id = ?
            """,
            (thread_id, now, message_id),
        )


def _row_to_dict(row: sqlite3.Row) -> Dict[str, Any]:
    return {
        "id": row["id"],
        "channel": row["channel"],
        "external_id": row["external_id"],
        "thread_id": row["thread_id"],
        "sender": row["sender"],
        "subject": row["subject"],
        "body": row["body"],
        "received_at": row["received_at"],
        "status": row["status"],
        "draft_text": row["draft_text"],
        "last_error": row["last_error"],
        "metadata": _safe_json(row["metadata"]),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def _safe_json(value: Optional[str]) -> Dict[str, Any]:
    if not value:
        return {}
    try:
        return json.loads(value)
    except json.JSONDecodeError:
        return {}
