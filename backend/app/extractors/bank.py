import re

from .base import AccountFieldExtractor


class BankExtractor(AccountFieldExtractor):
    key = 'bank'
    label = 'Банк'
    pattern = r"(?:наименование банка|открыт\w* в)\s*:?\s*([^,;]{3,75}?)(?=\s+БИК|[,;]|$)"

    def extract(self, context):
        account = context.account
        if account is None:
            return self.result(context)
        field = super().extract(context)
        if field["value"] is not None or not account.only_account_on_page:
            return field

        # A page-wide bank name is usable only when it is unambiguous.
        matches = list(re.finditer(
            r'кредитной организации\s+((?:АО|ПАО|ООО)\s+[«"][^»"]+[»"])',
            account.page_text, re.I,
        ))
        if len(matches) == 1:
            return self.result(context, matches[0], account.page_offset)
        return field
