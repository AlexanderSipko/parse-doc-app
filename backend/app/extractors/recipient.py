import re

from ..fssp_context import introduction
from ..parsing_rules import PARTY
from .base import DocumentFieldExtractor


class RecipientExtractor(DocumentFieldExtractor):
    key = 'recipient'
    label = 'Взыскатель'

    def extract(self, context):
        # The header's "Получатель" may be a different participant.
        marker = r"\b(?:в\s+пользу\s+взыскателя|взыскатель(?=\s*[:(]))\s*(?:\([^)]{1,100}\))?\s*:?\s*"
        return self.result(context, re.search(marker + PARTY, introduction(context.text), re.I))
