"""Read-only exports of checked registry snapshots."""
from datetime import date
from decimal import Decimal
from io import BytesIO
from zipfile import ZIP_DEFLATED, ZipFile

from .letter_catalog import CATALOG, TEMPLATES
from .registry_store import RegistryConflict, list_people
from .word_template import WordTemplate

DIRECT_TEMPLATE = TEMPLATES / "letter_direct.docx"
TEMPLATE = TEMPLATES / "letter.docx"


def rubles(value):
    return f"{Decimal(value):,.2f}".replace(",", " ").replace(".", ",")


FILTERS = dict(
    ru_date=lambda value: date.fromisoformat(value).strftime("%d.%m.%Y"),
    rubles=rubles,
)


def letter_context(document):
    """Map saved values to template variables without using raw OCR or profile data."""
    fields = {f["key"]: f["value"] for f in document["fields"] if f.get("verified")}
    if not document["accounts"]:
        raise RegistryConflict("В документе нет счетов должника.")
    accounts = []
    for account in document["accounts"]:
        number = next((f["value"] for f in account["fields"]
                       if f["key"] == "account_number" and f.get("verified")), None)
        if not number:
            raise RegistryConflict("Проверьте номера счетов перед формированием письма.")
        accounts.append(number)
    return dict(fields=fields, accounts=accounts, document_id=document["id"], filename=document["filename"])


def export_letters(document_id=None, expected_template=None, ids=None):
    # One snapshot for the whole archive. Archived documents are excluded by active.
    documents = [
        doc for person in list_people("active") for doc in person["documents"]
        if doc["status"] == "checked" and (document_id is None or doc["id"] == document_id)
    ]
    if ids is not None:
        documents = [doc for doc in documents if doc["id"] in ids]
        if len(documents) != len(ids):
            raise RegistryConflict("Состав очереди печати изменился. Обновите реестр.")
    if not documents:
        raise RegistryConflict("Нет доступных для печати документов. Обновите реестр.")
    templates = {}

    def render(doc):
        context = letter_context(doc)
        # Older mode 1 records were captured with the complete form.
        direct = doc["mode"] == 1 and "incoming_number" in context["fields"]
        key = doc["template_key"]
        if key not in CATALOG:
            raise RegistryConflict("Сохранённый шаблон удалён. Выберите другой шаблон в карточке.")
        if expected_template is not None and key != expected_template:
            raise RegistryConflict("Шаблон изменился. Обновите реестр и проверьте выбор.")
        path = TEMPLATES / f"{key}.docx"
        direct_path = TEMPLATES / f"{key}_direct.docx"
        if direct and direct_path.is_file():
            path = direct_path
        if path not in templates:
            templates[path] = WordTemplate(path, FILTERS)
        return templates[path].render(context)

    if document_id is not None:
        return render(documents[0])

    output = BytesIO()
    with ZipFile(output, "w", compression=ZIP_DEFLATED) as archive:
        for index, doc in enumerate(documents, 1):
            # Never use user-provided paths or personal data in archive entry names.
            archive.writestr(f"letter-{index:04d}.docx", render(doc))
    return output.getvalue()
