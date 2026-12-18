"""SQLite persistence and document status transitions."""

import json
import sqlite3
from uuid import uuid4
from contextlib import contextmanager

from .config import REGISTRY_DB
from .letter_catalog import CATALOG, DEFAULT_TEMPLATE
from .registry_validation import process_payload
from . import operation_events

from . import incoming_numbers, osp_directory

SCHEMA = """
CREATE TABLE IF NOT EXISTS osp_directory (
    code TEXT PRIMARY KEY, name TEXT NOT NULL, address TEXT NOT NULL, revision INTEGER NOT NULL,
    ssp_name TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS ocr_settings (id INTEGER PRIMARY KEY CHECK(id=1), settings TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS people (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    inn TEXT UNIQUE
);
CREATE TABLE IF NOT EXISTS documents (
    id TEXT PRIMARY KEY,
    person_id INTEGER NOT NULL REFERENCES people(id),
    filename TEXT NOT NULL,
    proceeding_number TEXT NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('verified', 'entered', 'checked', 'returned')),
    payload TEXT NOT NULL,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS document_templates (
    document_id TEXT PRIMARY KEY REFERENCES documents(id) ON DELETE CASCADE,
    template_key TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS printed_documents (
    document_id TEXT PRIMARY KEY REFERENCES documents(id),
    printed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS workflow_events (
    id INTEGER PRIMARY KEY,
    profile_id INTEGER NOT NULL,
    document_id TEXT NOT NULL REFERENCES documents(id),
    action TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS workflow_events_verifier ON workflow_events(document_id, action, id);
CREATE INDEX IF NOT EXISTS workflow_events_profile ON workflow_events(profile_id, action);
CREATE INDEX IF NOT EXISTS documents_person ON documents(person_id);
"""

TRANSITIONS = {
    "enter": ("verified", "entered"),
    "check": ("entered", "checked"),
    "return": ("entered", "returned"),
    "back_to_verification": ("verified", "returned"),
    "back_to_transfer": ("entered", "verified"),
    "back_to_control": ("checked", "entered"),
}


class RegistryConflict(Exception):
    pass


@contextmanager
def connection():
    REGISTRY_DB.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(REGISTRY_DB, timeout=10)
    db.row_factory = sqlite3.Row
    try:
        db.execute("PRAGMA foreign_keys = ON")
        db.executescript(SCHEMA + operation_events.SCHEMA)
        osp_directory.ensure_schema(db)
        with db:
            yield db
    finally:
        db.close()


def field_value(fields, key):
    return next((str(item.get("value") or "").strip() for item in fields if item["key"] == key), "")


def save_document(document_id, filename, fields, accounts, person_id=None, actor_id=None, mode=2, debtor_type=None, osp_revision=None,
                  source_sha256=None, layouts=None, recognition=None, correction=False, timing=None, session=None):
    incoming = field_value(fields, "incoming_number")
    if incoming:
        fields = [dict(item, value=incoming) if item["key"] == "incoming_number" else item for item in fields]
    name = field_value(fields, "client_full_name")
    inn = field_value(fields, "client_inn")
    proceeding = field_value(fields, "proceeding_number")
    status = "checked" if mode == 1 else "verified"
    snapshot = {"fields": fields, "accounts": accounts, "mode": mode}
    if debtor_type:
        snapshot["debtor_type"] = debtor_type
    if source_sha256:
        snapshot.update(source_sha256=source_sha256, layouts=layouts or {})

    with connection() as db:
        # Serialize identity assignment and status updates across requests.
        db.execute("BEGIN IMMEDIATE")
        existing = db.execute("SELECT * FROM documents WHERE id = ?", (document_id,)).fetchone()
        if correction and not existing:
            raise RegistryConflict("Документ удалён. Обновите реестр.")
        previous = json.loads(existing["payload"]) if existing else {}
        # Reopening a scan must never replace the first recognition result.
        original = previous.get("recognition") if existing else recognition
        if original is not None:
            snapshot["recognition"] = original
        payload = json.dumps(snapshot, ensure_ascii=False)
        if previous.get("source_sha256") and previous["source_sha256"] != source_sha256:
            raise RegistryConflict("Для исправления нужен исходный файл документа.")
        if existing and mode != previous.get("mode", 2):
            raise RegistryConflict("Маршрут сохранённого документа нельзя изменить.")
        if existing and existing["status"] != "returned":
            current = (existing["filename"], existing["proceeding_number"], existing["payload"])
            if current != (filename, proceeding, payload) or (
                person_id is not None and person_id != existing["person_id"]
            ):
                raise RegistryConflict("Документ уже сохранён. Для исправления верните его со второй проверки.")
            return {"id": document_id, "person_id": existing["person_id"], "status": existing["status"]}

        if incoming:
            incoming_numbers.check(db, document_id, incoming)

        if field_value(fields, "osp_code"):
            values = osp_directory.normalize(*(field_value(fields, k) for k in osp_directory.COLUMNS))
            osp_directory.put(db, values, confirmed_revision=osp_revision)

        if person_id is not None:
            person = db.execute("SELECT * FROM people WHERE id = ?", (person_id,)).fetchone()
            if not person:
                raise RegistryConflict("Карточка должника не найдена")
            if inn and person["inn"] and inn != person["inn"]:
                raise RegistryConflict("ИНН документа не совпадает с ИНН выбранной карточки")
            if inn and not person["inn"]:
                duplicate = db.execute("SELECT id FROM people WHERE inn = ?", (inn,)).fetchone()
                if duplicate:
                    raise RegistryConflict("Этот ИНН уже есть в другой карточке")
                db.execute("UPDATE people SET inn = ? WHERE id = ?", (inn, person_id))
        else:
            person = db.execute("SELECT id FROM people WHERE inn = ?", (inn,)).fetchone() if inn else None
            if person:
                person_id = person["id"]
            elif existing and not inn and not db.execute(
                "SELECT inn FROM people WHERE id = ?", (existing["person_id"],)
            ).fetchone()["inn"]:
                person_id = existing["person_id"]
                # Only rename a private card. Older submissions may share an INN.
                db.execute("""
                    UPDATE people SET name = ? WHERE id = ? AND inn IS NULL
                    AND NOT EXISTS (SELECT 1 FROM documents WHERE person_id = ? AND id != ?)
                """, (name, person_id, person_id, document_id))
            else:
                person_id = db.execute(
                    "INSERT INTO people (name, inn) VALUES (?, ?)", (name, inn or None),
                ).lastrowid

        db.execute("""
            INSERT INTO documents (id, person_id, filename, proceeding_number, status, payload)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                person_id = excluded.person_id, filename = excluded.filename,
                proceeding_number = excluded.proceeding_number, status = excluded.status,
                payload = excluded.payload, updated_at = CURRENT_TIMESTAMP
        """, (document_id, person_id, filename, proceeding, status, payload))
        if incoming:
            incoming_numbers.record(db, document_id, incoming)
        if status == "checked":
            _ensure_template(db, document_id)
        _record_event(db, actor_id, document_id, "verify", session, timing)
        return {"id": document_id, "person_id": person_id, "status": status}


