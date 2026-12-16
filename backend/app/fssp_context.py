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


# OCR can separate the date into several tokens. Keep offsets in the original text.
BIRTH_DATE = r"\d{2}\s*[./-]\s*\d{2}\s*[./-]\s*\d{4}"
BIRTH_LABEL = r"(?:дат[аы]\s+рождения(?:\s+должника)?|д\.?\s*р\.?|год\s+рождения)"
BIRTH_SUFFIX = r"(?:г(?:ода)?\.?\s*р(?:ождения)?\.?|рождения)"
BIRTH_VALUE = rf"({BIRTH_DATE}|(?:19|20)\d{{2}})\b"
BIRTH_PREFIX = rf"\b{BIRTH_LABEL}\s*[:–—-]?\s*"
NAME_AFTER_DATE = r"[,;)\s]*(?:Ф\.?\s*И\.?\s*О\.?\s*:?\s*)?"


def birth_match(text):
    """Prefer explicit birth details within the debtor block, then adjacent dates."""
    section = introduction(text)
    marker = debtor_marker(section)
    if not marker:
        return None, 0
    block, offset = _party_details(section, marker)
    candidates = [
        (block, offset, BIRTH_PREFIX + BIRTH_VALUE),
        (block, offset, rf"\b{BIRTH_VALUE}\s*{BIRTH_SUFFIX}(?!\w)"),
        (block, offset, rf"^{DEBTOR_PERSON}(?:\s*[,;(]\s*|\s+)({BIRTH_DATE})\b(?!\s*(?:г\.?)?\s*{SIGN})"),
        (block, offset, rf"^({BIRTH_DATE})\b{NAME_AFTER_DATE}(?={DEBTOR_PERSON})"),
    ]
    # A preceding date must have a birth label and directly adjoin this debtor.
    if re.match(DEBTOR_PERSON, block, re.I):
        start = max(0, marker.start() - 150)
        before = section[start:marker.start()]
        if not re.search(r"\b(?:получатель|взыскател\w*|пристав\w*)\b", before, re.I):
            end = r"[\s,;.)]*$"
            candidates.extend([
                (before, start, BIRTH_PREFIX + BIRTH_VALUE + end),
                (before, start, rf"\b{BIRTH_VALUE}\s*{BIRTH_SUFFIX}" + end),
            ])
    for source, origin, pattern in candidates:
        match = re.search(pattern, source, re.I)
        if not match:
            continue
        parts = [int(n) for n in re.findall(r"\d+", match[1])]
        year = parts[-1]
        if not 1900 <= year <= date.today().year:
            continue
        if len(parts) == 3:
            try:
                if date(year, parts[1], parts[0]) > date.today():
                    continue
            except ValueError:
                return None, origin
        return match, origin
    return None, offset


def debtor_marker(section):
    return re.search(
        r"\b(?:в\s+отношении\s+должник(?:а|ов)|должник(?:и|а)?(?=\s*[:(–—-]|\s+(?-i:[А-ЯЁ][а-яёА-ЯЁ-]+\s+[А-ЯЁ]))|"
        r"(?:сведения|данные)\s+о\s+должнике)\s*[:–—-]?\s*"
        r"(?:\([^)]{1,120}\)\s*[:–—-]?\s*)?"
        r"(?:(?:Ф\.?\s*И\.?\s*О\.?|(?:физическое|юридическое)\s+лицо|наименование|гражданин|гражданка)\s*[:,–—-]?\s*)?",
        section, re.I,
    )


def debtor_block(text):
    """Return just one party's details, never the addressee in the header."""
    section = introduction(text)
    marker = debtor_marker(section)
    if not marker:
        return "", 0
    return _party_details(section, marker)


def _party_details(section, marker):
    start = marker.end()
    block = re.split(
        r"\b(?:в\s+пользу|взыскател\w*|получатель|реквизиты\s+для|(?<!рождения )должник[аи]?\s*[:(])",
        section[start:start + 850], 1, flags=re.I,
    )[0]
    return block, start
