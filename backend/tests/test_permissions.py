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

    def test_direct_company_print_then_archive(self):
        from app.registry_validation import DATE_FIELDS

        self.grant("verify1")
        values = dict.fromkeys(api.DIRECT_FIELDS, "Пример")
        values.update(dict.fromkeys(DATE_FIELDS, "2025-01-15"))
        values.update(enforcement_amount="100.00", client_inn="0123456789", client_full_name="ООО «Пример»",
                      incoming_number="001-СЭД/23", osp_address="ул. Примерная, 42")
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
        self.assertEqual(api.submit(submission, self.session)["status"], "checked")
        choice = api.TemplateChoice(key="notice")
        self.denied(api.select_template, "doc", choice)
        self.denied(api.letters, "doc")
        self.denied(api.transition, "doc", "print")
        self.grant("verify1", "print")
        from io import BytesIO
        from zipfile import ZipFile
        with ZipFile(BytesIO(api.letters("doc", self.session).body)) as letter:
            xml = letter.read("word/document.xml").decode()
            self.assertIn("001-СЭД/23", xml)
            self.assertIn("ул. Примерная, 42", xml)
            self.assertNotIn("{{", xml)
        self.assertEqual(api.people("active", self.session)[0]["documents"][0]["status"], "checked")
        api.select_template("doc", choice, self.session)
        with ZipFile(BytesIO(api.letters("doc", self.session, "notice").body)) as letter:
            self.assertIn("УВЕДОМЛЕНИЕ О СЧЕТАХ", letter.read("word/document.xml").decode())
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
            values.update(resolution_date="2025-01-15", proceeding_date="2025-01-12",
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
