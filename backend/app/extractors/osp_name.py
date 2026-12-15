import re

from ..fssp_context import introduction
from .base import DocumentFieldExtractor


class OspNameExtractor(DocumentFieldExtractor):
    key = "osp_name"
    label = "Наименование ОСП"
    # Stop before the subdivision code, address or bailiff's name.
    pattern = (
        r"\bсудебный\s+пристав(?:\s*[-–—‑]?\s*исполнитель)?\s*[:–—]?\s+"
        r"((?:[\w.-]+\s+){0,7}(?:[А-ЯЁ]*[ОO0][СC]П|отдел(?:ение)?\s+судебных\s+приставов)\b"
        r"(?:\s+[^,;(]{1,125}?)?)\s*(?=\(|,|;|адрес\b|$)"
    )

    def extract(self, context):
        return self.result(context, re.search(self.pattern, introduction(context.text), re.I))
