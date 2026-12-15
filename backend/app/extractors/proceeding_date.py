from ..fssp_context import proceeding
from .base import DocumentFieldExtractor


class ProceedingDateExtractor(DocumentFieldExtractor):
    key = "proceeding_date"
    label = "Дата ИП"

    def extract(self, context):
        match = proceeding(context.text)
        if match and match[2]:
            return self.field(context, match[2], match.span(2))
        return self.field(context)
