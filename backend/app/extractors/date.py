from ..fssp_context import HEADER, letterhead
from .base import DocumentFieldExtractor


class ResolutionDateExtractor(DocumentFieldExtractor):
    key = 'date'
    label = 'Дата'

    def extract(self, context):
        header = letterhead(context.text)
        match = HEADER.search(header)
        return self.result(context, match)
