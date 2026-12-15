import re

from ..fssp_context import introduction
from ..osp_header import department_header
from .base import DocumentFieldExtractor


class OspNameExtractor(DocumentFieldExtractor):
    key = "osp_name"
    label = "Наименование ОСП"

    def extract(self, context):
        spans, _ = department_header(context)
        if spans:
            value = " ".join(context.text[start:end].strip() for start, end in spans)
            field = self.field(context, value)
            for start, end in spans:
                field["regions"].extend(context.document.regions(start, end))
            return field

        header = introduction(context.text)[:2600]
        match = re.search(
            r"пристав[- ]исполнитель\s+((?:[\w.-]+\s+){0,5}(?:[А-ЯЁ]*ОСП|отдел\w*\s+судебных\s+приставов)"
            r"(?:\s+[^,;(]{1,100}?)?)\s*(?=\(|,|;)", header, re.I,
        )
        if not match:
            match = re.search(r"\b((?-i:[А-ЯЁ][а-яё-]+(?:ский|ское|ный|ная))\s+(?:РОСП|ОСП|МОСП))\b", header, re.I)
        return self.result(context, match)
