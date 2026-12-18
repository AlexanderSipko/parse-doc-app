"""Administrative export. Read documents and workflow events in one snapshot."""
import json
from datetime import datetime, timezone
from io import BytesIO

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

from .access_labels import ROUTES
from .registry_statistics import append_statistics
from .registry_validation import closure_cells, registry_cell
from .letter_catalog import TEMPLATE_LABELS

STATUSES = {
    "verified": "Ожидает внесения", "entered": "Внесён в систему",
    "returned": "На исправлении", "checked": "Готов к печати", "printed": "Напечатано",
}


def comparison(before, after):
    if not before:
        return "Не найдено" if after else "Оба пусты"
    if not after:
        return "Удалено"
    return "Совпадает" if before == after else "Исправлено"


def account_pairs(original, verified):
    # Match exact values first so reordering or removing a row cannot shift the rest.
    remaining = list(verified)
    unmatched = []
    for value in original:
        if value in remaining:
            remaining.remove(value)
            yield value, value
        else:
            unmatched.append(value)
    for value in unmatched:
        yield value, remaining.pop(0) if remaining else None
    for value in remaining:
        yield None, value


EVENT_LABELS = {
    "recognition_retry": "Повтор после изменения листов",
    "recognition_requested": "Запрос распознавания", "recognition_start": "Начало распознавания",
    "recognition_end": "Конец распознавания", "recognition_error": "Ошибка распознавания",
    "review_start": "Начало проверки", "review_pause": "Пауза проверки",
    "review_resume": "Продолжение проверки", "verify": "Проверка сохранена",
    "enter": "Внесено в приложение", "check": "Второй контроль пройден",
    "return": "На исправление", "back_to_verification": "Возврат на верификацию",
    "back_to_transfer": "Возврат на внесение", "back_to_control": "Возврат из печати",
    "back_to_print": "Возврат из истории", "template_selected": "Выбран шаблон",
    "letter_generated": "Сформировано письмо", "print": "Отмечена печать",
}


def append_event_log(book, db, numbers):
    sheet = book.create_sheet("События")
    # Mark first saves in one pass so Excel does not rescan all preceding rows per event.
    seen = set()
    staff = {}
    sheet.append(["ID события", "ID операции", "ID поступления", "Номер СЭД", "ID сессии",
                  "ID сотрудника", "Сотрудник", "Логин", "Время UTC", "Код", "Событие",
                  "ID попытки", "Распознавание, с", "Открытая форма на момент события, с",
                  "Первая проверка поступления", "Проверка завершена, с"])
    for index, row in enumerate(db.execute("""
        SELECT e.*, p.name, c.login FROM operation_events e
        LEFT JOIN access_profiles p ON p.id=e.profile_id
        LEFT JOIN access_credentials c ON c.profile_id=e.profile_id
        ORDER BY e.id
    """), start=2):
        action = row["action"]
        timestamp = datetime.fromisoformat(row["occurred_at"]).astimezone(timezone.utc).replace(tzinfo=None)
        seconds = row["duration_ms"] / 1000 if row["duration_ms"] is not None else None
        first = None
        if action == "verify":
            first = int(row["document_id"] not in seen)
            seen.add(row["document_id"])
            staff[row["profile_id"]] = row["name"] or row["login"] or "Без имени"
        sheet.append([row["id"], row["operation_id"], row["document_id"], numbers.get(row["document_id"]),
                      row["session_id"], row["profile_id"], row["name"], row["login"], timestamp,
                      action, EVENT_LABELS.get(action, action), row["attempt_id"],
                      seconds if row["attempt_id"] else None, seconds if not row["attempt_id"] else None,
                      first, seconds if action == "verify" else None])
        sheet.cell(index, 9).number_format = "dd.mm.yyyy hh:mm:ss.000"
    return staff


def build_report(db):
    book = Workbook()
    docs = book.active
    docs.title = "Документы"
    accounts = book.create_sheet("Счета")
    quality = book.create_sheet("Сверка полей")
    events = book.create_sheet("Операции")
    accounts.append(["ID поступления", "Номер СЭД", "Номер счёта", "Счёт закрыт", "Дата закрытия"])
    quality.append(["ID поступления", "Номер СЭД", "Маршрут", "Ключ", "Поле",
                    "Распознано", "Проверено", "Результат"])
    events.append(["ID поступления", "Дата и время UTC", "Сотрудник", "Операция"])
    if not db.in_transaction:
        db.execute("BEGIN")
    rows = db.execute("""
        SELECT d.*, t.template_key, h.printed_at FROM documents d
        LEFT JOIN printed_documents h ON h.document_id=d.id
        LEFT JOIN document_templates t ON t.document_id=d.id
        ORDER BY d.updated_at, d.id
    """).fetchall()
    for event in db.execute("""
        SELECT e.document_id, e.created_at, p.name, e.action FROM workflow_events e
        LEFT JOIN access_profiles p ON p.id=e.profile_id ORDER BY e.id
    """):
        events.append(list(event))
    columns = {}
    for row in rows:
        for field in json.loads(row["payload"])["fields"]:
            columns[field["key"]] = field.get("label") or field["key"]
    docs.append(["ID поступления", "Файл", "Маршрут", "Статус", "Обновлено UTC", "Тип письма",
                 *columns.values(), "SHA-256"])
    numbers = {}
    for row in rows:
        data = json.loads(row["payload"])
        original = data.get("recognition")
        values = {f["key"]: f.get("value") for f in data["fields"]}
        number = values.get("incoming_number")
        numbers[row["id"]] = number
        route = ROUTES[data.get("mode", 2)]
        status = "printed" if row["printed_at"] else row["status"]
        docs.append([row["id"], row["filename"], route, STATUSES[status], row["printed_at"] or row["updated_at"],
                     TEMPLATE_LABELS.get(row["template_key"], row["template_key"]),
                     *(registry_cell(key, values.get(key)) for key in columns), data.get("source_sha256")])
        prefix = [row["id"], number, route]
        for field in data["fields"]:
            key = field["key"]
            before = original["fields"].get(key) if original else None
            after = values[key]
            if key in ("incoming_number", "incoming_date", "ssp_name"):
                result = "Ручной ввод"
            elif not original:
                result = "Нет исходных данных"
            else:
                result = comparison(before, after)
            quality.append([*prefix, key, columns[key], before, after, result])
        verified = [a["fields"][0]["value"] for a in data["accounts"] if a["fields"]]
        for account in data["accounts"]:
            if account["fields"]:
                accounts.append([row["id"], number, account["fields"][0]["value"], *closure_cells(account)])
        for before, after in account_pairs(original["accounts"] if original else [], verified):
            quality.append([*prefix, "account_number", "Счёт должника", before, after,
                            comparison(before, after) if original else "Нет исходных данных"])

    staff = append_event_log(book, db, numbers)
    for sheet in book:
        sheet.freeze_panes = "B2"
        sheet.auto_filter.ref = sheet.dimensions
        for cell in sheet[1]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="114870")
            sheet.column_dimensions[get_column_letter(cell.column)].width = max(28, len(cell.value) + 4)
        for line in sheet:
            for cell in line:
                if isinstance(cell.value, str):
                    cell.data_type = "s"
    # Create trusted formulas only after forcing all user-supplied values to text.
    append_statistics(book, staff)
    output = BytesIO()
    book.save(output)
    return output.getvalue()
