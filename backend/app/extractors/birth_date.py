from ..fssp_context import birth_match
from .base import DocumentFieldExtractor


class BirthDateExtractor(DocumentFieldExtractor):
    key = "birth_date"
    label = "Дата рождения"

    def extract(self, context):
        match, offset = birth_match(context.text)
        if match and len(match[1]) == 10:
            return self.result(context, match, offset)
        return self.field(context)
