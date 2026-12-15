import re

from ..fssp_context import HEADER, NUMBER, PROCEEDING_SUFFIX, SIGN, letterhead
from .base import DocumentFieldExtractor


class ResolutionNumberExtractor(DocumentFieldExtractor):
    key = 'document_number'
    label = 'Номер постановления'

    def extract(self, context):
        header = letterhead(context.text)
        match = HEADER.search(header)
        if match:
            return self.field(context, "".join(match[2].split()), match.span(2))
        pattern = rf"постановление\s*{SIGN}\s*({NUMBER}|\d{{8,}})(?![\d/]|{PROCEEDING_SUFFIX})"
        return self.result(context, re.search(pattern, header, re.I))
