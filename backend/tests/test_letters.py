import tempfile
import unittest
from io import BytesIO
from pathlib import Path
from unittest.mock import patch
from xml.dom.minidom import parseString
from zipfile import ZipFile

from fastapi import HTTPException

from app import registry_store as store
from app.letters import TEMPLATE, export_letters
from app.registry_api import letters
from app.word_template import WORD, WordTemplate


def read_text(content):
    with ZipFile(BytesIO(content)) as doc:
        with parseString(doc.read("word/document.xml")) as xml:
            return " ".join(t.firstChild.data for t in xml.getElementsByTagNameNS(WORD, "t")
                            if t.firstChild)


class LetterTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        db = patch.object(store, "REGISTRY_DB", Path(directory.name) / "db.sqlite")
        db.start()
        self.addCleanup(db.stop)
        data = dict(osp_name="Тестовый ОСП", resolution_date="2025-02-25",
                    resolution_number="123/25/4", proceeding_number="101/25/001-ИП",
                    proceeding_date="2025-01-10", claimant="А & Б <тест>",
                    enforcement_subject="Штраф ГИБДД", enforcement_amount="12345.60",
                    client_inn="000000000000")
        accounts = [{"fields": [dict(key="account_number", value=number, verified=True)]}
                    for number in ("40817810000000000001", "40817810000000000002")]
        for key in ("a", "b", "c", "d"):
            data["client_full_name"] = "Тест " + key
            fields = [dict(key=k, value=v, verified=True) for k, v in data.items()]
            store.save_document(key, "same.pdf", fields, accounts, actor_id=1)
        store.transition_batch(["a", "b", "c"], "enter", 2)
        store.transition_batch(["a", "b", "c"], "check", 3)
        store.transition_document("c", "print", 4)

    def test_batch_templates_and_selection(self):
        before = store.list_people()
        with self.assertRaises(store.RegistryConflict):
            store.choose_templates(["a", "c"], "notice")
        self.assertEqual(store.list_people(), before)
        store.choose_templates(["a", "b"], "notice")
        with ZipFile(BytesIO(export_letters(ids={"b"}))) as archive:
            self.assertEqual(len(archive.namelist()), 1)
            text = read_text(archive.read(archive.namelist()[0]))
            self.assertIn("Тест b", text)
            self.assertIn("УВЕДОМЛЕНИЕ О СЧЕТАХ", text)
        self.assertIn("УВЕДОМЛЕНИЕ О СЧЕТАХ", read_text(export_letters("a")))
        with self.assertRaises(store.RegistryConflict):
            export_letters(ids={"b", "c"})

    def test_downloads_are_read_only(self):
        before = store.list_people()
        text = read_text(export_letters("a"))
        for expected in ("А & Б <тест>", "Тест a", "12 345,60", "25.02.2025",
                         "40817810000000000001", "40817810000000000002"):
            self.assertIn(expected, text)
        self.assertNotIn("{{", text)
        with ZipFile(BytesIO(export_letters())) as archive:
            self.assertEqual(len(set(archive.namelist())), 2)
            texts = [read_text(archive.read(name)) for name in archive.namelist()]
            for key in ("a", "b"):
                self.assertTrue(any("Тест " + key in item for item in texts))
        self.assertEqual(store.list_people(), before)
        for key in ("c", "d"):
            with self.assertRaises(store.RegistryConflict):
                export_letters(key)

    def test_document_selection_and_mixed_archive(self):
        from app.letter_catalog import DEFAULT_TEMPLATE
        docs = lambda: {d["id"]: d for p in store.list_people() for d in p["documents"]}
        self.assertEqual(docs()["a"]["template_key"], DEFAULT_TEMPLATE)
        store.choose_template("a", "notice")
        self.assertEqual(docs()["a"]["status"], "checked")
        self.assertIn("УВЕДОМЛЕНИЕ О СЧЕТАХ", read_text(export_letters("a", "notice")))
        with self.assertRaises(store.RegistryConflict):
            export_letters("a", "letter")
        with ZipFile(BytesIO(export_letters())) as archive:
            texts = [read_text(archive.read(path)) for path in archive.namelist()]
            self.assertTrue(any("Тест a" in text and "Количество счетов" in text for text in texts))
            self.assertTrue(any("Тест b" in text and "Взыскатель" in text for text in texts))
        store.transition_document("a", "print", 1)
        self.assertEqual(docs()["a"]["template_key"], "notice")
        with self.assertRaises(ValueError):
            store.choose_template("b", "../notice")
        for key in ("c", "d"):
            with self.assertRaises(store.RegistryConflict):
                store.choose_template(key, "letter")

    def test_both_templates_without_sd_date(self):
        from app.letters import DIRECT_TEMPLATE, FILTERS, letter_context
        doc = store.list_people("active")[0]["documents"][0]
        context = letter_context(doc)
        fields = context["fields"]
        fields.update(proceeding_number="123/25/001-СД", incoming_number="123", osp_address="Адрес ОСП")
        fields.pop("proceeding_date")
        for path in (TEMPLATE, DIRECT_TEMPLATE):
            text = read_text(WordTemplate(path, FILTERS).render(context))
            self.assertIn("123/25/001-СД сообщаем", text)

    def test_split_word_runs(self):
        template = WordTemplate(TEMPLATE, {})
        template.parts["word/document.xml"] = (
            f'<w:document xmlns:w="{WORD}"><w:body><w:p><w:r><w:t>№ {{{{ fi</w:t></w:r>'
            '<w:r><w:t>elds.id }} — {{ fields.name }}</w:t></w:r></w:p></w:body></w:document>'
        ).encode()
        result = template.render(dict(fields=dict(id="001", name="Тест")))
        self.assertIn("№ 001", read_text(result))
        self.assertIn("Тест", read_text(result))

    def test_access_and_missing_variable(self):
        with patch("app.registry_api.require_grant", side_effect=HTTPException(403)) as grant:
            with self.assertRaises(HTTPException):
                letters("a", "session")
            grant.assert_called_once_with("session", "print")
        with patch("app.registry_api.require_grant"), patch("app.letters.letter_context", return_value={}):
            with self.assertRaises(HTTPException) as error:
                letters("a", "session")
            self.assertEqual(error.exception.status_code, 422)

    def test_safe_numbered_names(self):
        from app.letters import letter_filename
        used = set()
        def name(number):
            return letter_filename({"id": "test", "fields": [
                {"key": "incoming_number", "value": number}]}, used)
        self.assertEqual(name("001/А"), "001-А.docx")
        self.assertEqual(name("001:А"), "001-А-001.docx")
        self.assertEqual(name("../../001"), "001.docx")
        self.assertEqual(name(""), "letter-test.docx")
