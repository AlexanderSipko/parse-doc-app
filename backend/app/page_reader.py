"""Read text layers or run CPU OCR, returning words and page previews."""

import base64
import io
from typing import Any

from PIL import Image, ImageOps

from . import config


def _normal_box(x0, y0, x1, y1, width, height):
    return {
        "x": round(x0 / width, 6),
        "y": round(y0 / height, 6),
        "width": round((x1 - x0) / width, 6),
        "height": round((y1 - y0) / height, 6),
    }


def _preview_data(image):
    preview = image.copy()
    preview.thumbnail(config.PREVIEW_SIZE)
    out = io.BytesIO()
    preview.save(out, format="JPEG", quality=config.PREVIEW_JPEG_QUALITY, optimize=True)
    return "data:image/jpeg;base64," + base64.b64encode(out.getvalue()).decode("ascii")


def _ocr_image(image, page_number, ocr):
    from .scan_ocr import recognize

    original = image.convert("RGB")
    words, metrics = recognize(original, ocr)
    return {
        "page": page_number, "width": original.width, "height": original.height,
        "source": "tesseract_cpu", "preview_data": _preview_data(original),
        "words": words, "ocr": metrics,
    }


def _scan_sheet(image, sheet, layout, pages, max_pages, ocr):
    image = ImageOps.exif_transpose(image)
    angle = layout.get("rotation", 0)
    if angle:
        image = image.rotate(-angle, expand=True)
    w, h = image.size
    mode = layout.get("split", "none")
    boxes = {
        "none": [(0, 0, w, h)],
        "vertical": [(0, 0, w // 2, h), (w // 2, 0, w, h)],
        "horizontal": [(0, 0, w, h // 2), (0, h // 2, w, h)],
    }[mode]
    if len(pages) + len(boxes) > max_pages:
        raise ValueError("Превышен лимит страниц после разделения")
    for part, box in enumerate(boxes, 1):
        page = _ocr_image(image.crop(box), len(pages) + 1, ocr)
        pages.append(dict(page, sheet=sheet, part=part))


def _read_pdf(payload, max_pages, layouts, ocr):
    import pymupdf
    pages = []
    with pymupdf.open(stream=payload, filetype="pdf") as document:
        if len(document) > max_pages:
            raise ValueError(f"PDF page limit exceeded ({max_pages})")

        for number, page in enumerate(document, start=1):
            layout = layouts.get(number, {})
            words = [] if layout else page.get_text("words")
            scale = config.PREVIEW_PDF_SCALE if words else config.OCR_PDF_SCALE
            if layout.get("split", "none") != "none":
                scale = min(4, 4800 / max(page.rect.width, page.rect.height))
            pixmap = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False)
            with Image.open(io.BytesIO(pixmap.tobytes("png"))) as image:
                if not words:
                    _scan_sheet(image, number, layout, pages, max_pages, ocr)
                    continue

                if len(pages) >= max_pages:
                    raise ValueError("Превышен лимит страниц после разделения")
                rect = page.rect
                pages.append({
                    "page": len(pages) + 1, "sheet": number, "part": 1, "width": rect.width, "height": rect.height,
                    "source": "pdf_text", "preview_data": _preview_data(image),
                    "words": [
                        {"text": word[4], "bbox": _normal_box(*(pymupdf.Rect(word[:4]) * page.rotation_matrix), rect.width, rect.height)}
                        for word in words
                    ],
                })
    return pages


def read_pages(extension: str, payload: bytes, max_pages: int, layouts=None, ocr=None) -> list[dict[str, Any]]:
    if extension == ".pdf":
        return _read_pdf(payload, max_pages, layouts or {}, ocr)
    with Image.open(io.BytesIO(payload)) as image:
        if getattr(image, "n_frames", 1) > max_pages:
            raise ValueError(f"Image page limit exceeded ({max_pages})")
        pages = []
        for index in range(getattr(image, "n_frames", 1)):
            image.seek(index)
            _scan_sheet(image, index + 1, (layouts or {}).get(index + 1, {}), pages, max_pages, ocr)
        return pages
