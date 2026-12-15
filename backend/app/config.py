"""Upload limits and CPU extraction settings."""

import os
from pathlib import Path

MAX_FILE_BYTES = int(os.getenv("MAX_FILE_BYTES", str(30 * 1024 * 1024)))
MAX_PAGES = int(os.getenv("MAX_PAGES", "30"))
CPU_WORKERS = max(1, int(os.getenv("CPU_WORKERS", str(max(1, (os.cpu_count() or 2) - 1)))))
ALLOWED_EXTENSIONS = frozenset({".pdf", ".png", ".jpg", ".jpeg", ".tif", ".tiff", ".webp"})

TESSERACT_LANG = os.getenv("TESSERACT_LANG", "rus")
TESSERACT_PSM = int(os.getenv("TESSERACT_PSM", "3"))
OCR_ENLARGE_BELOW = 1200
OCR_TARGET_SIZE = (1600, 2400)
OCR_MAX_PIXELS = 10_000_000  # Limit the working copy per CPU worker.
OCR_PDF_SCALE = 2
PREVIEW_PDF_SCALE = 1.5
PREVIEW_SIZE = (1400, 1800)
PREVIEW_JPEG_QUALITY = 78

# Per API process: cap admitted requests before reading their multipart bodies.
MAX_ACTIVE_BATCHES = max(1, int(os.getenv("MAX_ACTIVE_BATCHES", "2")))
# A request can schedule at most this many independent document jobs.
MAX_BATCH_FILES = max(1, int(os.getenv("MAX_BATCH_FILES", "6")))
# Includes multipart framing. This caps transfer size separately from MAX_FILE_BYTES.
MAX_BATCH_BYTES = max(1, int(os.getenv("MAX_BATCH_BYTES", str(64 * 1024 * 1024))))
RETRY_AFTER_SECONDS = max(1, int(os.getenv("RETRY_AFTER_SECONDS", "15")))
# One Tesseract process per OCR page, with its own timeout and thread budget.
OCR_PAGE_TIMEOUT = max(1, int(os.getenv("OCR_PAGE_TIMEOUT", "60")))

# Compose places this file on a named volume. Local runs use backend/data.

REGISTRY_DB = Path(os.getenv(
    "REGISTRY_DB", str(Path(__file__).resolve().parents[1] / "data" / "registry.sqlite3")
))

# Bootstrap credentials are set once when the admin account is first created.
ADMIN_LOGIN = os.getenv("ADMIN_LOGIN", "admin")
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "admin")
SESSION_SECONDS = 12 * 60 * 60
SESSION_COOKIE_SECURE = os.getenv("SESSION_COOKIE_SECURE", "0") == "1"


# Recent activity in a visible browser tab counts as online.
PRESENCE_WINDOW_SECONDS = 60
