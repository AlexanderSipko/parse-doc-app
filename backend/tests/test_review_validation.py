import unittest

from app.registry_validation import REQUIRED_FIELDS, invalid_mask_keys, process_payload, valid_account


class ReviewValidationTests(unittest.TestCase):
    def test_incoming_registration(self):
        from app.letters import letter_filename
        self.assertEqual(invalid_mask_keys(dict(incoming_number="00-А/23", incoming_date="2024-02-29")), [])
        self.assertEqual(set(invalid_mask_keys(dict(incoming_number="00 23", incoming_date="9999-12-31"))),
                         {"incoming_number", "incoming_date"})
        old = {"fields": [dict(key="incoming_number", value="00-23")]}
        self.assertEqual(letter_filename(old, set()), "00-23.docx")

    def test_form_contract(self):
        self.assertEqual(len(set(REQUIRED_FIELDS)), 27)
        payload = process_payload({
            "fields": [{"key": key} for key in (*REQUIRED_FIELDS, "client_inn", "resolution_title", "birth_year", "birth_date")],
            "accounts": [{"fields": [{"key": "account_number"}, {"key": "bik"}]}],
        })
        self.assertEqual(len(payload["fields"]), 29)
        self.assertEqual(payload["accounts"][0]["fields"], [{"key": "account_number"}])

    def test_account_fields(self):
        number = dict(key="account_number", value="40817810000000000001", verified=True)
        self.assertTrue(valid_account([number]))
        self.assertTrue(valid_account([dict(number, value="40702810000000000001")]))
        self.assertFalse(valid_account([dict(number, verified=False)]))
        self.assertFalse(valid_account([number, dict(key="bik", value="012345678", verified=True)]))

    def test_debtor_formats(self):
        for inn in ("1234567890", "0123456789"):
            self.assertEqual(invalid_mask_keys({"client_inn": inn, "birth_date": ""}), [])
        self.assertEqual(invalid_mask_keys({"birth_date": "2024-02-29"}), [])
        self.assertEqual(invalid_mask_keys({"birth_date": "2023-02-29"}), ["birth_date"])
        self.assertEqual(invalid_mask_keys({"client_inn": "12345678901"}), ["client_inn"])
