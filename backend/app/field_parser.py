"""Run the registered extractors and group fields by document and account."""

import re
from typing import Any

from .extractors.account_number import AccountNumberExtractor, ACCOUNT_NUMBER, PAYMENT
from .extractors.bank import BankExtractor
from .extractors.bik import BikExtractor
from .extractors.currency import CurrencyExtractor
from .extractors.date import ResolutionDateExtractor
from .extractors.debtor import DebtorExtractor
from .extractors.document_number import ResolutionNumberExtractor
from .extractors.enforcement_amount import EnforcementAmountExtractor
from .extractors.proceeding_number import ProceedingNumberExtractor
from .extractors.recipient import RecipientExtractor
from .extractors.birth_date import BirthDateExtractor
from .extractors.birth_year import BirthYearExtractor
from .extractors.client_inn import ClientInnExtractor
from .extractors.proceeding_date import ProceedingDateExtractor
from .extractors.osp_code import OspCodeExtractor
from .extractors.osp_address import OspAddressExtractor
from .extractors.osp_name import OspNameExtractor
from .extractors.enforcement_subject import EnforcementSubjectExtractor
from .extractors.resolution_title import ResolutionTitleExtractor
from .parse_context import AccountContext, DocumentContext, ExtractionContext

PROPERTY = re.compile(r"\bимуществ[оа]\s+должника\b", re.I)
ORDER = re.compile(r"\bПОСТАНОВИЛ[АИ]?\b\s*:?", re.I)


class DocumentParser:
    document_extractors = (
        ResolutionNumberExtractor(), ProceedingNumberExtractor(), ResolutionDateExtractor(),
        DebtorExtractor(), RecipientExtractor(), EnforcementAmountExtractor(),
        BirthDateExtractor(),
        BirthYearExtractor(),
        ClientInnExtractor(),
        ProceedingDateExtractor(),
        OspCodeExtractor(), OspNameExtractor(), OspAddressExtractor(),
        EnforcementSubjectExtractor(),
        ResolutionTitleExtractor(),
    )
    account_number = AccountNumberExtractor()
    account_extractors = (
        account_number, BankExtractor(), BikExtractor(), CurrencyExtractor(),
    )

    def parse(self, document: DocumentContext) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        text = document.text
        rows = tuple(self._account_contexts(text))
        context = ExtractionContext(document, text, account_rows=rows)
        fields = [extractor.extract(context) for extractor in self.document_extractors]
        accounts = []
        seen = set()
        for account in rows:
            number = "".join(account.number_match[1].split())
            if number in seen:
                continue
            seen.add(number)
            account_context = ExtractionContext(document, text, account)
            accounts.append({
                "index": len(accounts),
                "fields": [extractor.extract(account_context) for extractor in self.account_extractors],
            })
        return fields, accounts

    def _account_contexts(self, text):
        # Slice the complete corpus once. A row can continue on the next page.
        start = PROPERTY.search(text)
        end = ORDER.search(text)
        if not start or not end or start.end() >= end.start():
            return
        block = text[start.end():end.start()]
        candidates = self.account_number.find_candidates(block)
        for index, match in enumerate(candidates):
            stop = candidates[index + 1].start() if index + 1 < len(candidates) else len(block)
            # Even a rejected payee account terminates the current debtor row.
            for pattern in (PAYMENT, ACCOUNT_NUMBER):
                boundary = pattern.search(block, match.end(), stop)
                if boundary:
                    stop = boundary.start()
            tail = block[match.end():stop]
            yield AccountContext(match, block, start.end(), tail, len(candidates) == 1)
