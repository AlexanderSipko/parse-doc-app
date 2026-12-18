"""Server-side validation for the verified document snapshot."""

import re
from datetime import date, datetime, timedelta, timezone


# Required keys from the verification form. Account numbers are checked separately.
REQUIRED_FIELDS = (
    "incoming_number", "incoming_date", "osp_code", "ssp_name", "osp_address",
    "resolution_date", "resolution_number", "proceeding_number", "proceeding_date",
    "osp_name", "client_full_name", "claimant", "enforcement_subject",
    "enforcement_amount", "remaining_amount", "principal_debt", "enforcement_fee",
    "recipient_bank", "bank_bik", "recipient_name", "recipient_bank_account",
    "recipient_inn", "recipient_kpp", "settlement_account", "osp_payment_name",
    "okato_oktmo", "uin", "kbk",
)


DEBTOR_FIELDS = ("birth_date", "client_inn")
DIRECT_FIELDS = (
    "incoming_number", "incoming_date", "osp_code", "ssp_name", "osp_name", "osp_address", "resolution_number", "resolution_date",
    "proceeding_number", "proceeding_date", "client_full_name", "enforcement_amount",
)


DATE_FIELDS = ("incoming_date", "resolution_date", "proceeding_date")
AMOUNT_FIELDS = ("enforcement_amount", "remaining_amount", "principal_debt", "enforcement_fee")


def closure_cells(account):
    if not account.get("closed"):
        return "", ""
    value = account.get("closed_date")
    return "Да", date.fromisoformat(value).strftime("%d.%m.%Y") if value else ""


def registry_cell(key, value):
    if key == "incoming_date" and value and valid_date(value):
        return date.fromisoformat(value).strftime("%d.%m.%Y")
    return value


def valid_date(value: str) -> bool:
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        return False
    try:
        date.fromisoformat(value)
        return True
    except ValueError:
        return False


def optional_proceeding_date(number):
    return bool(re.search(r"С\s*Д\s*$", number or "", re.I))


def invalid_mask_keys(values: dict[str, str]) -> list[str]:
    invalid = [key for key in DATE_FIELDS if key in values and not valid_date(values[key])
               and not (key == "proceeding_date" and not values[key]
                        and optional_proceeding_date(values.get("proceeding_number")))]
    invalid.extend(key for key in AMOUNT_FIELDS if key in values and not re.fullmatch(r"[0-9]+\.[0-9]{2}", values[key]))
    if values.get("birth_date") and not valid_date(values["birth_date"]):
        invalid.append("birth_date")
    invalid.extend(key for key, pattern in IDENTIFIERS.items() if key in values and not re.fullmatch(pattern, values.get(key, "")))
    today = datetime.now(timezone(timedelta(hours=3))).date().isoformat()
    if "incoming_date" not in invalid and values.get("incoming_date", "") > today:
        invalid.append("incoming_date")
    return invalid


# Format checks only. Keep identifiers as strings to retain leading zeros.
IDENTIFIERS = {
    "incoming_number": r"\S+",
    "osp_code": r"[0-9]{5}",
    "client_inn": r"[0-9]{10}",
    "bank_bik": r"[0-9]{9}",
    "recipient_bank_account": r"[0-9]{20}",
    "settlement_account": r"[0-9]{20}",
    "recipient_inn": r"(?:[0-9]{10}|[0-9]{12})",
    "recipient_kpp": r"[0-9]{4}[0-9A-Z]{2}[0-9]{3}",
    "okato_oktmo": r"[0-9]{8}(?:[0-9]{3})?",
    "uin": r"(?:0|[0-9]{20}|[0-9]{25})",
    "kbk": r"(?:0|[0-9]{20})",
}

def valid_account(fields):
    if len(fields) != 1:
        return False
    field = fields[0]
    number = (field["value"] or "").strip()
    return (field["key"] == "account_number" and field["verified"]
            and bool(re.fullmatch(r"[0-9]{20}", number)))


def process_payload(payload):
    """Project older snapshots onto the current form without rewriting the database."""
    return {
        "source_sha256": payload.get("source_sha256"),
        "layouts": payload.get("layouts", {}),
        "mode": payload.get("mode", 2),
        "debtor_type": payload.get("debtor_type"),
        "fields": [item for item in payload["fields"] if item["key"] in REQUIRED_FIELDS + DIRECT_FIELDS + DEBTOR_FIELDS],
        "accounts": [
            {"fields": [item for item in account["fields"] if item["key"] == "account_number"],
             "closed": account.get("closed", False), "closed_date": account.get("closed_date")}
            for account in payload["accounts"]
        ],
    }
