from ..fssp_context import proceeding
from .base import DocumentFieldExtractor


class ProceedingNumberExtractor(DocumentFieldExtractor):
    key = 'proceeding_number'
    label = 'Исполнительное производство'

    def extract(self, context):
        match = proceeding(context.text)
        if not match:
            return self.field(context)
        number = "".join(match[1].split())
        return self.field(context, number, match.span(1))
