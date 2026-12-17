"""Append-only process timings. Recognition can precede a registry document."""
import hashlib
from datetime import datetime, timezone
from uuid import uuid4

SCHEMA = """
CREATE TABLE IF NOT EXISTS operation_events (
    id INTEGER PRIMARY KEY,
    operation_id TEXT NOT NULL,
    document_id TEXT NOT NULL,
    profile_id INTEGER NOT NULL,
    session_id TEXT,
    action TEXT NOT NULL,
    occurred_at TEXT NOT NULL,
    attempt_id TEXT,
    duration_ms INTEGER
);
CREATE INDEX IF NOT EXISTS operation_document ON operation_events(document_id, id);
CREATE INDEX IF NOT EXISTS operation_lookup ON operation_events(operation_id, id);
"""


def session_key(token):
    # Domain separation: neither the login cookie nor its database hash is exported.
    if token:
        return hashlib.sha256(("operation-log:" + token).encode()).hexdigest()[:32]


def record(db, document_id, actor, session, action, *, operation=None, attempt=None,
           duration=None, at=None):
    if not operation:
        latest = db.execute("""
            SELECT operation_id FROM operation_events
            WHERE document_id=? AND action NOT LIKE 'review_%' AND action NOT LIKE 'recognition_%'
            ORDER BY id DESC LIMIT 1
        """, (document_id,)).fetchone()
        operation = latest[0] if latest else str(uuid4())
    db.execute("""
        INSERT INTO operation_events
        (operation_id, document_id, profile_id, session_id, action, occurred_at, attempt_id, duration_ms)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """, (str(operation), document_id, actor, session_key(session), action,
          at or datetime.now(timezone.utc).isoformat(timespec="milliseconds"), attempt, duration))