def delete_returned(document_id, mode):
    with connection() as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("""
            SELECT person_id, payload FROM documents
            WHERE id=? AND status='returned'
              AND NOT EXISTS (SELECT 1 FROM printed_documents WHERE document_id=documents.id)
        """, (document_id,)).fetchone()
        if not row or json.loads(row["payload"]).get("mode", 2) != mode:
            raise RegistryConflict("Документ недоступен для удаления. Обновите реестр.")
        # Templates and incoming numbers cascade. Other documents may share this debtor.
        db.execute("DELETE FROM operation_events WHERE document_id=?", (document_id,))
        db.execute("DELETE FROM workflow_events WHERE document_id=?", (document_id,))
        db.execute("DELETE FROM documents WHERE id=?", (document_id,))
        db.execute("""
            DELETE FROM people WHERE id=?
              AND NOT EXISTS (SELECT 1 FROM documents WHERE person_id=people.id)
        """, (row["person_id"],))
    return {"id": document_id}


def _ensure_template(db, document_id):
    db.execute("INSERT OR IGNORE INTO document_templates VALUES (?, ?)", (document_id, DEFAULT_TEMPLATE))


def choose_template(document_id, key):
    return choose_templates([document_id], key)


def choose_templates(document_ids, key, actor=None, session=None):
    if key not in CATALOG:
        raise ValueError("Шаблон отсутствует в списке")
    with connection() as db:
        # Roll back the entire selection if any document has left the print queue.
        for document_id in document_ids:
            changed = db.execute("""
                INSERT INTO document_templates (document_id, template_key)
                SELECT id, ? FROM documents WHERE id = ? AND status = 'checked'
                  AND NOT EXISTS (SELECT 1 FROM printed_documents WHERE document_id = ?)
                ON CONFLICT(document_id) DO UPDATE SET template_key=excluded.template_key
            """, (key, document_id, document_id)).rowcount
            if not changed:
                raise RegistryConflict("Документ недоступен для печати. Обновите реестр.")
            if actor:
                operation_events.record(db, document_id, actor, session, "template_selected")
    return {"template_key": key}


def list_people(scope="all"):
    with connection() as db:
        rows = db.execute("""
            SELECT p.id AS person_id, p.name, p.inn, d.id, d.filename,
                   d.proceeding_number, d.status, d.updated_at, d.payload, h.printed_at, t.template_key
            FROM people p LEFT JOIN documents d ON d.person_id = p.id
            LEFT JOIN document_templates t ON t.document_id = d.id
            LEFT JOIN printed_documents h ON h.document_id = d.id
            WHERE ? = 'all'
               OR (? = 'active' AND d.id IS NOT NULL AND h.document_id IS NULL)
               OR (? = 'history' AND h.document_id IS NOT NULL)
            ORDER BY p.name, p.id, d.updated_at DESC, d.id
        """, (scope, scope, scope)).fetchall()
    people = {}
    for row in rows:
        person = people.setdefault(row["person_id"], {
            "id": row["person_id"], "name": row["name"], "inn": row["inn"], "documents": [],
        })
        if row["id"] is not None:
            person["documents"].append({
                "id": row["id"], "filename": row["filename"],
                "template_key": row["template_key"] or DEFAULT_TEMPLATE,
                "status": "printed" if row["printed_at"] else row["status"],
                "proceeding_number": row["proceeding_number"],
                "updated_at": row["printed_at"] or row["updated_at"],
                **process_payload(json.loads(row["payload"])),
            })
    return list(people.values())


