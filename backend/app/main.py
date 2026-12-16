"""HTTP endpoints for batch recognition."""

import asyncio
import hashlib
import os
import uuid
from concurrent.futures import ProcessPoolExecutor
from typing import Any

from pydantic import TypeAdapter, ValidationError

from fastapi import Form, FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware

from .access import require_grant, router as access_router
from .source_document import SheetLayout
from .sessions import SessionCookie
from .config import ALLOWED_EXTENSIONS, CPU_WORKERS, MAX_BATCH_FILES, MAX_FILE_BYTES, MAX_PAGES
from .ocr_settings import load_settings
from .pipeline import process_document
from .registry_api import router as registry_router
from .upload_limits import UploadLimits

app = FastAPI(title="Document Verification API", version="0.1.0")
app.add_middleware(UploadLimits)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Content-Disposition"],
)
app.include_router(registry_router)
app.include_router(access_router)
pool = ProcessPoolExecutor(max_workers=CPU_WORKERS)


@app.get("/api/health")
def health() -> dict[str, Any]:
    return {"status": "ok", "engine": "cpu", "workers": CPU_WORKERS, "ocr": "tesseract"}


def _file_error(filename: str, message: str) -> dict[str, Any]:
    return {
        "document_id": str(uuid.uuid4()), "filename": filename,
        "status": "error", "error": message,
    }


async def _parse_upload(upload: UploadFile, layouts, ocr, expected_sha256=None) -> dict[str, Any]:
    name = upload.filename or "document"
    extension = os.path.splitext(name)[1].lower()
    try:
        if extension not in ALLOWED_EXTENSIONS:
            return _file_error(name, "Unsupported file type")

        payload = await upload.read(MAX_FILE_BYTES + 1)
        if len(payload) > MAX_FILE_BYTES:
            return _file_error(name, "File exceeds configured size limit")

        digest = hashlib.sha256(payload).hexdigest()
        if expected_sha256 and digest != expected_sha256:
            return _file_error(name, "Файл отличается от оригинала. Выберите исходный файл без изменений.")
        loop = asyncio.get_running_loop()
        result = await loop.run_in_executor(pool, process_document, name, extension, payload, MAX_PAGES, layouts, ocr)
        return {**result, "source_sha256": digest, "layouts": layouts}
    except Exception as exc:
        return _file_error(name, str(exc))


@app.post("/api/v1/documents/parse")
async def parse_documents(
    files: list[UploadFile] = File(...), layout: str = Form("{}"),
    expected_sha256: str | None = Form(None, pattern="^[a-f0-9]{64}$"),
    mode: int = Form(2, ge=1, le=2), session: SessionCookie = None,
) -> dict[str, Any]:
    require_grant(session, "verify1" if mode == 1 else "verify")
    if len(files) > MAX_BATCH_FILES:
        raise HTTPException(413, f"В пакете разрешено до {MAX_BATCH_FILES} файлов")

    try:
        settings = TypeAdapter(dict[int, SheetLayout]).validate_json(layout)
    except ValidationError as exc:
        raise HTTPException(422, "Неверная разметка листа") from exc
    if settings and (len(files) != 1 or min(settings) < 1 or max(settings) > MAX_PAGES):
        raise HTTPException(422, "Для разметки выберите один документ и допустимый номер листа")
    layouts = {key: value.model_dump() for key, value in settings.items()}
    # gather preserves input order. Each upload reports its own failure.
    ocr = load_settings()
    results = await asyncio.gather(*(_parse_upload(upload, layouts, ocr, expected_sha256) for upload in files))
    return {
        "batch_id": str(uuid.uuid4()),
        "engine": "cpu",
        "document_count": len(results),
        "results": results,
    }
