"""Prefer an explicitly labelled department address over the debtor's address."""
import re

from ..fssp_context import introduction
from ..osp_header import department_header
from .base import DocumentFieldExtractor


class OspAddressExtractor(DocumentFieldExtractor):
    key = "osp_address"
    label = "Адрес ОСП"

    def extract(self, context):
        _, span = department_header(context)
        if span:
            return self.field(context, context.text[slice(*span)].strip(), span)

        header = introduction(context.text)[:3000]
        match = re.search(
            r"\bадрес\s+(?:подразделения|[А-ЯЁ]*ОСП|отдела судебных приставов)\s*[:–—-]?\s*"
            r"(.{5,220}?)(?=\s*(?:;|$|,?\s*(?:тел\b|факс\b|судебный пристав|"
            r"от\s+\d{2}[./-]|рассмотрев|в отношении должника)|"
            r",\s*(?-i:[А-ЯЁ][а-яё-]+\s+[А-ЯЁ][а-яё-]+\s+[А-ЯЁ][а-яё-]+),\s*рассмотрев))",
            header, re.I,
        )
        return self.result(context, match)
