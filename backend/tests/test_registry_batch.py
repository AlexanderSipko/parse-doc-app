import tempfile
import unittest
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

from fastapi import HTTPException
from openpyxl import load_workbook

from app import registry_store as store
from app.registry_api import workbook_response


class RegistryBatchTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        db = patch.object(store, 'REGISTRY_DB', Path(directory.name) / 'test.sqlite')
        db.start()
        self.addCleanup(db.stop)
        for key, inn in [('a', '111111111111'), ('b', '111111111111'), ('c', '222222222222')]:
            data = {'client_full_name': 'Тестов Иван Игоревич', 'client_inn': inn,
                    'resolution_number': '101', 'proceeding_number': '20/25/001-ИП'}
            fields = [dict(key=k, label=k, value=v) for k, v in data.items()]
            accounts = [{'fields': [dict(key='account_number', value='40817810000000000001'),
                                    dict(key='bik', value='012345678')]}]
            if key == 'b':
                accounts[0].update(closed=True, closed_date='2026-08-05')
            store.save_document(key, 'same.pdf', fields, accounts, actor_id=1)

    def test_identity_and_rollback(self):
        self.assertEqual(sorted(len(p['documents']) for p in store.list_people()), [1, 2])
        store.transition_document('b', 'enter', 2)
        with self.assertRaises(store.RegistryConflict):
            store.transition_batch(['a', 'b'], 'enter', 2)
        with store.connection() as db:
            self.assertEqual(db.execute("SELECT status FROM documents WHERE id='a'").fetchone()[0], 'verified')
            self.assertEqual(db.execute("SELECT count(*) FROM workflow_events WHERE action='enter'").fetchone()[0], 1)

    def test_export_and_print(self):
        store.transition_batch(['a', 'b'], 'enter', 2)
        store.transition_batch(['a', 'b'], 'check', 3)
        with self.assertRaises(HTTPException):
            workbook_response('letters', {'a', 'c'})
        book = load_workbook(BytesIO(workbook_response('letters', {'b'}).body))
        self.assertEqual(book.sheetnames, ['Документы', 'Счета'])
        self.assertEqual(book.active.max_row, 2)
        self.assertEqual(book.active[2][-1].value, 'b')
        self.assertEqual(book['Счета']['A2'].value, 'b')
        self.assertEqual(book['Счета'].max_column, 6)
        self.assertEqual(book['Счета']['E2'].value, 'Да')
        self.assertEqual(book['Счета']['F2'].value, '05.08.2026')
        self.assertEqual(book['Счета']['D2'].value, '40817810000000000001')
        self.assertFalse(store.list_people('history'))
        store.transition_batch(['a', 'b'], 'print', 4)
        self.assertEqual(len(store.list_people('history')[0]['documents']), 2)
        store.transition_batch(['a', 'b'], 'back_to_print', 4)
        self.assertFalse(store.list_people('history'))
