import re

from ..parsing_rules import RUBLES, money_result
from .base import AccountFieldExtractor


class AccountAmountExtractor(AccountFieldExtractor):
    key = 'amount'
    label = 'Сумма на счёте'
    pattern = rf"сумм\w*\s*[:=]?\s*{RUBLES}"

    def extract(self, context):
        return money_result(self, context, re.search(self.pattern, context.text, re.I))
