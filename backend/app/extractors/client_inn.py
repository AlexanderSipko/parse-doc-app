import re

from ..fssp_context import debtor_block
from .base import DocumentFieldExtractor


class ClientInnExtractor(DocumentFieldExtractor):
    key = "client_inn"
    label = "Клиент ИНН"

    def extract(self, context):
        block, start = debtor_block(context.text)
        match = re.search(r"\bИНН(?:\s+должника)?\s*[:№]?\s*(\d(?:\s?\d){9}(?:\s?\d\s?\d)?)\b(?!\s+\d\b)", block, re.I)
        if not match:
            return self.field(context)
        span = start + match.start(1), start + match.end(1)
        return self.field(context, "".join(match[1].split()), span)
