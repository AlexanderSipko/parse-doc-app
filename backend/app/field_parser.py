"""Run the registered extractors and group fields by document and account."""

import re
from typing import Any

from .extractors.account_amount import AccountAmountExtractor
from .extractors.account_number import AccountNumberExtractor, ACCOUNT_NUMBER, PAYMENT, in_payment_section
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
from .extractors.osp_address import OspAddressExtractor
from .extractors.osp_name import OspNameExtractor
from .extractors.enforcement_subject import EnforcementSubjectExtractor
from .extractors.resolution_title import ResolutionTitleExtractor
from .parse_context import AccountContext, DocumentContext, ExtractionContext

ACCOUNT_SECTION_END = re.compile(
    r"\b(?:ПОСТАНОВИЛ[АИ]?|На основании|УСТАНОВИЛ[АИ]?)\b", re.I,
)
ACCOUNT_CONTEXT_LENGTH = 220


class DocumentParser:
    document_extractors = (
        ResolutionNumberExtractor(), ProceedingNumberExtractor(), ResolutionDateExtractor(),
        DebtorExtractor(), RecipientExtractor(), EnforcementAmountExtractor(),
        BirthDateExtractor(),
        BirthYearExtractor(),
        ClientInnExtractor(),
        ProceedingDateExtractor(),
        OspNameExtractor(), OspAddressExtractor(),
        EnforcementSubjectExtractor(),
        ResolutionTitleExtractor(),
    )
    account_number = AccountNumberExtractor()
    account_extractors = (
        account_number, BankExtractor(), AccountAmountExtractor(), BikExtractor(), CurrencyExtractor(),
    )

    def parse(self, document: DocumentContext) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        text = document.text
        context = ExtractionContext(document, text)
        fields = [extractor.extract(context) for extractor in self.document_extractors]
        accounts = []
        for index, account in enumerate(self._account_contexts(document)):
            account_context = ExtractionContext(document, text, account)
            accounts.append({
                "index": index,
                "fields": [extractor.extract(account_context) for extractor in self.account_extractors],
            })
        return fields, accounts

    def _account_contexts(self, document: DocumentContext):
        seen = set()
        payment_section = False
        for page_text, page_offset in document.page_texts():
            candidates = self.account_number.find_candidates(page_text, payment_section=payment_section)
            payment_section = in_payment_section(page_text, payment_section)
            for index, match in enumerate(candidates):
                number = "".join(match[1].split())
                if number in seen:
                    continue
                seen.add(number)

                # Do not read an amount or BIK from the next account.
                next_index = index + 1
                end = candidates[next_index].start() if next_index < len(candidates) else len(page_text)
                tail = page_text[match.end():min(end, match.end() + ACCOUNT_CONTEXT_LENGTH)]
                tail = ACCOUNT_SECTION_END.split(tail, maxsplit=1)[0]
                # Even a rejected payee account must terminate the current row.
                for boundary in (PAYMENT, ACCOUNT_NUMBER):
                    stop = boundary.search(tail)
                    if stop:
                        tail = tail[:stop.start()]
                yield AccountContext(match, page_text, page_offset, tail, len(candidates) == 1)
