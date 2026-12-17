"""Ordered template keys shared by the registry and the print controls."""
import json
import re
from pathlib import Path

TEMPLATES = Path(__file__).with_name("templates")


def load_catalog():
    entries = json.loads((TEMPLATES / "catalog.json").read_text(encoding="utf-8"))
    if not isinstance(entries, dict) or not entries:
        raise ValueError("Добавьте шаблоны в templates/catalog.json")
    for key, entry in entries.items():
        # Existing installations may still have a single title per template.
        if isinstance(entry, str):
            entry = {"label": entry, "filename": entry}
        if not isinstance(entry, dict):
            raise ValueError(f"Некорректное описание шаблона {key}")
        label, filename = entry.get("label"), entry.get("filename")
        if not re.fullmatch(r"[\w-]+", key) or not all(isinstance(v, str) and v.strip() for v in (label, filename)):
            raise ValueError(f"Некорректное описание шаблона {key}")
        entries[key] = {"label": label.strip(), "filename": filename.strip()}
        if not (TEMPLATES / f"{key}.docx").is_file():
            raise ValueError(f"Не найден файл шаблона {key}.docx")
    return entries


CATALOG = load_catalog()
DEFAULT_TEMPLATE = next(iter(CATALOG))

# Keep the API order stable. Only the displayed list is sorted.
TEMPLATE_LABELS = {key: entry["label"] for key, entry in CATALOG.items()}
