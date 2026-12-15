"""Ordered template keys shared by the registry and the print controls."""
import json
import re
from pathlib import Path

TEMPLATES = Path(__file__).with_name("templates")


def load_catalog():
    entries = json.loads((TEMPLATES / "catalog.json").read_text(encoding="utf-8"))
    if not isinstance(entries, dict) or not entries:
        raise ValueError("Добавьте шаблоны в templates/catalog.json")
    for key, label in entries.items():
        if not re.fullmatch(r"[\w-]+", key) or not isinstance(label, str) or not label.strip():
            raise ValueError(f"Некорректное описание шаблона {key}")
        if not (TEMPLATES / f"{key}.docx").is_file():
            raise ValueError(f"Не найден файл шаблона {key}.docx")
    return entries


CATALOG = load_catalog()
DEFAULT_TEMPLATE = next(iter(CATALOG))
