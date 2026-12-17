"""Account administration, sign-in, and workflow permissions."""

import json
import re
import sqlite3
import time
from typing import Literal

from fastapi import APIRouter, HTTPException, Response, UploadFile
from pydantic import BaseModel, Field

from . import osp_directory
from .access_labels import ROUTES

from .config import ADMIN_LOGIN, ADMIN_PASSWORD, PRESENCE_WINDOW_SECONDS, SESSION_COOKIE_SECURE, SESSION_SECONDS
from .letter_catalog import TEMPLATE_LABELS
from .ocr_settings import OcrSettings, load_settings
from .registry_store import connection
from .registry_validation import DIRECT_FIELDS
from .subjects import SUBJECTS
from .sessions import COOKIE_NAME, SessionCookie, authenticate, create_session, session_profile_id, set_credentials, token_hash

Grant = Literal["verify1", "verify", "enter", "check", "print"]
GRANTS = {
    "verify1": ROUTES[1],
    "verify": ROUTES[2],
    "enter": "Вносить данные в приложение",
    "check": "Проводить второй контроль",
    "print": "Отмечать печать",
}
ADMIN_ID = 1
router = APIRouter(prefix="/api/v1/access", tags=["access"])


def _initialize(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS access_profiles (
            id INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            is_admin INTEGER NOT NULL DEFAULT 0,
            grants TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS access_credentials (
            profile_id INTEGER PRIMARY KEY REFERENCES access_profiles(id),
            login TEXT NOT NULL UNIQUE,
            salt BLOB NOT NULL,
            password_hash TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS access_sessions (
            token_hash TEXT PRIMARY KEY,
            profile_id INTEGER NOT NULL REFERENCES access_profiles(id),
            expires_at INTEGER NOT NULL
        );
        CREATE INDEX IF NOT EXISTS access_sessions_profile ON access_sessions(profile_id);
        CREATE TABLE IF NOT EXISTS access_presence (
            token_hash TEXT PRIMARY KEY REFERENCES access_sessions(token_hash) ON DELETE CASCADE,
            seen_at INTEGER NOT NULL
        );
    """)
    if db.execute(
        "SELECT 1 FROM access_credentials WHERE profile_id = ?", (ADMIN_ID,)
    ).fetchone():
        return
    db.execute("BEGIN IMMEDIATE")
    db.execute(
        "INSERT OR IGNORE INTO access_profiles (id, name, is_admin, grants) VALUES (?, ?, 1, ?)",
        (ADMIN_ID, "Администратор", json.dumps([key for key in GRANTS if key != "verify1"])),
    )
    if not db.execute(
        "SELECT 1 FROM access_credentials WHERE profile_id = ?", (ADMIN_ID,)
    ).fetchone():
        set_credentials(db, ADMIN_ID, ADMIN_LOGIN.strip().lower(), ADMIN_PASSWORD)


def _serialize(row):
    return {
        "id": row["id"], "name": row["name"],
        "is_admin": bool(row["is_admin"]), "grants": json.loads(row["grants"]), "login": row["login"],
    }


def _profile(db, profile_id):
    row = db.execute("""
        SELECT p.*, c.login FROM access_profiles p
        LEFT JOIN access_credentials c ON c.profile_id = p.id WHERE p.id = ?
    """, (profile_id,)).fetchone()
    if row is None:
        raise HTTPException(403, "Профиль не найден")
    return {**_serialize(row), "direct_fields": DIRECT_FIELDS, "letter_templates": list(TEMPLATE_LABELS.items())}


def require_session(session):
    with connection() as db:
        _initialize(db)
        return session_profile_id(db, session)


def require_grant(session, grant):
    with connection() as db:
        _initialize(db)
        profile = _profile(db, session_profile_id(db, session))
        if grant not in profile["grants"]:
            raise HTTPException(403, f"Нет права: {GRANTS[grant]}")
        return profile["id"]


def _require_admin(db, session):
    if not _profile(db, session_profile_id(db, session))["is_admin"]:
        raise HTTPException(403, "Требуется профиль администратора")


class LoginInput(BaseModel):
    login: str = Field(min_length=1, max_length=254)
    password: str = Field(min_length=1, max_length=128)


class CredentialsInput(BaseModel):
    login: str = Field(min_length=1, max_length=254)
    password: str = Field(min_length=8, max_length=128)


class ProfileInput(CredentialsInput):
    name: str = Field(min_length=1, max_length=100)
    grants: list[Grant] = Field(default_factory=list, max_length=5)


class DisplayNameInput(BaseModel):
    name: str = Field(min_length=1, max_length=100)


class GrantInput(BaseModel):
    grants: list[Grant] = Field(max_length=5)


def valid_login(login):
    if "@" not in login:
        return bool(re.fullmatch(r"[a-z0-9_.-]{1,64}", login))
    local, domain = login.split("@", 1)
    if len(local) > 64 or not re.fullmatch(r"[a-z0-9_+-]+(?:\.[a-z0-9_+-]+)*", local):
        return False
    return "." in domain and all(
        re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label)
        for label in domain.split(".")
    )


def _set_credentials(db, target_id, data):
    login = data.login.strip().lower()
    if not valid_login(login):
        raise HTTPException(422, "Введите логин или адрес почты вида ivanov@example.ru")
    try:
        set_credentials(db, target_id, login, data.password)
    except sqlite3.IntegrityError as exc:
        raise HTTPException(409, "Такой логин уже используется") from exc


@router.post("/login")
def login(data: LoginInput, response: Response, session: SessionCookie = None):
    with connection() as db:
        _initialize(db)
        profile_id = authenticate(db, data.login.strip().lower(), data.password)
        if session:
            db.execute("DELETE FROM access_sessions WHERE token_hash = ?", (token_hash(session),))
        token = create_session(db, profile_id)
        profile = _profile(db, profile_id)
    response.set_cookie(
        COOKIE_NAME, token, max_age=SESSION_SECONDS, httponly=True,
        secure=SESSION_COOKIE_SECURE, samesite="strict",
    )
    return {"profile": profile, "grants": GRANTS, "subjects": SUBJECTS}


@router.post("/logout")
def logout(response: Response, session: SessionCookie = None):
    if session:
        with connection() as db:
            _initialize(db)
            db.execute("DELETE FROM access_sessions WHERE token_hash = ?", (token_hash(session),))
    response.delete_cookie(COOKIE_NAME)
    return {"ok": True}


@router.get("/me")
def current_profile(session: SessionCookie = None):
    with connection() as db:
        _initialize(db)
        return {"profile": _profile(db, session_profile_id(db, session)), "grants": GRANTS, "subjects": SUBJECTS}


@router.post("/presence")
def presence(session: SessionCookie = None):
    with connection() as db:
        _initialize(db)
        profile = _profile(db, session_profile_id(db, session))
        now = int(time.time())
        db.execute("""
            INSERT INTO access_presence (token_hash, seen_at) VALUES (?, ?)
            ON CONFLICT(token_hash) DO UPDATE SET seen_at = excluded.seen_at
        """, (token_hash(session), now))
        rows = db.execute("""
            SELECT p.grants, EXISTS (
                SELECT 1 FROM access_sessions s
                JOIN access_presence a ON a.token_hash = s.token_hash
                WHERE s.profile_id = p.id AND s.expires_at > ? AND a.seen_at >= ?
            ) AS online
            FROM access_profiles p JOIN access_credentials c ON c.profile_id = p.id
        """, (now, now - PRESENCE_WINDOW_SECONDS)).fetchall()

    counts = {key: {"allowed": 0, "online": 0} for key in (*GRANTS, "history")}
    for row in rows:
        # Count profiles once, even if a user is signed in from several browsers.
        for key in {*json.loads(row["grants"]), "history"} & counts.keys():
            counts[key]["allowed"] += 1
            counts[key]["online"] += row["online"]
    return {**counts, "profile": profile}


@router.get("/profiles")
def profiles(session: SessionCookie = None):
    with connection() as db:
        _initialize(db)
        _require_admin(db, session)
        return {"profiles": [
            _serialize(row) for row in db.execute("""
                SELECT p.*, c.login FROM access_profiles p
                LEFT JOIN access_credentials c ON c.profile_id = p.id ORDER BY p.id
            """)
        ]}


@router.post("/profiles")
def create_profile(data: ProfileInput, session: SessionCookie = None):
    name = data.name.strip()
    if not name:
        raise HTTPException(422, "Укажите имя профиля")
    with connection() as db:
        _initialize(db)
        _require_admin(db, session)
        cursor = db.execute(
            "INSERT INTO access_profiles (name, grants) VALUES (?, ?)",
            (name, json.dumps(list(dict.fromkeys(data.grants)))),
        )
        _set_credentials(db, cursor.lastrowid, data)
        return _profile(db, cursor.lastrowid)


@router.put("/profiles/{target_id}/grants")
def update_grants(target_id: int, data: GrantInput, session: SessionCookie = None):
    with connection() as db:
        _initialize(db)
        _require_admin(db, session)
        _profile(db, target_id)
        if target_id == ADMIN_ID and {"verify1", "verify"}.issubset(data.grants):
            raise HTTPException(422, "Для администратора выберите один режим")
        db.execute("UPDATE access_profiles SET grants = ? WHERE id = ?", (
            json.dumps(list(dict.fromkeys(data.grants))), target_id,
        ))
        return _profile(db, target_id)


@router.put("/profiles/{target_id}/name")
def update_display_name(target_id: int, data: DisplayNameInput, session: SessionCookie = None):
    name = data.name.strip()
    if not name:
        raise HTTPException(422, "Укажите имя пользователя")
    with connection() as db:
        _initialize(db)
        _require_admin(db, session)
        _profile(db, target_id)
        db.execute("UPDATE access_profiles SET name = ? WHERE id = ?", (name, target_id))
        return _profile(db, target_id)


@router.put("/profiles/{target_id}/credentials")
def update_credentials(target_id: int, data: CredentialsInput, session: SessionCookie = None):
    with connection() as db:
        _initialize(db)
        _require_admin(db, session)
        _profile(db, target_id)
        _set_credentials(db, target_id, data)
        return _profile(db, target_id)


@router.get("/analytics")
def analytics(session: SessionCookie = None):
    with connection() as db:
        _initialize(db)
        _require_admin(db, session)
        rows = db.execute("""
            SELECT p.id, p.name, e.action, COUNT(e.id) AS total
            FROM access_profiles p
            LEFT JOIN workflow_events e ON e.profile_id = p.id
            GROUP BY p.id, p.name, e.action
            ORDER BY p.id
        """)
        totals = {}
        for row in rows:
            item = totals.setdefault(row["id"], {
                "id": row["id"], "name": row["name"],
                "operations": {action: 0 for action in GRANTS},
            })
            if row["action"] in GRANTS:
                item["operations"][row["action"]] = row["total"]
        return list(totals.values())


@router.get("/ocr")
def read_ocr(session: SessionCookie = None):
    with connection() as db:
        _initialize(db)
        _require_admin(db, session)
    return load_settings()


@router.put("/ocr")
def save_ocr(data: OcrSettings, session: SessionCookie = None):
    with connection() as db:
        _initialize(db)
        _require_admin(db, session)
        db.execute("INSERT OR REPLACE INTO ocr_settings VALUES (1, ?)", (data.model_dump_json(),))
    return data


@router.post("/ocr/reset")
def reset_ocr(session: SessionCookie = None):
    return save_ocr(OcrSettings(), session)


class RegistryClearInput(BaseModel):
    confirm: Literal["CLEAR_REGISTRY"]


@router.post("/registry/clear")
def clear_registry(data: RegistryClearInput, session: SessionCookie = None):
    """Clear workflow data atomically, retaining users, grants and OCR settings."""
    with connection() as db:
        _initialize(db)
        _require_admin(db, session)
        db.execute("DELETE FROM operation_events")
        db.execute("DELETE FROM workflow_events")
        db.execute("DELETE FROM printed_documents")
        deleted = db.execute("DELETE FROM documents").rowcount
        db.execute("DELETE FROM people")
    return {"deleted": deleted}


@router.get("/osp/search")
def search_osp(q: str = "", offset: int = 0, session: SessionCookie = None):
    require_session(session)
    if len(q) > 100 or offset < 0:
        raise HTTPException(422, "Проверьте параметры поиска ОСП")
    with connection() as db:
        return osp_directory.search(db, q, offset)


@router.get("/osp/{code}")
def read_osp(code: str, session: SessionCookie = None):
    require_session(session)
    with connection() as db:
        return {"entry": osp_directory.lookup(db, code)}


@router.get("/osp")
def export_osp(session: SessionCookie = None):
    with connection() as db:
        _initialize(db)
        _require_admin(db, session)
        return Response(osp_directory.export_csv(db), media_type="text/csv", headers={
            "Content-Disposition": 'attachment; filename="osp.csv"', "Cache-Control": "no-store",
        })


@router.post("/osp")
def import_osp(file: UploadFile, session: SessionCookie = None):
    with connection() as db:
        _initialize(db)
        _require_admin(db, session)
        data = file.file.read(osp_directory.MAX_BYTES + 1)
        if len(data) > osp_directory.MAX_BYTES:
            raise HTTPException(413, "CSV превышает 5 МБ")
        try:
            entries = osp_directory.parse_csv(data)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        if not db.in_transaction:
            db.execute("BEGIN IMMEDIATE")
        counts = dict(added=0, updated=0, unchanged=0)
        for entry in entries:
            counts[osp_directory.put(db, entry, admin_import=True)] += 1
        return counts


@router.get("/registry.xlsx")
def export_registry(session: SessionCookie = None):
    from .registry_report import build_report

    with connection() as db:
        _initialize(db)
        _require_admin(db, session)
        content = build_report(db)
    return Response(content, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": 'attachment; filename="registry.xlsx"',
                             "Cache-Control": "no-store"})
