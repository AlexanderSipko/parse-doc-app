"""Recognize accounts in a debtor's banking context."""
import re

from .base import AccountFieldExtractor

ACCOUNT_NUMBER = re.compile(r"(?<!\w)(\d(?:\s?\d){19})(?!\w)")
PAYMENT = re.compile(
    r"\b(?:реквизиты\s+(?:для\s+перечисления|получателя)|банк\s+получателя|"
    r"сч[её]т\w*\s+(?:банка|получателя|взыскателя)|"
    r"корреспондентский\s+сч[её]т)\b", re.I,
)
DEBTOR = re.compile(r"\b(?:имущество\s+должника|сч[её]т\w*\s+должника|банковские\s+счета)\b", re.I)


class AccountNumberExtractor(AccountFieldExtractor):
    key = "account_number"
    label = "Номер счёта"

    def find_candidates(self, page_text: str, *, payment_section=False) -> list[re.Match[str]]:
        candidates = []
        cursor = 0
        in_list = False
        for match in ACCOUNT_NUMBER.finditer(page_text):
            before = page_text[cursor:match.start()]
            cursor = match.end()
            payment_section = in_payment_section(before, payment_section)
            in_list = in_list and bool(re.fullmatch(r"[\s,;№и]+", before, re.I))
            if re.search(r"\b(?:УИН|УИП|КБК|ИНН|ОГРН|корр?\.?\s*сч[её]т|к/с)\s*[:№]?\s*$", before, re.I):
                continue
            if payment_section:
                continue
            after = page_text[match.end():match.end() + 45]
            if (in_list or re.search(r"\bсч[её]т", before[-110:], re.I)
                    or re.match(r"[,; ]*(?:валюта|БИК|сумма)", after, re.I)):
                candidates.append(match)
                in_list = True
        return candidates

    def extract(self, context):
        if not context.account:
            return self.field(context)
        account = context.account
        match = account.number_match
        span = tuple(account.page_offset + pos for pos in match.span(1))
        number = "".join(match[1].split())
        return self.field(context, number, span)


def in_payment_section(text, default=False):
    """Carry the latest explicit section heading across page breaks."""
    markers = [(m.start(), True) for m in PAYMENT.finditer(text)]
    markers.extend((m.start(), False) for m in DEBTOR.finditer(text))
    return max(markers)[1] if markers else default
