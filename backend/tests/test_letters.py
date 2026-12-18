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

    def test_mixed_accounts_and_wrapping(self):
        from app.letters import FILTERS, letter_context
        doc = store.letter_documents("a")[0]
        doc["accounts"][1].update(closed=True, closed_date="2026-08-05")
        doc["accounts"].append(dict(closed=True, fields=[
            dict(key="account_number", value="40817810000000000003", verified=True)]))
        context = letter_context(doc)
        context["fields"].update(osp_name="Главное управление Федеральной службы судебных приставов по г. Москве",
                                 osp_address="Москва", incoming_number="123")
        for path in TEMPLATE.parent.glob("*.docx"):
            output = WordTemplate(path, FILTERS).render(context)
            text = read_text(output)
            self.assertIn("40817810000000000001", text)
            self.assertIn("счёт № 40817810000000000002 закрыт 05.08.2026, счёт № 40817810000000000003 закрыт.", text)
            self.assertEqual(text.count("40817810000000000002"), 1)
            with ZipFile(BytesIO(output)) as letter:
                self.assertGreaterEqual(letter.read("word/document.xml").count(b"<w:br"), 2)

    def test_ssp_above_osp_in_every_template(self):
        from app.letters import FILTERS, letter_context
        context = letter_context(store.letter_documents("a")[0])
        context["fields"].update(osp_name="Районный ОСП", osp_address="Москва", incoming_number="123")
        for path in TEMPLATE.parent.glob("*.docx"):
            template = WordTemplate(path, FILTERS)
            self.assertIn("В Районный ОСП", read_text(template.render(context)))
            context["fields"]["ssp_name"] = "Региональная ССП"
            with ZipFile(BytesIO(template.render(context))) as doc:
                xml = doc.read("word/document.xml").decode()
                self.assertRegex(xml, r"В Региональная ССП</w:t><w:br/><w:t[^>]*>Районный ОСП")
            del context["fields"]["ssp_name"]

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

    def test_independent_catalog_titles(self):
        import json
        from app.letter_catalog import load_catalog
        with tempfile.TemporaryDirectory() as folder, patch("app.letter_catalog.TEMPLATES", Path(folder)):
            path = Path(folder) / "catalog.json"
            (Path(folder) / "reply.docx").touch()
            path.write_text(json.dumps({"reply": {"label": "Длинная подпись", "filename": "Ответ"}}))
            self.assertEqual(load_catalog()["reply"]["filename"], "Ответ")
            path.write_text(json.dumps({"reply": "Старый формат"}))
            self.assertEqual(load_catalog()["reply"]["label"], "Старый формат")
            path.write_text(json.dumps({"reply": {"label": "Ответ", "filename": " "}}))
            with self.assertRaises(ValueError):
                load_catalog()

    def test_template_underscores_are_preserved(self):
        from app.letters import letter_filename
        doc = {"template_key": "custom", "fields": [
            {"key": "incoming_number", "value": "001"},
            {"key": "client_full_name", "value": "Иванов Игорь"}]}
        with patch.dict("app.letters.CATALOG", {"custom": {"label": "Для закрытых счетов", "filename": "Ответ_ФССП"}}):
            self.assertEqual(letter_filename(doc, set()), "001 Иванов Игорь Ответ_ФССП.docx")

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
