"""Registry API for manual transfer and second review."""

from decimal import InvalidOperation
from io import BytesIO
from typing import Literal
from urllib.parse import quote
from zipfile import BadZipFile
from xml.parsers.expat import ExpatError

from jinja2 import TemplateError
from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, Field
from uuid import UUID

from . import operation_events

from .incoming_numbers import DuplicateIncomingNumber
from .osp_directory import DirectoryConflict
from .access import require_grant, require_session
from .letters import letter_download
from .word_template import DOCX_TYPE
from .source_document import SheetLayout
from .sessions import SessionCookie
from .subjects import SUBJECTS
from .registry_validation import closure_cells, registry_cell, DIRECT_FIELDS, REQUIRED_FIELDS, invalid_mask_keys, optional_proceeding_date, valid_account, valid_date
from .registry_store import (
    connection, delete_returned, choose_templates, RegistryConflict, field_value, list_people,
    save_document, transition_batch, transition_document,
)

router = APIRouter(prefix="/api/v1/registry", tags=["registry"])


class ReviewField(BaseModel):
    key: str
    label: str
    value: str | None = None
    verified: bool = False


class ReviewAccount(BaseModel):
    closed: bool = False
    closed_date: str | None = None
    fields: list[ReviewField] = Field(max_length=20)


class RecognitionSnapshot(BaseModel):
    fields: dict[str, str | None] = Field(max_length=80)
    accounts: list[str] = Field(max_length=100)


class ReviewTiming(BaseModel):
    operation_id: UUID
    visible_ms: int = Field(ge=0, le=2**53-1)


class ReviewActivity(ReviewTiming):
    document_id: str = Field(min_length=1, max_length=100)
    mode: Literal[1, 2]
    action: Literal["review_start", "review_pause", "review_resume"]


@router.post("/activity")
def activity(data: ReviewActivity, session: SessionCookie = None):
    actor = require_grant(session, "verify1" if data.mode == 1 else "verify")
    with connection() as db:
        operation_events.record(db, data.document_id, actor, session, data.action,
                                operation=data.operation_id, duration=data.visible_ms)
    return {"ok": True}


class ReviewSubmission(BaseModel):
    timing: ReviewTiming | None = None
    correction: bool = False
    recognition: RecognitionSnapshot | None = None
    source_sha256: str | None = Field(default=None, pattern="^[a-f0-9]{64}$")
    layouts: dict[int, SheetLayout] = Field(default_factory=dict)
    osp_revision: int | None = Field(default=None, ge=1)
    mode: Literal[1, 2] = 2
    debtor_type: Literal["person", "company"] | None = None
    document_id: str = Field(min_length=1, max_length=100)
    filename: str = Field(min_length=1, max_length=512)
    person_id: int | None = None
    fields: list[ReviewField] = Field(max_length=80)
    accounts: list[ReviewAccount] = Field(max_length=100)


@router.get("/people")
def people(scope: Literal["all", "active", "history"] = "all", session: SessionCookie = None):
    require_session(session)
    return list_people(scope)


