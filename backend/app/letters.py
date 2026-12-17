"""Read-only exports of checked registry snapshots."""
import re
from datetime import date
from decimal import Decimal
from io import BytesIO
from zipfile import ZIP_DEFLATED, ZipFile

from .letter_catalog import CATALOG, TEMPLATES
from .registry_store import RegistryConflict, letter_documents, field_value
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
    """Map saved values to template variables and the verifier’s display name and login to Word variables."""
    fields = {f["key"]: f["value"] for f in document["fields"] if f.get("verified")}
    if not document["accounts"]:
        raise RegistryConflict("В документе нет счетов должника.")
    accounts = []
    account_details = []
    for account in document["accounts"]:
        number = next((f["value"] for f in account["fields"]
                       if f["key"] == "account_number" and f.get("verified")), None)
        if not number:
            raise RegistryConflict("Проверьте номера счетов перед формированием письма.")
        accounts.append(number)
        account_details.append(dict(number=number, closed=account.get("closed", False),
                                    closed_date=account.get("closed_date")))
    return dict(fields=fields, accounts=accounts, account_details=account_details, document_id=document["id"], filename=document["filename"],
                verifier_name=document.get("verifier_name", ""), verifier_login=document.get("verifier_login", ""))


def letter_filename(doc, used):
    # Use a flat portable filename, even for incoming numbers containing slashes.
    number = field_value(doc["fields"], "incoming_number")
    parts = [number, field_value(doc["fields"], "client_full_name"), CATALOG.get(doc.get("template_key"), {}).get("filename", "")]
    # Reserve room for all three parts, the collision suffix and extension.
    clean = [re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "-", part).strip(" .-") for part in parts]
    sizes = [len(part.encode()) for part in clean]
    while sum(sizes) > 236:
        longest = sizes.index(max(sizes))
        sizes[longest] = max(0, sizes[longest] - max(1, (sum(sizes) - 236) // 3))
    stem = " ".join(part.encode()[:size].decode(errors="ignore").rstrip(" .")
                    for part, size in zip(clean, sizes) if part)
    if not stem:
        stem = "letter-" + re.sub(r"[^a-zA-Z0-9_-]", "-", doc["id"][:12])
    if re.fullmatch(r"CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9]", stem.split(".")[0], re.I):
        stem = "-" + stem
    name = stem + ".docx"
    suffix = 1
    while name.casefold() in used:
        name = f"{stem}-{suffix:03d}.docx"
        suffix += 1
    used.add(name.casefold())
    return name


def export_letters(document_id=None, expected_template=None, ids=None):
    return letter_download(document_id, expected_template, ids)[1]


def letter_download(document_id=None, expected_template=None, ids=None, rendered=None):
    documents = letter_documents(document_id)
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
        content = templates[path].render(context)
        if rendered is not None:
            rendered.append(doc["id"])
        return content

    if document_id is not None:
        return letter_filename(documents[0], set()), render(documents[0])

    output = BytesIO()
    with ZipFile(output, "w", compression=ZIP_DEFLATED) as archive:
        used = set()
        for doc in documents:
            archive.writestr(letter_filename(doc, used), render(doc))
    return "letters.zip", output.getvalue()
