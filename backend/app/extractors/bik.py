from .base import AccountFieldExtractor


class BikExtractor(AccountFieldExtractor):
    key = 'bik'
    label = 'БИК'
    pattern = r"\bБИК\s*[:№]?\s*(\d{9})\b"
