import re

from ..fssp_context import DATE, HEADER, letterhead
from .base import DocumentFieldExtractor


class ResolutionDateExtractor(DocumentFieldExtractor):
    key = 'date'
    label = 'Дата'

    def extract(self, context):
        header = letterhead(context.text)
        match = HEADER.search(header) or re.search(rf"\b({DATE})\b", header)
        return self.result(context, match)
