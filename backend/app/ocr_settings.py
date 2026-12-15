"""Shared CPU OCR settings, captured once at batch submission."""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .registry_store import connection


class OcrSettings(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    profile: Literal["auto", "standard", "enhanced", "maximum"] = "auto"
    enlargement: int = Field(default=3, ge=1, le=4)
    contrast: bool = True
    denoise: bool = True
    deskew: bool = True
    sharpen: bool = True
    retry: bool = True
    threshold: int = Field(default=70, ge=1, le=100)


def load_settings():
    with connection() as db:
        row = db.execute("SELECT settings FROM ocr_settings WHERE id=1").fetchone()
    return OcrSettings.model_validate_json(row[0]) if row else OcrSettings()
