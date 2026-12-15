"""One catalogue for OCR, the operator's menu and the registry."""
from pathlib import Path
import re

SUBJECTS = tuple(line.strip() for line in Path(__file__).with_suffix(".txt").read_text(
    encoding="utf-8").splitlines() if line.strip())


def normalize(text):
    return re.sub(r"\s+([,)])", r"\1", " ".join(text.casefold().split())).rstrip(".,;:")


BY_TEXT = {normalize(item): item for item in SUBJECTS}
