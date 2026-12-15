import re

from ..parsing_rules import RUBLES, money_result
from .base import DocumentFieldExtractor


class EnforcementAmountExtractor(DocumentFieldExtractor):
    key = 'amount'
    label = 'Сумма взыскания'

    def extract(self, context):
        # The initial principal and the final debt including fees can differ.
        for prefix in (
            r"подлежащ\w*\s+взысканию.{0,180}?составляет",
            r"сумма\s+(?:долга|задолженности)|сумма\s+(?:обращения\s+)?взыскания|на\s+общую\s+сумму",
            r"предмет\s+исполнения.{0,350}?в\s+размере",
            r"составляет|в\s+размере",
        ):
            match = re.search(rf"(?:{prefix})\s*[:=]?\s*{RUBLES}", context.text, re.I | re.S)
            if match:
                return money_result(self, context, match)
        return self.field(context)