def _record_event(db, actor_id, document_id, action, session=None, timing=None):
    if actor_id is not None:
        db.execute(
            "INSERT INTO workflow_events (profile_id, document_id, action) VALUES (?, ?, ?)",
            (actor_id, document_id, action),
        )
        operation_events.record(db, document_id, actor_id, session, action,
                                operation=timing["operation_id"] if timing else (str(uuid4()) if action == "verify" else None),
                                duration=timing["visible_ms"] if timing else None)


def transition_document(document_id, action, actor_id=None, session=None):
    return transition_batch([document_id], action, actor_id, session)[0]


def transition_batch(ids, action, actor_id, session=None):
    # One stale card rolls back both status changes and audit entries.
    if not ids or len(set(ids)) != len(ids):
        raise RegistryConflict("Выберите разные документы.")
    with connection() as db:
        db.execute("BEGIN IMMEDIATE")
        return [_transition(db, doc_id, action, actor_id, session) for doc_id in ids]


def _transition(db, document_id, action, actor_id, session):
    if action == "print":
        changed = db.execute("""
            INSERT OR IGNORE INTO printed_documents (document_id)
            SELECT id FROM documents WHERE id = ? AND status = 'checked'
        """, (document_id,)).rowcount
        if not changed:
            raise RegistryConflict("Документ уже в истории или ещё не прошёл второй контроль.")
        _record_event(db, actor_id, document_id, action, session)
        _ensure_template(db, document_id)
        return {"id": document_id, "status": "printed"}

    if action == "back_to_print":
        changed = db.execute(
            "DELETE FROM printed_documents WHERE document_id = ?", (document_id,),
        ).rowcount
        if not changed:
            raise RegistryConflict("Документ уже вернули из истории или он ещё не напечатан.")
        db.execute("UPDATE documents SET updated_at = CURRENT_TIMESTAMP WHERE id = ?", (document_id,))
        _record_event(db, actor_id, document_id, action, session)
        return {"id": document_id, "status": "checked"}

    previous, target = TRANSITIONS[action]
    if action == "back_to_control":
        row = db.execute("SELECT payload FROM documents WHERE id=?", (document_id,)).fetchone()
        if row and json.loads(row["payload"]).get("mode") == 1:
            target = "returned"
    changed = db.execute("""
        UPDATE documents SET status = ?, updated_at = CURRENT_TIMESTAMP
        WHERE id = ? AND status = ?
          AND NOT EXISTS (SELECT 1 FROM printed_documents WHERE document_id = ?)
    """, (target, document_id, previous, document_id)).rowcount
    if not changed:
        raise RegistryConflict("Статус уже изменился или переход недоступен. Обновите список.")
    _record_event(db, actor_id, document_id, action, session)
    if target == "checked":
        _ensure_template(db, document_id)
    return {"id": document_id, "status": target}


def letter_documents(document_id=None):
    """Read the print queue and latest verifier together, without exposing logins in the registry."""
    with connection() as db:
        # A standalone registry may predate the user accounts module.
        profiles = db.execute("""
            SELECT count(*) FROM sqlite_master WHERE type='table'
            AND name IN ('access_profiles', 'access_credentials')
        """).fetchone()[0] == 2
        identity = "p.name, c.login" if profiles else "NULL AS name, NULL AS login"
        joins = """
            LEFT JOIN workflow_events e ON e.id = (
                SELECT max(id) FROM workflow_events
                WHERE document_id=d.id AND action='verify'
            )
            LEFT JOIN access_profiles p ON p.id=e.profile_id
            LEFT JOIN access_credentials c ON c.profile_id=e.profile_id
        """ if profiles else ""
        rows = db.execute(f"""
            SELECT d.id, d.filename, d.payload, t.template_key, {identity}
            FROM documents d
            LEFT JOIN document_templates t ON t.document_id=d.id
            {joins}
            WHERE d.status='checked' AND (? IS NULL OR d.id=?)
              AND NOT EXISTS (SELECT 1 FROM printed_documents WHERE document_id=d.id)
            ORDER BY d.id
        """, (document_id, document_id)).fetchall()
    return [
        dict(id=row["id"], filename=row["filename"], template_key=row["template_key"] or DEFAULT_TEMPLATE,
             verifier_name=row["name"] or "", verifier_login=row["login"] or "",
             **process_payload(json.loads(row["payload"])))
        for row in rows
    ]
