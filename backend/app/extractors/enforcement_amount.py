from ..parse_context import ExtractionContext
from .account_amount import AccountAmountExtractor
from .base import DocumentFieldExtractor


class EnforcementAmountExtractor(DocumentFieldExtractor):
    key = "amount"
    label = "Сумма взыскания"
    row_amount = AccountAmountExtractor()

    def extract(self, context):
        # The debt is repeated per account. Keep the first amount and its exact region.
        for row in context.account_rows:
            scope = ExtractionContext(context.document, context.document_text, row)
            amount = self.row_amount.extract(scope)
            if amount["value"]:
                return {**amount, "label": self.label}
        return self.field(context)
