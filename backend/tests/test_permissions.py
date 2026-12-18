import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import HTTPException, Response

from app import access, registry_api as api, registry_store as store
from app.sessions import COOKIE_NAME


class PermissionsTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        db = patch.object(store, "REGISTRY_DB", Path(directory.name) / "registry.sqlite")
        db.start()
        self.addCleanup(db.stop)
        self.admin = self.login(access.ADMIN_LOGIN, access.ADMIN_PASSWORD)
        profile = access.create_profile(access.ProfileInput(
            name="Тест", login="operator", password="local-test-123"), self.admin)
        self.uid = profile["id"]
        self.session = self.login("operator", "local-test-123")

    def login(self, login, password):
        response = Response()
        access.login(access.LoginInput(login=login, password=password), response)
        return response.headers["set-cookie"].split(COOKIE_NAME + "=")[1].split(";")[0]

    def grant(self, *grants):
        access.update_grants(self.uid, access.GrantInput(grants=list(grants)), self.admin)
        self.assertEqual(access.presence(self.session)["profile"]["grants"], list(grants))

    def denied(self, fn, *args):
        with self.assertRaises(HTTPException) as error:
            fn(*args, self.session)
        self.assertEqual(error.exception.status_code, 403)

    def submission(self, mode):
        return api.ReviewSubmission(mode=mode, document_id="doc", filename="scan.pdf", fields=[], accounts=[])

    def test_routes_have_separate_permissions(self):
        for grant, forbidden in [("verify1", 2), ("verify", 1)]:
            self.grant(grant)
            self.denied(api.submit, self.submission(forbidden))
        self.grant("verify1", "verify", "enter", "check", "print")
        for grant in ("verify1", "verify"):
            self.assertEqual(access.require_grant(self.session, grant), self.uid)

    def test_view_only_and_live_revocation(self):
        store.save_document("doc", "scan.pdf", [], [], actor_id=1)
        self.assertEqual(len(api.people("active", self.session)), 1)
        self.denied(access.profiles)
        self.denied(api.submit, self.submission(2))
        self.denied(api.letters, None)
        self.denied(api.letters, "doc")
        batch = api.Selection(ids=["doc"])
        for action in api.TRANSITION_GRANTS:
            self.denied(api.transition, "doc", action)
            self.denied(api.change_batch, action, batch)
        for kind in api.EXPORT_GRANTS:
            self.denied(api.export, kind, None)
            self.denied(api.export_selection, kind, batch)
        self.grant("enter")
        self.assertEqual(api.export_selection("transfer", batch, self.session).status_code, 200)
        api.transition("doc", "enter", self.session)
        self.denied(api.transition, "doc", "check")
        self.grant("check")
        api.change_batch("check", batch, self.session)
        self.denied(api.change_batch, "print", batch)
        self.grant("print")
        api.change_batch("print", batch, self.session)
        self.grant()
        self.denied(api.transition, "doc", "back_to_print")
        self.denied(api.export, "history", None)
        self.assertEqual(api.people("history", self.session)[0]["documents"][0]["status"], "printed")

    def test_operation_log_with_retry_and_print(self):
        import asyncio
        from io import BytesIO
        from openpyxl import load_workbook
        from uuid import UUID
        from app import main
        from app.sessions import token_hash

        self.grant("verify1", "print")
        async def mock_scan(*args):
            return dict(status="processed", attempt=dict(
                started_at="2026-01-01T10:00:00+00:00", ended_at="2026-01-01T10:00:01.250+00:00",
                duration_ms=1250))

        def scan(previous=None):
            data = asyncio.run(main.parse_documents(
                files=[object()], layout='{"1":{"rotation":90}}' if previous else "{}",
                expected_sha256=None, operation_id=UUID(previous["operation_id"]) if previous else None,
                original_id=previous["document_id"] if previous else None, mode=1, session=self.session))
            return data["results"][0]

        with patch.object(main, "_parse_upload", mock_scan):
            first = scan()
            doc_id = first["document_id"]
            operation = first["operation_id"]
            api.activity(api.ReviewActivity(document_id=doc_id, operation_id=operation,
                         mode=1, action="review_start", visible_ms=0), self.session)
            second = scan(first)
        self.assertEqual(second["operation_id"], operation)
        self.assertNotEqual(second["attempt_id"], first["attempt_id"])
        timing = dict(operation_id=operation, visible_ms=3456)
        fields = [dict(key="incoming_number", label="СЭД", value="001")]
        for _ in range(2):
            store.save_document(doc_id, "a.pdf", fields, [], mode=1, actor_id=self.uid,
                                timing=timing, session=self.session)
        api.transition(doc_id, "print", self.admin)
        book = load_workbook(BytesIO(access.export_registry(self.admin).body))
        rows = list(book["События"].values)[1:]
        stats = book["Статистика"]
        self.assertEqual(stats["C3"].value, "=SUM('События'!$O$2:$O$10)")
        self.assertEqual(stats["C6"].value, """=IFERROR(AVERAGE('События'!$P$2:$P$10),"")""")
        self.assertEqual([row[15] for row in rows if row[15] is not None], [3.456])
        self.assertEqual(stats["A21"].value, self.uid)
        self.assertEqual(stats["G21"].data_type, "f")
        self.assertEqual({row[1] for row in rows}, {operation})
        self.assertEqual({row[3] for row in rows}, {"001"})
        self.assertEqual([row[12] for row in rows if row[9] == "recognition_end"], [1.25, 1.25])
        self.assertEqual([row[13] for row in rows if row[9] == "verify"], [3.456])
        self.assertEqual(rows[-1][9], "print")
        self.assertEqual(rows[0][5], self.uid)
        self.assertNotIn(rows[0][4], [self.session, token_hash(self.session), None])
        self.assertNotEqual(rows[0][4], rows[-1][4])
        access.clear_registry(access.RegistryClearInput(confirm="CLEAR_REGISTRY"), self.admin)
        with store.connection() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM operation_events").fetchone()[0], 0)

    def test_empty_statistics(self):
        from io import BytesIO
        from openpyxl import load_workbook
        report = load_workbook(BytesIO(access.export_registry(self.admin).body))
        sheet = report["Статистика"]
        self.assertEqual(sheet.max_row, 20)
        self.assertEqual(sheet["C3"].value, "=SUM('События'!$O$2:$O$2)")
        self.assertIn("IFERROR", sheet["C6"].value)
        self.assertEqual(report.calculation.calcMode, "auto")

    def test_email_login(self):
        access.create_profile(access.ProfileInput(
            name="Сотрудник", login="Test.User+1@example.ru", password="local-test-123"), self.admin)
        self.assertTrue(self.login("test.user+1@example.ru", "local-test-123"))
        for bad in ("user@", "a@@example.ru", "user@.ru", "user name@example.ru", "a@bad..ru"):
            self.assertFalse(access.valid_login(bad))

    def test_direct_company_print_then_archive(self):
        from app.registry_validation import DATE_FIELDS

        self.grant("verify1")
        values = dict.fromkeys(api.DIRECT_FIELDS, "Пример")
        values.update(dict.fromkeys(DATE_FIELDS, "2025-01-15"))
        values.update(enforcement_amount="100.00", client_inn="0123456789", client_full_name="ООО «Пример»",
                      osp_code="01234", incoming_number="001-СЭД/23", osp_address="ул. Примерная, 42")
        submission = self.submission(1)
        submission.fields = [api.ReviewField(key=k, label=k, value=v, verified=True)
                             for k, v in values.items()]
        submission.accounts = [api.ReviewAccount(fields=[
            api.ReviewField(key="account_number", label="Счёт", value="40702810000000000001", verified=True)
        ])]
        with self.assertRaises(HTTPException) as error:
            api.submit(submission, self.session)
        self.assertIn("birth_date", error.exception.detail)
        submission.debtor_type = "company"
        inn = next(f for f in submission.fields if f.key == "client_inn")
        inn.value = ""
        with self.assertRaises(HTTPException) as missing:
            api.submit(submission, self.session)
        self.assertIn("client_inn", missing.exception.detail)
        inn.value = "0123456789"
        submission.accounts[0].closed_date = "2026-08-05"
        with self.assertRaises(HTTPException):
            api.submit(submission, self.session)
        submission.accounts[0].closed = True
        ssp = next(f for f in submission.fields if f.key == "ssp_name")
        ssp.value = ""
        with self.assertRaises(HTTPException) as missing:
            api.submit(submission, self.session)
        self.assertIn("ssp_name", missing.exception.detail)
        ssp.value = "Региональная ССП"
        self.assertEqual(api.submit(submission, self.session)["status"], "checked")
        self.assertEqual(access.read_osp("01234", self.session)["entry"]["ssp_name"], "Региональная ССП")
        choice = api.TemplateChoice(key="notice")
        self.denied(api.select_template, "doc", choice)
        self.denied(api.letters, "doc")
        self.denied(api.transition, "doc", "print")
        self.grant("verify1", "print")
        from io import BytesIO
        from zipfile import ZipFile
        from urllib.parse import unquote
        # The administrator downloads the operator's letter.
        response = api.letters("doc", self.admin)
        self.assertIn("filename*=UTF-8''001-СЭД-23 ООО «Пример» Ответ на постановление.docx", unquote(response.headers["content-disposition"]))
        with ZipFile(BytesIO(response.body)) as letter:
            xml = letter.read("word/document.xml").decode()
            self.assertIn("Тест (operator)", xml)
            self.assertIn("001-СЭД/23", xml)
            self.assertIn("счёт № 40702810000000000001 закрыт 05.08.2026", xml)
            self.assertIn("ул. Примерная, 42", xml)
            self.assertNotIn("{{", xml)
        self.assertEqual(api.people("active", self.session)[0]["documents"][0]["status"], "checked")
        api.select_template("doc", choice, self.session)
        with ZipFile(BytesIO(api.letters("doc", self.session, "notice").body)) as letter:
            self.assertIn("УВЕДОМЛЕНИЕ О СЧЕТАХ", letter.read("word/document.xml").decode())
        with ZipFile(BytesIO(api.letters(session=self.admin).body)) as archive:
            self.assertEqual(archive.namelist(), ["001-СЭД-23 ООО «Пример» Уведомление о счетах.docx"])
            with ZipFile(BytesIO(archive.read("001-СЭД-23 ООО «Пример» Уведомление о счетах.docx"))) as letter:
                self.assertIn("Тест (operator)", letter.read("word/document.xml").decode())
        api.transition("doc", "back_to_control", self.session)
        self.assertEqual(api.people("active", self.session)[0]["documents"][0]["status"], "returned")
        next(f for f in submission.fields if f.key == "resolution_number").value = "123/456"
        self.assertEqual(api.submit(submission, self.session)["status"], "checked")
        docs = api.people("active", self.session)[0]["documents"]
        self.assertEqual([doc["id"] for doc in docs], ["doc"])
        self.assertEqual(store.field_value(docs[0]["fields"], "resolution_number"), "123/456")
        self.assertEqual(docs[0]["template_key"], "notice")
        self.assertTrue(api.letters("doc", self.session).body.startswith(b"PK"))
        api.transition("doc", "print", self.session)
        self.assertEqual(api.people("history", self.session)[0]["documents"][0]["status"], "printed")

    def test_person_birth_date_in_both_routes(self):
        self.grant("verify1", "verify")
        for mode, keys in [(1, api.DIRECT_FIELDS), (2, api.REQUIRED_FIELDS)]:
            submission = self.submission(mode)
            submission.debtor_type = "person"
            submission.document_id = f"person-{mode}"
            values = dict.fromkeys(keys, "Пример")
            values.update(incoming_date="2025-01-15", incoming_number=f"СЭД-{mode}", osp_code="01234", resolution_date="2025-01-15", proceeding_date="2025-01-12",
                          client_full_name="Иванов Иван Иванович", enforcement_amount="100.00",
                          birth_date="1980-02-30")
            if mode == 2:
                values.update(enforcement_subject=api.SUBJECTS[0], bank_bik="012345678",
                              recipient_inn="1234567890", recipient_kpp="123456789",
                              recipient_bank_account="1"*20, settlement_account="2"*20,
                              okato_oktmo="12345678", uin="0", kbk="0", remaining_amount="100.00",
                              principal_debt="100.00", enforcement_fee="0.00")
            submission.fields = [api.ReviewField(key=k, label=k, value=v, verified=True)
                                 for k, v in values.items()]
            submission.accounts = [api.ReviewAccount(fields=[
                api.ReviewField(key="account_number", label="Счёт", value="40817810000000000001", verified=True)
            ])]
            with self.assertRaises(HTTPException) as invalid:
                api.submit(submission, self.session)
            self.assertIn("birth_date", invalid.exception.detail)
            next(f for f in submission.fields if f.key == "birth_date").value = "1980-02-29"
            number = next(f for f in submission.fields if f.key == "proceeding_number")
            date = next(f for f in submission.fields if f.key == "proceeding_date")
            date.value, date.verified = "", False
            number.value = "123/25/001-ИП"
            with self.assertRaises(HTTPException) as missing:
                api.submit(submission, self.session)
            self.assertIn("proceeding_date", missing.exception.detail)
            number.value = "123/25/001-СД"
            date.value = "2025-02-31"
            with self.assertRaises(HTTPException) as bad_date:
                api.submit(submission, self.session)
            self.assertIn("proceeding_date", bad_date.exception.detail)
            date.value = ""
            saved = api.submit(submission, self.session)
            self.assertEqual(saved["status"], "checked" if mode == 1 else "verified")
        self.assertEqual(len(api.people("active", self.session)), 2)

    def test_ocr_admin_only_and_persistence(self):
        from app.ocr_settings import OcrSettings, load_settings
        settings = OcrSettings(profile="maximum", threshold=85, deskew=False)
        self.denied(access.read_ocr)
        self.denied(access.save_ocr, settings)
        self.denied(access.reset_ocr)
        self.assertEqual(access.read_ocr(self.admin), OcrSettings())
        access.save_ocr(settings, self.admin)
        self.assertEqual(load_settings(), settings)
        access.reset_ocr(self.admin)
        self.assertEqual(load_settings(), OcrSettings())

    def test_registry_clear_only_with_admin_confirmation(self):
        from pydantic import ValidationError
        self.grant("verify1")
        access.save_ocr(access.OcrSettings(profile="enhanced"), self.admin)
        for key in ("active", "history"):
            store.save_document(key, "test.pdf", [], [], actor_id=self.uid, mode=1)
        store.transition_document("history", "print", 1)
        with self.assertRaises(ValidationError):
            access.RegistryClearInput(confirm="no")
        data = access.RegistryClearInput(confirm="CLEAR_REGISTRY")
        self.denied(access.clear_registry, data)
        self.assertEqual(len(store.list_people()), 2)
        self.assertEqual(access.clear_registry(data, self.admin), {"deleted": 2})
        self.assertEqual(store.list_people(), [])
        with store.connection() as db:
            for table in ("documents", "printed_documents", "workflow_events"):
                self.assertEqual(db.execute(f"SELECT count(*) FROM {table}").fetchone()[0], 0)
        self.assertEqual(access.read_ocr(self.admin).profile, "enhanced")
        self.assertEqual(access.presence(self.session)["profile"]["grants"], ["verify1"])

    def test_osp_csv_and_concurrent_correction(self):
        from io import BytesIO
        from fastapi import UploadFile
        from app.osp_directory import DirectoryConflict

        def upload(rows):
            text = "osp_code;osp_name;osp_address\n" + rows
            return UploadFile(file=BytesIO(text.encode("utf-8-sig")))

        self.denied(access.export_osp)
        self.denied(access.import_osp, upload(""))
        csv = upload("01234;Первый ОСП;ул. Тестовая,1\n05678;Другой ОСП;Адрес")
        self.assertEqual(access.import_osp(csv, self.admin)["added"], 2)
        exported = access.export_osp(self.admin).body
        self.assertIn("01234;Первый ОСП;ул. Тестовая, 1", exported.decode("utf-8-sig"))
        self.assertEqual(access.import_osp(UploadFile(file=BytesIO(exported)), self.admin)["unchanged"], 2)
        for bad in ["1234;ОСП;А", "01234;ОСП;Б", "11111;=1;В"]:
            with self.assertRaises(HTTPException):
                access.import_osp(upload("01234;Замена;А\n" + bad), self.admin)
        self.assertEqual(access.export_osp(self.admin).body, exported)
        fields = [dict(key=k, value=v) for k, v in dict(
            osp_code="01234", osp_name="Первый ОСП", osp_address="Новый адрес",
            client_full_name="Тест").items()]
        with self.assertRaises(DirectoryConflict):
            store.save_document("doc", "test.pdf", fields, [])
        self.assertFalse(store.list_people())
        store.save_document("doc", "test.pdf", fields, [], osp_revision=1)
        self.assertEqual(access.read_osp("01234", self.session)["entry"]["revision"], 2)
        self.assertEqual(access.import_osp(upload("01234;ОСП;Адрес"), self.admin)["updated"], 1)
        with self.assertRaises(DirectoryConflict):
            store.save_document("other", "test.pdf", fields, [], osp_revision=2)
        self.assertIsNotNone(access.read_osp("05678", self.session)["entry"])

    def test_ssp_migration_and_csv(self):
        import sqlite3
        from app import osp_directory as directory
        with sqlite3.connect(":memory:") as db:
            db.row_factory = sqlite3.Row
            db.execute("CREATE TABLE osp_directory(code TEXT PRIMARY KEY, name TEXT, address TEXT, revision INTEGER)")
            db.execute("INSERT INTO osp_directory VALUES ('00123', 'ОСП', 'Адрес', 3)")
            db.commit()
            directory.ensure_schema(db)
            directory.ensure_schema(db)
            self.assertEqual(directory.lookup(db, "00123")["ssp_name"], "")
            record = directory.normalize("00123", "ОСП", "Адрес", "Главное  управление")
            with self.assertRaises(directory.DirectoryConflict):
                directory.put(db, record)
            directory.put(db, record, confirmed_revision=3)
            self.assertEqual(directory.search(db, "главное", 0)["items"][0]["revision"], 4)
            self.assertEqual(list(directory.parse_csv(directory.export_csv(db))), [record])
            old = "osp_code;osp_name;osp_address\n00123;ОСП;Новый адрес"
            directory.put(db, next(iter(directory.parse_csv(old.encode()))), admin_import=True)
            self.assertEqual(directory.lookup(db, "00123")["ssp_name"], "Главное управление")

    def test_staff_search_by_code_or_name(self):
        from io import BytesIO
        from fastapi import UploadFile
        rows = [f"{i:05d};Северный ОСП № {i};Адрес" for i in range(22)]
        data = "osp_code;osp_name;osp_address\n" + "\n".join(rows)
        access.import_osp(UploadFile(file=BytesIO(data.encode())), self.admin)
        with self.assertRaises(HTTPException):
            access.search_osp("Север")
        page = access.search_osp("СЕВЕР", 0, self.session)
        self.assertEqual(len(page["items"]), 20)
        self.assertTrue(page["more"])
        self.assertEqual(len(access.search_osp("север", 20, self.session)["items"]), 2)
        self.assertEqual(access.search_osp("0021", 0, self.session)["items"][0]["code"], "00021")
        self.assertFalse(access.search_osp("южный", 0, self.session)["items"])

    def test_return_preserves_source_digest(self):
        layouts = {"1": {"rotation": 90, "split": "vertical"}}
        store.save_document("scan", "test.pdf", [], [], mode=1, source_sha256="a"*64, layouts=layouts)
        store.transition_document("scan", "back_to_control", 1)
        for digest in (None, "b"*64):
            with self.assertRaises(store.RegistryConflict):
                store.save_document("scan", "test.pdf", [], [], mode=1, source_sha256=digest)
        doc = store.list_people("active")[0]["documents"][0]
        self.assertEqual(doc["source_sha256"], "a"*64)
        self.assertEqual(doc["layouts"], layouts)
        self.assertEqual(doc["status"], "returned")
        saved = store.save_document("scan", "test.pdf", [], [], mode=1, source_sha256="a"*64, layouts=layouts)
        self.assertEqual(saved["id"], "scan")

    def test_incoming_numbers_include_history_and_old_records(self):
        from app.incoming_numbers import DuplicateIncomingNumber

        def save(key, number, mode=1):
            fields = [dict(key="incoming_number", value=number)]
            return store.save_document(key, "test.pdf", fields, [], mode=mode)

        save("a", " ВХ-123 ")
        store.transition_document("a", "print", 1)
        # Simulate the first save after upgrading an existing database.
        with store.connection() as db:
            db.execute("DROP TABLE incoming_numbers")
        with self.assertRaises(DuplicateIncomingNumber) as duplicate:
            save("b", "вх-123", 2)
        self.assertEqual(duplicate.exception.suggestion, "вх-123-001")
        save("b", "ВХ-123-001", 2)
        for number in ("ВХ-123", "ВХ-123-001"):
            with self.assertRaises(DuplicateIncomingNumber) as duplicate:
                save("c", number)
            self.assertEqual(duplicate.exception.suggestion, "ВХ-123-002")
        save("c", "ВХ-123-002")
        store.transition_document("c", "back_to_control", 1)
        self.assertEqual(save("c", "ВХ-123-002")["status"], "checked")
        store.transition_document("c", "back_to_control", 1)
        save("c", "ВХ-124")
        save("d", "ВХ-123-002")

    def test_admin_export_includes_history_and_first_recognition(self):
        from io import BytesIO
        from openpyxl import load_workbook
        self.grant("verify", "verify1", "check", "enter", "print")
        self.denied(access.export_registry)
        fields = [dict(key="incoming_number", label="СЭД", value="001"),
                  dict(key="osp_name", label="ОСП", value="Проверено")]
        original = dict(fields={"osp_name": "=ошибка"}, accounts=["111", "222"])
        accounts = [{"fields": [dict(key="account_number", value="222")]}]
        store.save_document("first", "a.pdf", fields, accounts, actor_id=self.uid, mode=1, recognition=original)
        store.transition_document("first", "back_to_control", self.uid)
        store.save_document("first", "a.pdf", fields, accounts, actor_id=self.uid, mode=1,
                            recognition=dict(fields={}, accounts=[]))
        store.transition_document("first", "print", self.uid)
        store.save_document("legacy", "b.pdf", fields[1:], [], mode=2)
        report = load_workbook(BytesIO(access.export_registry(self.admin).body))
        self.assertEqual(report.sheetnames, ["Документы", "Счета", "Сверка полей", "Операции", "События", "Статистика"])
        self.assertEqual(report["События"]["O2"].value, 1)
        self.assertEqual(report["События"]["O4"].value, 0)
        self.assertEqual(report["Статистика"]["C5"].value, "=C4-C3")
        self.assertEqual(report["Статистика"]["C6"].data_type, "f")
        self.assertEqual(report["Статистика"]["A21"].value, self.uid)
        self.assertEqual(report["Документы"].max_row, 3)
        self.assertEqual(report["Счета"]["C2"].value, "222")
        self.assertEqual(report["Операции"].max_row, 5)
        cells = list(report["Сверка полей"].iter_rows(min_row=2))
        self.assertEqual({line[-1].value for line in cells},
                         {"Исправлено", "Совпадает", "Удалено", "Ручной ввод", "Нет исходных данных"})
        line = next(line for line in cells if line[-1].value == "Исправлено")
        self.assertEqual(line[5].data_type, "s")
        self.assertEqual((line[5].value, line[6].value), ("=ошибка", "Проверено"))

    def test_delete_only_returned_document_of_permitted_route(self):
        def create(key, mode, number):
            fields = [
                {"key": "incoming_number", "value": number},
                {"key": "client_inn", "value": "0123456789"},
                {"key": "client_full_name", "value": "Тест"},
            ]
            return store.save_document(key, "test.pdf", fields, [], mode=mode, actor_id=self.uid)

        one = create("first", 1, "001")
        two = create("second", 2, "002")
        self.assertEqual(one["person_id"], two["person_id"])
        self.grant("verify1")
        with self.assertRaises(HTTPException) as conflict:
            api.remove_returned("first", 1, self.session)
        self.assertEqual(conflict.exception.status_code, 409)
        store.transition_document("first", "back_to_control", self.uid)
        store.transition_document("second", "back_to_verification", self.uid)
        self.denied(api.remove_returned, "second", 2)
        with self.assertRaises(HTTPException):
            api.remove_returned("second", 1, self.session)
        self.assertEqual(api.remove_returned("first", 1, self.session), {"id": "first"})
        docs = store.list_people()[0]["documents"]
        self.assertEqual([doc["id"] for doc in docs], ["second"])
        with self.assertRaises(store.RegistryConflict):
            store.save_document("first", "test.pdf", [], [], mode=1, correction=True)
        self.grant("verify")
        api.remove_returned("second", 2, self.session)
        self.assertEqual(store.list_people(), [])
        with store.connection() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM workflow_events").fetchone()[0], 0)
        create("replacement", 1, "001")
