import re

from ..fssp_context import BIRTH_DATE, BIRTH_PREFIX, BIRTH_SUFFIX, NAME_AFTER_DATE, debtor_block
from ..parsing_rules import COMPANY, DEBTOR_PERSON
from .base import DocumentFieldExtractor


class DebtorExtractor(DocumentFieldExtractor):
    key = 'debtor'
    label = 'Должник'

    def extract(self, context):
        block, offset = debtor_block(context.text)
        # The name must start at the party marker. Never search for any person on the page.
        match = re.match(rf"({COMPANY}|{DEBTOR_PERSON})", block, re.I)
        if not match:
            match = re.match(
                rf"^(?:{BIRTH_PREFIX})?{BIRTH_DATE}\s*(?:{BIRTH_SUFFIX})?{NAME_AFTER_DATE}({DEBTOR_PERSON})",
                block, re.I,
            )
        return self.result(context, match, offset)
