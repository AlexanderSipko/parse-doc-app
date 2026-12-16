"""Common contract for regex, context, and model-based extractors."""

import re
from typing import Any

from ..parse_context import ExtractionContext


class FieldExtractor:
    key: str
    label: str
    pattern: str | None = None

    def extract(self, context: ExtractionContext) -> dict[str, Any]:
        """Search the current scope by default. Override for field-specific logic."""
        match = re.search(self.pattern, context.text, re.I) if self.pattern else None
        return self.result(context, match)

    def result(self, context: ExtractionContext, match=None, offset=None) -> dict[str, Any]:
        if match is None:
            return self.field(context)
        start, end = match.span(1)
        origin = context.offset if offset is None else offset
        return self.field(context, match[1].strip(), (origin + start, origin + end))

    def field(
        self,
        context: ExtractionContext,
        value: str | None = None,
        span: tuple[int, int] | None = None,
    ) -> dict[str, Any]:
        """Build the public result. Span offsets are absolute within document_text."""
        regions, confidence = [], None
        if value is not None and span:
            regions, confidence = context.document.evidence(*span)
        return {
            "key": self.key, "label": self.label, "value": value,
            "confidence": confidence,
            "status": "needs_review" if value is not None else "not_found",
            "regions": regions,
        }


class DocumentFieldExtractor(FieldExtractor):
    """Extractor registered once per document."""


class AccountFieldExtractor(FieldExtractor):
    """Extractor registered once per account."""
