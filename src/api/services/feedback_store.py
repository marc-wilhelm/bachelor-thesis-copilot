"""SQLite-Persistenz für Nutzer-Feedback

eigene feedback.db getrennt von mlflow.db (Schema-Migrationen); autoincrement-PK = SQLite-atomar
statt Race im App-Code; append-only, Auswertung nimmt je completion_id die jüngste Zeile
"""

import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from api.models.feedback import FeedbackRequest
from config import PROJECT_ROOT

FEEDBACK_DB = PROJECT_ROOT / "feedback.db"

_CREATE_TABLE = """
CREATE TABLE IF NOT EXISTS feedback (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at       TEXT    NOT NULL,
    type             TEXT    NOT NULL,
    completion_id    TEXT    NOT NULL,
    rating           TEXT,
    category         TEXT,
    comment          TEXT,
    snapshot_json    TEXT    NOT NULL,
    role             TEXT,
    interaction_mode TEXT,
    language         TEXT
)
"""

_CREATE_INDEX = (
    "CREATE INDEX IF NOT EXISTS idx_feedback_completion ON feedback(completion_id)"
)


def _connect(db_path: Path = FEEDBACK_DB) -> sqlite3.Connection:
    return sqlite3.connect(db_path)


def init_db(db_path: Path = FEEDBACK_DB) -> None:
    """Tabelle + Index idempotent anlegen"""
    with _connect(db_path) as conn:
        conn.execute(_CREATE_TABLE)
        conn.execute(_CREATE_INDEX)
        conn.commit()


def insert_feedback(request: FeedbackRequest, db_path: Path = FEEDBACK_DB) -> int:
    """Fügt einen Feedback-Eintrag ein, gibt den PK zurück; created_at + id serverseitig vergeben"""
    created_at = datetime.now(timezone.utc).isoformat()
    snapshot_json = request.snapshot.model_dump_json()
    with _connect(db_path) as conn:
        cursor = conn.execute(
            """
            INSERT INTO feedback (
                created_at, type, completion_id, rating, category, comment,
                snapshot_json, role, interaction_mode, language
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                created_at,
                request.type.value,
                request.completionId,
                request.rating.value if request.rating else None,
                request.category.value if request.category else None,
                request.comment,
                snapshot_json,
                request.meta.role,
                request.meta.interactionMode,
                request.meta.language,
            ),
        )
        conn.commit()
        return cursor.lastrowid
