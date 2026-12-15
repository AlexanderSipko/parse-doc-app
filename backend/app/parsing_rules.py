NAME = r"(?:[А-ЯЁ][а-яё]+|[А-ЯЁ]{2,})(?:-[А-ЯЁ][а-яёА-ЯЁ]+)*"
PERSON = rf"(?-i:{NAME}\s+(?:[А-ЯЁ]\.\s*[А-ЯЁ]\.|{NAME}(?:\s+(?!ИНН\b|СНИЛС\b|КПП\b|ОГРН\b){NAME})?))"

# The debtor block can contain uppercase labels without punctuation after the name.
NEXT_FIELD = (
    r"(?:ИНН|СНИЛС|КПП|ОГРН|ОГРНИП|УИН|УИП|адрес\w*|паспорт\w*|дата|год|место|"
    r"гражданство|пол|серия|номер|телефон|зарегистрирован\w*|проживающ\w*|"
    r"должник\w*|взыскател\w*|сумма|сч[её]т\w*|банк|БИК|РФ|исполнительн\w*)\b"
)
NAME_PART = rf"(?!{NEXT_FIELD})(?-i:{NAME})"
PATRONYMIC_PART = r"(?i:оглы|оглу|угли|улы|уулу|кызы|кизи|заде)"
MORE_NAME = rf"(?:{PATRONYMIC_PART}|{NAME_PART})"
# Keep initials. Reject longer runs instead of silently truncating to six words.
DEBTOR_PERSON = (
    rf"{NAME_PART}\s+(?:(?-i:[А-ЯЁ]\.\s*[А-ЯЁ]\.)|"
    rf"{NAME_PART}(?:\s+{MORE_NAME}){{0,4}}(?![\w-]|\s+{MORE_NAME}))"
)
COMPANY = r'(?:ООО|ПАО|АО|ИП|НКО|ФГУП)\s+(?:[«"][^»"\n]+[»"]|[^,;\n]{2,65}?(?=,|;|$))'
PARTY = rf"({COMPANY}|{PERSON})"
MONEY = r"(?:\d{1,3}(?:[ \u00a0]\d{3})+|\d+)"
RUBLES = rf"({MONEY}(?:[.,]\d{{2}})?\s*(?:руб(?:лей|ля)?\.?|р\.|₽))"


def money_result(extractor, context, match):
    """Retain the original region when kopecks are written separately."""
    import re

    if not match or re.search(r"\d[.,]\d{2}", match[1]):
        return extractor.result(context, match)
    cents = re.match(r"\s*(\d{1,2})\s*(?:коп(?:еек|ейки|ейка)?\.?|к\.)", context.text[match.end(1):], re.I)
    if not cents:
        return extractor.result(context, match)
    whole = re.match(MONEY, match[1])[0]
    span = context.offset + match.start(1), context.offset + match.end(1) + cents.end()
    return extractor.field(context, f"{whole},{cents[1].zfill(2)} руб.", span)
