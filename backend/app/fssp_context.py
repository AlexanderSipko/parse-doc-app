"""Shared FSSP text boundaries. Keep original offsets for highlighting."""
import re
from datetime import date

from .parsing_rules import DEBTOR_PERSON

DATE = r"\d{2}[./-]\d{2}[./-]\d{4}"
NUMBER = r"\d{1,10}\s*/\s*\d{2,4}\s*/\s*\d{1,12}"
PROCEEDING_SUFFIX = r"\s*[-–—‑]\s*(?:И\s*П|С\s*Д)\b"
IP = rf"{NUMBER}{PROCEEDING_SUFFIX}"
FROM = r"(?:от|or|oт|оt|ot)"
SIGN = r"(?:№|N[oо]?\.?)"
# OCR may join the preposition to the date. Keep the date and number spans separate.
HEADER = re.compile(
    rf"\b(?:{FROM}\s*)?({DATE})\s*[,;]?\s*{SIGN}\s*({NUMBER}|\d{{8,}})(?![\d/]|{PROCEEDING_SUFFIX})", re.I
)


def introduction(text):
    return re.split(r"\b(?:УСТАНОВИЛ[АИ]?|ПОСТАНОВИЛ[АИ]?)\b", text[:12000], 1, flags=re.I)[0]


def letterhead(text):
    return re.split(
        r"судебный\s+пристав\b|пристав[- ]исполнитель|производств\w*\s*№|исполнительного\s+производства|\bдолжник\w*\b|\bв\s+отношении\b",
        introduction(text)[:1800], 1, flags=re.I,
    )[0]


def proceeding(text):
    section = introduction(text)
    # Match the two fields together, so dates after the number cannot be borrowed.
    pair = rf"(?:(?:{FROM}\s*)?(?P<date>{DATE})\s*(?:г\.?)?\s*[,;]?\s*)?{SIGN}?\s*(?P<number>{IP})"
    for prefix in (r"\bпроизводств\w*\s*[:№]?\s*", r"\b"):
        match = re.search(prefix + pair, section, re.I)
        if match:
            return match


def birth_match(text):
    """Recognize a date immediately after the full name or labelled birth data."""
    block, offset = debtor_block(text)
    birth = r"(?:дата\s+рождения|д\.?\s*р\.?|год\s+рождения)"
    suffix = r"(?:г(?:ода)?\.?\s*р(?:ождения)?\.?|рождения)"
    value = rf"({DATE}|(?:19|20)\d{{2}})\b"
    for pattern in (
        rf"\b{birth}\s*[:–-]?\s*{value}",
        rf"\b{value}\s*{suffix}(?!\w)",
        rf"^{DEBTOR_PERSON}\s*[,;(]\s*({DATE})\b",
    ):
        match = re.search(pattern, block, re.I)
        if match:
            parts = list(map(int, re.split(r"\D", match[1])))
            year = parts[-1]
            if not 1900 <= year <= date.today().year:
                continue
            if len(parts) == 3:
                try:
                    if date(year, parts[1], parts[0]) > date.today():
                        continue
                except ValueError:
                    return None, offset
            return match, offset
    return None, offset


def debtor_block(text):
    """Return just one party's details, never the addressee in the header."""
    section = introduction(text)
    marker = re.search(
        r"\b(?:в\s+отношении\s+должник(?:а|ов)|должник(?:и|а)?(?=\s*[:(–—-]|\s+(?-i:[А-ЯЁ][а-яёА-ЯЁ-]+\s+[А-ЯЁ]))|"
        r"(?:сведения|данные)\s+о\s+должнике)\s*[:–—-]?\s*"
        r"(?:\([^)]{1,120}\)\s*[:–—-]?\s*)?"
        r"(?:(?:Ф\.?\s*И\.?\s*О\.?|(?:физическое|юридическое)\s+лицо|наименование|гражданин|гражданка)\s*[:,–—-]?\s*)?",
        section, re.I,
    )
    if not marker:
        return "", 0
    start = marker.end()
    block = re.split(
        r"\b(?:в\s+пользу|взыскател\w*|получатель|реквизиты\s+для|должник[аи]?\s*[:(])",
        section[start:start + 850], 1, flags=re.I,
    )[0]
    return block, start
