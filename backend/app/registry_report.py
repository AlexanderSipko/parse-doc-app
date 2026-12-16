"""Administrative export. Read documents and workflow events in one snapshot."""
import json
from io import BytesIO

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

from .access_labels import ROUTES
from .registry_validation import registry_cell
from .letter_catalog import CATALOG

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


def build_report(db):
    book = Workbook()
    docs = book.active
    docs.title = "Документы"
    accounts = book.create_sheet("Счета")
    quality = book.create_sheet("Сверка полей")
    events = book.create_sheet("Операции")
    accounts.append(["ID поступления", "Номер СЭД", "Номер счёта"])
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
    for row in rows:
        data = json.loads(row["payload"])
        original = data.get("recognition")
        values = {f["key"]: f.get("value") for f in data["fields"]}
        number = values.get("incoming_number")
        route = ROUTES[data.get("mode", 2)]
        status = "printed" if row["printed_at"] else row["status"]
        docs.append([row["id"], row["filename"], route, STATUSES[status], row["printed_at"] or row["updated_at"],
                     CATALOG.get(row["template_key"], row["template_key"]),
                     *(registry_cell(key, values.get(key)) for key in columns), data.get("source_sha256")])
        prefix = [row["id"], number, route]
        for field in data["fields"]:
            key = field["key"]
            before = original["fields"].get(key) if original else None
            after = values[key]
            if key in ("incoming_number", "incoming_date"):
                result = "Ручной ввод"
            elif not original:
                result = "Нет исходных данных"
            else:
                result = comparison(before, after)
            quality.append([*prefix, key, columns[key], before, after, result])
        verified = [a["fields"][0]["value"] for a in data["accounts"] if a["fields"]]
        for value in verified:
            accounts.append([row["id"], number, value])
        for before, after in account_pairs(original["accounts"] if original else [], verified):
            quality.append([*prefix, "account_number", "Счёт должника", before, after,
                            comparison(before, after) if original else "Нет исходных данных"])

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
    output = BytesIO()
    book.save(output)
    return output.getvalue()
