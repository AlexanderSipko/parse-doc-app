"""Prefer an explicitly labelled department address over the debtor's address."""
import re

from ..fssp_context import introduction
from .base import DocumentFieldExtractor


class OspAddressExtractor(DocumentFieldExtractor):
    key = "osp_address"
    label = "Адрес ОСП"

    def extract(self, context):
        header = introduction(context.text)
        officer = re.search(r"\bсудебный\s+пристав\b", header, re.I)
        if not officer:
            return self.field(context)
        match = re.search(
            r"\bадрес(?:\s+(?:подразделения|[А-ЯЁ]*ОСП|отдела судебных приставов)|(?=\s*:))\s*[:–—-]?\s*"
            r"(.{5,220}?)(?=\s*(?:;|$|,?\s*(?:тел\b|факс\b|судебный пристав|"
            r"от\s+\d{2}[./-]|рассмотрев|в отношении должника)|"
            r",\s*(?-i:[А-ЯЁ][а-яё-]+\s+[А-ЯЁ][а-яё-]+\s+[А-ЯЁ][а-яё-]+),\s*рассмотрев))",
            header[officer.end():], re.I,
        )
        return self.result(context, match, officer.end())
