"""Index incoming EDMS numbers across both routes, including archived documents."""

import json
import re


class DuplicateIncomingNumber(Exception):
    def __init__(self, number, suggestion):
        self.number = number
        self.suggestion = suggestion
        super().__init__(f"Входящий номер СЭД «{number}» уже есть в реестре.")


def _index_existing(db):
    # The caller holds BEGIN IMMEDIATE. Preserve historical duplicates as they are.
    if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='incoming_numbers'").fetchone():
        return
    db.execute("""CREATE TABLE incoming_numbers (
        document_id TEXT PRIMARY KEY REFERENCES documents(id) ON DELETE CASCADE,
        number TEXT NOT NULL
    )""")
    db.execute("CREATE INDEX incoming_number_lookup ON incoming_numbers(number)")
    for doc_id, payload in db.execute("SELECT id, payload FROM documents"):
        fields = json.loads(payload)["fields"]
        number = next((f.get("value") for f in fields if f["key"] == "incoming_number"), None)
        if number and number.strip():
            record(db, doc_id, number)


def record(db, document_id, number):
    db.execute("INSERT OR REPLACE INTO incoming_numbers VALUES (?, ?)",
               (document_id, number.strip().casefold()))


def check(db, document_id, number):
    _index_existing(db)

    def taken(value):
        return db.execute(
            "SELECT 1 FROM incoming_numbers WHERE number=? AND document_id<>? LIMIT 1",
            (value.casefold(), document_id),
        ).fetchone() is not None

    if not taken(number):
        return
    # Keep a natural ending such as СЭД-123 unless its base exists too.
    base = number
    match = re.fullmatch(r"(.+)-[0-9]{3,}", number)
    if match and taken(match[1]):
        base = match[1]
    index = 1
    while taken(f"{base}-{index:03d}"):
        index += 1
    raise DuplicateIncomingNumber(number, f"{base}-{index:03d}")
