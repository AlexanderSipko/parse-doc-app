from .base import AccountFieldExtractor


class CurrencyExtractor(AccountFieldExtractor):
    key = 'currency'
    label = 'Код валюты'
    pattern = r"валют\w*\s+(?:по\s+)?ОКВ\s*:?\s*(\d{3})\b"
