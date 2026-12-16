from ..fssp_context import birth_match
from .base import DocumentFieldExtractor


class BirthDateExtractor(DocumentFieldExtractor):
    key = "birth_date"
    label = "Дата рождения"

    def extract(self, context):
        match, offset = birth_match(context.text)
        if match and len(match[1]) > 4:
            value = "".join(match[1].split()).replace("/", ".").replace("-", ".")
            return self.field(context, value, (offset + match.start(1), offset + match.end(1)))
        return self.field(context)
