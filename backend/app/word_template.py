"""Render inline Jinja expressions in Word paragraphs, tables and headers."""
import re
from functools import lru_cache
from io import BytesIO
from xml.dom.minidom import parseString
from zipfile import ZipFile, ZIP_DEFLATED

from jinja2 import Environment, StrictUndefined, TemplateError

WORD = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
EXPRESSION = re.compile(r"{{.*?}}", re.S)
DOCX_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


class WordTemplate:
    def __init__(self, path, filters):
        with ZipFile(path) as source:
            self.parts = {name: source.read(name) for name in source.namelist()}
        if "word/document.xml" not in self.parts:
            raise TemplateError("Missing document body")
        # XML escaping is handled by the DOM writer after substitution.
        engine = Environment(undefined=StrictUndefined, autoescape=False)
        engine.filters.update(filters)
        self.compile = lru_cache(maxsize=128)(engine.from_string)

    def _paragraph(self, paragraph, context):
        # Word may split a single placeholder into several formatted runs.
        spans = []
        text = ""
        for node in paragraph.getElementsByTagNameNS(WORD, "t"):
            parent = node.parentNode
            while parent is not paragraph and parent.localName != "p":
                parent = parent.parentNode
            if parent is not paragraph or not node.firstChild:
                continue
            start = len(text)
            text += node.firstChild.data
            spans.append((start, len(text), node.firstChild))

        if "{{" in EXPRESSION.sub("", text) or "{%" in text:
            raise TemplateError("Use complete inline expressions within a paragraph")
        # Reverse order keeps the original offsets for earlier replacements.
        for match in reversed(list(EXPRESSION.finditer(text))):
            value = self.compile(match[0]).render(**context)
            for start, end, node in spans:
                if end <= match.start() or start >= match.end():
                    continue
                left = max(0, match.start() - start)
                right = match.end() - start
                node.data = node.data[:left] + value + node.data[right:]
                value = ""

    def render(self, context):
        output = BytesIO()
        with ZipFile(output, "w", compression=ZIP_DEFLATED) as archive:
            for name, content in self.parts.items():
                if re.fullmatch(r"word/(?:document|header[0-9]+|footer[0-9]+)\.xml", name):
                    with parseString(content) as xml:
                        for paragraph in xml.getElementsByTagNameNS(WORD, "p"):
                            self._paragraph(paragraph, context)
                        content = xml.toxml(encoding="utf-8")
                archive.writestr(name, content)
        return output.getvalue()
