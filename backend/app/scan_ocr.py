"""CPU-only scan enhancement. All coordinates returned to the UI refer to the original."""
import subprocess
import time
import math

import cv2
import numpy as np

from . import config
from .digit_review import flag_conflicts, needs_digit_review
from .ocr_settings import OcrSettings

cv2.setNumThreads(1)
cv2.ocl.setUseOpenCL(False)


def skew_angle(gray):
    """Estimate small skew from long, nearly horizontal text lines."""
    h, w = gray.shape
    scale = min(1, 1200 / max(h, w))
    small = cv2.resize(gray, (max(1, round(w*scale)), max(1, round(h*scale))))
    edges = cv2.Canny(small, 50, 150)
    lines = cv2.HoughLinesP(edges, 1, np.pi / 720, 40,
                             minLineLength=max(40, small.shape[1] // 8), maxLineGap=12)
    if lines is None:
        return 0.0
    angles = [math.degrees(math.atan2(y2-y1, x2-x1)) for x1, y1, x2, y2 in lines[:, 0]
              if x2 > x1 and abs(y2-y1) < .14 * (x2-x1)]
    if len(angles) < 3:
        return 0.0
    angle = float(np.median(angles))
    return angle if abs(angle) >= .4 else 0.0


def prepare(gray, settings, profile):
    h, w = gray.shape
    enhanced = profile != "standard"
    limit = math.sqrt(config.OCR_MAX_PIXELS / (w*h))
    target = 2400 if enhanced else config.OCR_TARGET_SIZE[0]
    scale = min(settings.enlargement, max(1, target / min(w, h)), limit)
    if scale != 1:
        gray = cv2.resize(gray, (max(1, round(w*scale)), max(1, round(h*scale))),
                          interpolation=cv2.INTER_CUBIC if scale > 1 else cv2.INTER_AREA)
    h, w = gray.shape
    angle = skew_angle(gray) if enhanced and settings.deskew else 0
    transform = cv2.getRotationMatrix2D((w/2, h/2), angle, 1)
    if angle:
        # Expand the canvas instead of clipping marginal notes and page corners.
        c, s = abs(transform[0, 0]), abs(transform[0, 1])
        width, height = math.ceil(c*w+s*h), math.ceil(s*w+c*h)
        transform[:, 2] += [(width-w)/2, (height-h)/2]
        gray = cv2.warpAffine(gray, transform, (width, height), borderValue=255)
    if enhanced:
        if settings.contrast:
            gray = cv2.createCLAHE(clipLimit=2, tileGridSize=(8, 8)).apply(gray)
        if settings.denoise:
            gray = cv2.bilateralFilter(gray, 5, 24, 3)
        if settings.sharpen:
            gray = cv2.addWeighted(gray, 1.5, cv2.GaussianBlur(gray, (0, 0), 1), -.5, 0)
    # Convert back to normalized coordinates on the unrotated, unfiltered preview.
    inverse = cv2.invertAffineTransform(transform)
    inverse[0] /= w
    inverse[1] /= h
    return gray, inverse, {"angle": round(angle, 2), "scale": round(scale, 3)}


def word_box(inverse, x, y, w, h):
    corners = np.array([[x, y], [x+w, y], [x, y+h], [x+w, y+h]], dtype=float)
    points = np.clip(corners @ inverse[:, :2].T + inverse[:, 2], 0, 1)
    left, top = points.min(axis=0)
    right, bottom = points.max(axis=0)
    return {k: round(float(v), 6) for k, v in zip(
        ("x", "y", "width", "height"), (left, top, right-left, bottom-top))}


def run_tesseract(image, inverse, deadline):
    data = cv2.imencode(".png", image, [cv2.IMWRITE_PNG_COMPRESSION, 1])[1].tobytes()
    command = ["tesseract", "stdin", "stdout", "-l", config.TESSERACT_LANG,
               "--psm", str(config.TESSERACT_PSM), "tsv"]
    try:
        result = subprocess.run(command, input=data, capture_output=True,
                                timeout=max(.01, deadline-time.monotonic()))
    except subprocess.TimeoutExpired as exc:
        raise TimeoutError("Превышено время распознавания страницы") from exc
    if result.returncode:
        raise RuntimeError("Ошибка Tesseract: " + result.stderr.decode(errors="replace")[:300])
    words = []
    for line in result.stdout.decode().splitlines()[1:]:
        parts = line.split("\t", 11)
        if len(parts) != 12 or parts[0] != "5" or not parts[11].strip():
            continue
        words.append({"text": parts[11].strip(), "line": ".".join(parts[2:5]), "confidence": round(max(0, float(parts[10]))/100, 3),
                      "bbox": word_box(inverse, *map(int, parts[6:10]))})
    return words


def recognize(original, settings=None):
    settings = settings or OcrSettings()
    deadline = time.monotonic() + config.OCR_PAGE_TIMEOUT
    gray = np.asarray(original.convert("L"))
    profile = settings.profile
    if profile == "auto":
        sample = gray[::max(1, gray.shape[0]//500), ::max(1, gray.shape[1]//500)]
        faint = np.ptp(np.percentile(sample, [1, 99])) < 110
        profile = "enhanced" if faint or min(gray.shape) < config.OCR_ENLARGE_BELOW else "standard"
    attempts = []
    readings = []
    digits_only = False
    best, score, selected = [], -1, 0
    for index in range(2):
        if index:
            # A local discrepancy should not replace a high-confidence page.
            digits_only = profile != "maximum" and attempts[0]["confidence"] >= settings.threshold
            if not settings.retry or (digits_only and not needs_digit_review(best, settings.threshold)):
                break
            if time.monotonic() >= deadline:
                break
        applied = "enhanced" if index else profile
        image, inverse, info = prepare(gray, settings, applied)
        binary = bool(index and profile != "standard")
        if binary:
            image = cv2.adaptiveThreshold(image, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
                                          cv2.THRESH_BINARY, 41, 11)
        info.update(profile=applied, binary=binary)
        try:
            words = run_tesseract(image, inverse, deadline)
        except (TimeoutError, RuntimeError) as exc:
            if not index:
                raise
            attempts.append({**info, "error": str(exc)})
            break
        finally:
            del image
        readings.append(words)
        confidence = 100 * sum(w["confidence"] for w in words) / max(1, len(words))
        attempts.append({**info, "confidence": round(confidence, 2), "words": len(words)})
        # A nearly empty retry must not win just because a few words scored well.
        quality = confidence * math.log1p(len(words))
        if not digits_only and quality > score:
            best, score, selected = words, quality, index
    conflicts = flag_conflicts(best, readings[1 - selected]) if len(readings) == 2 else 0
    return best, {"digit_conflicts": conflicts, "profile": profile, "language": config.TESSERACT_LANG,
                  "attempts": attempts, "selected_attempt": selected + 1}
