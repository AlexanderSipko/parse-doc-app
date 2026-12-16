"""Text and offsets shared by document and account extractors."""

from dataclasses import dataclass
from typing import Any
import re


@dataclass
class DocumentContext:
    pages: list[dict[str, Any]]

    def page_texts(self):
        offset = 0
        for page in self.pages:
            text = " ".join(word["text"] for word in page["words"])
            yield text, offset
            offset += len(text) + 1

    @property
    def text(self) -> str:
        return "\n".join(text for text, _ in self.page_texts())

    def regions(self, start: int, end: int) -> list[dict[str, Any]]:
        return self.evidence(start, end)[0]

    def evidence(self, start: int, end: int) -> tuple[list[dict[str, Any]], float | None]:
        """Collect highlighting and word-level OCR scores from the same source span."""
        scores = []
        # Advance in the same token order used to assemble the searchable text.
        regions = []
        cursor = 0
        for page in self.pages:
            boxes = []
            conflicts = []
            for word in page["words"]:
                word_end = cursor + len(word["text"])
                if cursor < end and word_end > start:
                    boxes.append(word["bbox"])
                    scores.append(word.get("confidence"))
                    conflict = word.get("digit_conflict")
                    if conflict and any(start <= cursor + i < end for i in conflict["positions"]):
                        conflicts.append(conflict)
                cursor = word_end + 1
            if not page["words"]:
                cursor += 1
            if boxes:
                x = min(box["x"] for box in boxes)
                y = min(box["y"] for box in boxes)
                right = max(box["x"] + box["width"] for box in boxes)
                bottom = max(box["y"] + box["height"] for box in boxes)
                regions.append({"page": page["page"], "bbox": {
                    "x": x, "y": y, "width": right - x, "height": bottom - y,
                }})
                if conflicts:
                    regions[-1]["digit_conflicts"] = conflicts
            if cursor >= end:
                break
        # A text layer has no Tesseract score. Zero is a valid measured score.
        if not scores or any(score is None for score in scores):
            return regions, None
        return regions, round(sum(scores) / len(scores), 4)


@dataclass(frozen=True)
class AccountContext:
    number_match: re.Match[str]
    page_text: str
    page_offset: int
    tail: str
    only_account_on_page: bool

    @property
    def tail_offset(self) -> int:
        return self.page_offset + self.number_match.end()


@dataclass(frozen=True)
class ExtractionContext:
    """Recognized corpus and the optional scope of a single account."""

    document: DocumentContext
    document_text: str
    account: AccountContext | None = None
    account_rows: tuple[AccountContext, ...] = ()

    @property
    def text(self) -> str:
        return self.account.tail if self.account else self.document_text

    @property
    def offset(self) -> int:
        return self.account.tail_offset if self.account else 0
