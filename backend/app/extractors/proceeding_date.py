from ..fssp_context import proceeding
from .base import DocumentFieldExtractor


class ProceedingDateExtractor(DocumentFieldExtractor):
    key = "proceeding_date"
    label = "Дата ИП / СД"

    def extract(self, context):
        match = proceeding(context.text)
        if match and match["date"]:
            return self.field(context, match["date"], match.span("date"))
        return self.field(context)
