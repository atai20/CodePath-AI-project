"""SQLite storage for content submissions and audit log."""

import json
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path

DB_PATH = Path(__file__).parent / "provenance_guard.db"


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with _connect() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS submissions (
                content_id TEXT PRIMARY KEY,
                creator_id TEXT NOT NULL,
                text TEXT NOT NULL,
                attribution TEXT NOT NULL,
                confidence REAL NOT NULL,
                llm_score REAL NOT NULL,
                style_score REAL NOT NULL,
                label TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'classified',
                appeal_reasoning TEXT,
                appeal_timestamp TEXT,
                created_at TEXT NOT NULL,
                signals_detail TEXT
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS audit_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                content_id TEXT NOT NULL,
                creator_id TEXT NOT NULL,
                timestamp TEXT NOT NULL,
                event_type TEXT NOT NULL,
                data TEXT NOT NULL
            )
        """)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def save_submission(
    creator_id: str,
    text: str,
    attribution: str,
    confidence: float,
    llm_score: float,
    style_score: float,
    label: str,
    signals_detail: dict,
) -> str:
    content_id = str(uuid.uuid4())
    now = _now()

    with _connect() as conn:
        conn.execute(
            """INSERT INTO submissions
               (content_id, creator_id, text, attribution, confidence,
                llm_score, style_score, label, status, created_at, signals_detail)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'classified', ?, ?)""",
            (
                content_id, creator_id, text, attribution, confidence,
                llm_score, style_score, label, now, json.dumps(signals_detail),
            ),
        )

        log_entry = {
            "content_id": content_id,
            "creator_id": creator_id,
            "timestamp": now,
            "attribution": attribution,
            "confidence": confidence,
            "llm_score": llm_score,
            "style_score": style_score,
            "status": "classified",
            "signals": signals_detail,
        }
        conn.execute(
            "INSERT INTO audit_log (content_id, creator_id, timestamp, event_type, data) VALUES (?, ?, ?, ?, ?)",
            (content_id, creator_id, now, "classification", json.dumps(log_entry)),
        )

    return content_id


def file_appeal(content_id: str, creator_reasoning: str) -> dict | None:
    now = _now()

    with _connect() as conn:
        row = conn.execute(
            "SELECT * FROM submissions WHERE content_id = ?", (content_id,)
        ).fetchone()
        if not row:
            return None

        conn.execute(
            """UPDATE submissions SET status = 'under_review',
               appeal_reasoning = ?, appeal_timestamp = ? WHERE content_id = ?""",
            (creator_reasoning, now, content_id),
        )

        log_entry = {
            "content_id": content_id,
            "creator_id": row["creator_id"],
            "timestamp": now,
            "event_type": "appeal",
            "original_attribution": row["attribution"],
            "original_confidence": row["confidence"],
            "llm_score": row["llm_score"],
            "style_score": row["style_score"],
            "appeal_reasoning": creator_reasoning,
            "status": "under_review",
        }
        conn.execute(
            "INSERT INTO audit_log (content_id, creator_id, timestamp, event_type, data) VALUES (?, ?, ?, ?, ?)",
            (content_id, row["creator_id"], now, "appeal", json.dumps(log_entry)),
        )

    return {"content_id": content_id, "status": "under_review"}


def get_audit_log(limit: int = 50) -> list[dict]:
    with _connect() as conn:
        rows = conn.execute(
            "SELECT data FROM audit_log ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
    return [json.loads(r["data"]) for r in reversed(rows)]