@router.post("/documents")
def submit(submission: ReviewSubmission, session: SessionCookie = None):
    actor_id = require_grant(session, "verify1" if submission.mode == 1 else "verify")
    fields = [item.model_dump() for item in submission.fields]
    accounts = [item.model_dump() for item in submission.accounts]
    required = DIRECT_FIELDS if submission.mode == 1 else REQUIRED_FIELDS
    required += ("client_inn" if submission.debtor_type == "company" else "birth_date",)
    sd = optional_proceeding_date(field_value(fields, "proceeding_number"))
    missing = [key for key in required if not (sd and key == "proceeding_date") and not field_value(fields, key)]
    if missing:
        raise HTTPException(422, f"Не заполнены обязательные поля: {', '.join(missing)}")
    keys = {item["key"] for item in fields}
    if len(fields) != len(keys) or keys.difference(required):
        raise HTTPException(422, "Лишние или повторяющиеся поля постановления")
    if submission.debtor_type == "company":
        if len(field_value(fields, "client_inn")) != 10:
            raise HTTPException(422, "ИНН организации должен содержать 10 цифр")
    if "enforcement_subject" in required and field_value(fields, "enforcement_subject") not in SUBJECTS:
        raise HTTPException(422, "Выберите предмет исполнения из справочника")
    if not accounts:
        raise HTTPException(422, "Добавьте хотя бы один банковский счёт")
    invalid = invalid_mask_keys({key: field_value(fields, key) for key in keys})
    if invalid:
        raise HTTPException(422, f"Неверный формат: {', '.join(invalid)}")
    if any(str(item["value"] or "").strip() and not item["verified"] for item in fields):
        raise HTTPException(422, "Подтвердите заполненные поля")
    for account in accounts:
        closed_date = account["closed_date"]
        if closed_date and (not account["closed"] or not valid_date(closed_date)):
            raise HTTPException(422, "Проверьте отметку и дату закрытия счёта")
    if not all(valid_account(account["fields"]) for account in accounts):
        raise HTTPException(422, "Проверьте каждый счёт должника. Номер должен содержать 20 цифр.")
    try:
        return save_document(submission.document_id, submission.filename, fields, accounts, None if submission.debtor_type == "person" else submission.person_id, actor_id, submission.mode, submission.debtor_type,
                             session=session, timing=submission.timing.model_dump(mode="json") if submission.timing else None,
                             correction=submission.correction, osp_revision=submission.osp_revision, source_sha256=submission.source_sha256,
                             recognition=submission.recognition.model_dump() if submission.recognition else None,
                             layouts={k: v.model_dump() for k, v in submission.layouts.items()})
    except DuplicateIncomingNumber as exc:
        raise HTTPException(409, {"code": "duplicate_incoming_number", "message": str(exc),
                                  "suggestion": exc.suggestion}) from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except (RegistryConflict, DirectoryConflict) as exc:
        raise HTTPException(409, str(exc)) from exc


@router.delete("/documents/{document_id}")
def remove_returned(document_id: str, mode: int, session: SessionCookie = None):
    if mode not in (1, 2):
        raise HTTPException(422, "Неизвестный маршрут")
    require_grant(session, "verify1" if mode == 1 else "verify")
    try:
        return delete_returned(document_id, mode)
    except RegistryConflict as exc:
        raise HTTPException(409, str(exc)) from exc


TRANSITION_GRANTS = {
    "enter": "enter",
    "check": "check",
    "return": "check",
    "print": "print",
    "back_to_verification": "enter",
    "back_to_transfer": "check",
    "back_to_control": "print",
    "back_to_print": "print",
}


@router.post("/documents/{document_id}/{action}")
def transition(
    document_id: str, action: Literal[
        "enter", "check", "return", "print",
        "back_to_verification", "back_to_transfer", "back_to_control", "back_to_print",
    ],
    session: SessionCookie = None,
):
    actor_id = require_grant(session, TRANSITION_GRANTS[action])
    try:
        return transition_document(document_id, action, actor_id, session)
    except RegistryConflict as exc:
        raise HTTPException(409, str(exc)) from exc


class Selection(BaseModel):
    ids: list[str] = Field(min_length=1, max_length=500)


@router.post("/batch/{action}")
def change_batch(
    action: Literal["enter", "check", "return", "print", "back_to_verification",
                    "back_to_transfer", "back_to_control", "back_to_print"],
    selection: Selection, session: SessionCookie = None,
):
    actor = require_grant(session, TRANSITION_GRANTS[action])
    try:
        return transition_batch(selection.ids, action, actor, session)
    except RegistryConflict as exc:
        raise HTTPException(409, str(exc)) from exc


EXPORT_GRANTS = {"transfer": "enter", "control": "check", "letters": "print", "history": "print"}


@router.post("/exports/{kind}")
def export_selection(kind: Literal["transfer", "control", "letters", "history"],
                     selection: Selection, session: SessionCookie = None):
    require_grant(session, EXPORT_GRANTS[kind])
    return workbook_response(kind, set(selection.ids))


@router.get("/exports/{kind}")
def export(kind: Literal["transfer", "control", "letters", "history"], document_id: str | None = None,
           session: SessionCookie = None):
    require_grant(session, EXPORT_GRANTS[kind])
    return workbook_response(kind, {document_id} if document_id is not None else None)


