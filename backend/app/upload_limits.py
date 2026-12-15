"""Reject oversized uploads and busy batches before parsing multipart."""

from starlette.exceptions import HTTPException
from starlette.responses import JSONResponse

from .config import MAX_ACTIVE_BATCHES, MAX_BATCH_BYTES, RETRY_AFTER_SECONDS

PARSE_PATH = "/api/v1/documents/parse"


class UploadLimits:
    def __init__(self, app):
        self.app = app
        self.active_batches = 0

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["method"] != "POST" or scope["path"] != PARSE_PATH:
            await self.app(scope, receive, send)
            return

        headers = dict(scope["headers"])
        length = headers.get(b"content-length", b"")
        if length.isdigit() and int(length) > MAX_BATCH_BYTES:
            await JSONResponse({"detail": "Пакет превышает лимит размера"}, 413)(scope, receive, send)
            return
        if self.active_batches >= MAX_ACTIVE_BATCHES:
            await JSONResponse(
                {"detail": "Очередь распознавания занята. Повторите загрузку позже."},
                429, headers={"Retry-After": str(RETRY_AFTER_SECONDS)},
            )(scope, receive, send)
            return

        # No await between checking and claiming the slot on this event loop.
        self.active_batches += 1
        received_bytes = 0

        async def limited_receive():
            nonlocal received_bytes
            message = await receive()
            if message["type"] == "http.request":
                received_bytes += len(message.get("body", b""))
                if received_bytes > MAX_BATCH_BYTES:
                    raise HTTPException(413, "Пакет превышает лимит размера")
            return message

        try:
            await self.app(scope, limited_receive, send)
        finally:
            self.active_batches -= 1
