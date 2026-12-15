import re

from ..fssp_context import introduction
from ..subjects import BY_TEXT, SUBJECTS, normalize
from .base import DocumentFieldExtractor


# The short generic entry must never match a more specific debt by prefix.
END = r"(?=[,;.]?\s*(?:в\s+размере|на\s+сумму|в\s+отношении|должник\b|в\s+валюте)|;|$)"
LABELLED = re.compile(
    r"\bпредмет\s+исполнения\s*[:–—-]?\s*(.{2,350}?)" + END, re.I | re.S,
)
# Without a label, only complete, specific formulations in the introduction count.
PHRASES = "|".join(r"\s+".join(map(re.escape, item.split()))
                   for item in sorted(SUBJECTS, key=len, reverse=True)
                   if item != "Задолженность" and "…" not in item)
UNLABELLED = re.compile(r"(?<!\w)(" + PHRASES + ")" + END, re.I)


class EnforcementSubjectExtractor(DocumentFieldExtractor):
    key = "enforcement_subject"
    label = "Предмет исполнения"

    def extract(self, context):
        section = introduction(context.text).rstrip()
        matches = list(LABELLED.finditer(section)) or list(UNLABELLED.finditer(section))
        if len(matches) != 1:
            return self.field(context)
        match = matches[0]
        raw = match[1].strip()
        # Unknown wording remains available for manual review, never guessed.
        return self.field(context, BY_TEXT.get(normalize(raw), raw), match.span(1))
