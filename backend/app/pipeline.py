"""Process a single document inside a CPU worker."""

import uuid
from typing import Any

from .field_parser import DocumentParser
from .parse_context import DocumentContext
from .ocr_settings import OcrSettings
from .page_reader import read_pages


def process_document(filename: str, suffix: str, payload: bytes, max_pages: int, layouts=None, ocr=None) -> dict[str, Any]:
    identity = {"document_id": str(uuid.uuid4()), "filename": filename}
    try:
        ocr = ocr or OcrSettings()
        pages = read_pages(suffix, payload, max_pages, layouts, ocr)
        document = DocumentContext(pages)
        fields, accounts = DocumentParser().parse(document)
        return {
            **identity,
            "status": "processed",
            "engine": "cpu",
            "ocr_settings": ocr.model_dump(),
            "pages": pages,
            "fields": fields,
            "accounts": accounts,
            "quality": {
                "text_chars": len(document.text),
                "ocr_pages": sum(page["source"] == "tesseract_cpu" for page in pages),
                "needs_review": sum(field["status"] != "found" for field in fields),
            },
        }
    except Exception as exc:
        return {
            **identity, "status": "error", "error": str(exc),
            "pages": [], "fields": [], "accounts": [],
        }
