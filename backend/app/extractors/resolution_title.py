import re

from ..fssp_context import DATE, introduction
from .base import DocumentFieldExtractor


class ResolutionTitleExtractor(DocumentFieldExtractor):
    key = "resolution_title"
    label = "Заголовок постановления"

    def extract(self, context):
        match = re.search(
            rf"\b(постановление\s+об?\s+.{{3,350}}?)(?=\s+(?:{DATE}|судебный\s+пристав|№)|$)",
            introduction(context.text)[:2400], re.I | re.S,
        )
        return self.result(context, match)