def workbook_response(kind, ids):
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    from openpyxl.utils import get_column_letter

    statuses = {
        "transfer": {"verified"},
        "control": {"entered", "returned"},
        "letters": {"checked"},
        "history": {"printed"},
    }[kind]
    documents = [
        (person, document)
        for person in list_people("history" if kind == "history" else "active")
        for document in person["documents"]
        if document["status"] in statuses and (ids is None or document["id"] in ids)
        and not (kind == "control" and document["mode"] == 1)
    ]
    if ids is not None and len(documents) != len(ids):
        raise HTTPException(409, "Состав колонки изменился. Обновите реестр и проверьте выбор.")
    columns = {
        field["key"]: field["label"]
        for _, document in documents for field in document["fields"]
    }
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Документы"
    sheet.append(["Карточка", "Документ", "Статус", "Обновлено", *columns.values(), "Номера счетов"])
    sheet.cell(1, sheet.max_column + 1, "ID поступления")
    details = workbook.create_sheet("Счета")
    details.append(["ID поступления", "ФИО или наименование должника", "Номер постановления", "Номер счёта", "Счёт закрыт", "Дата закрытия"])
    for person, document in documents:
        values = {field["key"]: field["value"] for field in document["fields"]}
        accounts = [
            field_value(account["fields"], "account_number") for account in document["accounts"]
        ]
        for account in document["accounts"]:
            details.append([document["id"], values.get("client_full_name"), values.get("resolution_number"),
                            field_value(account["fields"], "account_number"), *closure_cells(account)])
        sheet.append([
            values.get("client_full_name") or person["name"], document["filename"], document["status"], document["updated_at"],
            *(registry_cell(key, values.get(key)) for key in columns), ", ".join(accounts), document["id"],
        ])
    # Preserve identifiers as text and prevent input beginning with '=' becoming a formula.
    for tab in (sheet, details):
        tab.freeze_panes = "C2"
        tab.auto_filter.ref = tab.dimensions
        for cell in tab[1]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="114870")
            tab.column_dimensions[get_column_letter(cell.column)].width = max(24, len(cell.value) + 4)
        for row in tab.iter_rows():
            for cell in row:
                if isinstance(cell.value, str):
                    cell.data_type = "s"
    output = BytesIO()
    workbook.save(output)
    return Response(
        output.getvalue(),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{kind}.xlsx"'},
    )

class TemplateChoice(BaseModel):
    key: str


class TemplateSelection(Selection):
    key: str


@router.post("/letters/templates")
def select_templates(choice: TemplateSelection, session: SessionCookie = None):
    return _save_templates(choice.ids, choice.key, session)


@router.post("/letters/{document_id}/template")
def select_template(document_id: str, choice: TemplateChoice, session: SessionCookie = None):
    return _save_templates([document_id], choice.key, session)


def _save_templates(ids, key, session):
    actor = require_grant(session, "print")
    try:
        return choose_templates(ids, key, actor, session)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except RegistryConflict as exc:
        raise HTTPException(409, str(exc)) from exc


@router.post("/letters/selection")
def selected_letters(selection: Selection, session: SessionCookie = None):
    actor = require_grant(session, "print")
    return _letter_response(actor, session, ids=set(selection.ids))


@router.get("/letters")
def letters(document_id: str | None = None, session: SessionCookie = None, template: str | None = None):
    actor = require_grant(session, "print")
    return _letter_response(actor, session, document_id, template)


def _letter_response(actor, session, document_id=None, template=None, ids=None):
    try:
        rendered = []
        filename, content = letter_download(document_id, template, ids, rendered)
        with connection() as db:
            for doc_id in rendered:
                operation_events.record(db, doc_id, actor, session, "letter_generated")
    except RegistryConflict as exc:
        raise HTTPException(409, str(exc)) from exc
    except (TemplateError, InvalidOperation, ValueError, BadZipFile, ExpatError, OSError) as exc:
        raise HTTPException(422, "Не удалось сформировать письмо. Проверьте шаблон и данные.") from exc
    archive = document_id is None
    fallback = "letters.zip" if archive else "letter.docx"
    disposition = f"""attachment; filename="{fallback}"; filename*=UTF-8''{quote(filename, safe='')}"""
    return Response(content, media_type="application/zip" if archive else DOCX_TYPE,
                    headers={"Content-Disposition": disposition,
                             "Cache-Control": "no-store"})
