from ..fssp_context import birth_match
from .base import DocumentFieldExtractor


class BirthYearExtractor(DocumentFieldExtractor):
    key = "birth_year"
    label = "Год рождения"

    def extract(self, context):
        match, offset = birth_match(context.text)
        if not match:
            return self.field(context)
        end = offset + match.end(1)
        return self.field(context, match[1][-4:], (end - 4, end))
