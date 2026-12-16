import unittest
from io import BytesIO
from unittest.mock import patch

from PIL import Image
from pydantic import ValidationError

from app.ocr_settings import OcrSettings
from app.pipeline import process_document
from app.scan_ocr import recognize, prepare, word_box
import numpy as np


class ScanTests(unittest.TestCase):
    def test_limits(self):
        for config in [dict(profile="gpu"), dict(threshold=101), dict(enlargement=5)]:
            with self.assertRaises(ValidationError):
                OcrSettings(**config)

    def test_retry_selection(self):
        image = Image.new("L", (200, 300), 255)
        low, high = [{"confidence": .2}], [{"confidence": .96}]
        with patch("app.scan_ocr.run_tesseract", side_effect=[low, high]):
            words, info = recognize(image, OcrSettings())
            self.assertEqual(words, high)
            self.assertEqual(info["selected_attempt"], 2)
            self.assertTrue(info["attempts"][1]["binary"])
        with patch("app.scan_ocr.run_tesseract", side_effect=[high, TimeoutError("timeout")]):
            words, info = recognize(image, OcrSettings(profile="maximum"))
            self.assertEqual(words, high)
            self.assertIn("error", info["attempts"][1])

    def test_original_coordinates_after_rotation(self):
        with patch("app.scan_ocr.skew_angle", return_value=4):
            img, inverse, _ = prepare(np.zeros((200, 100), dtype=np.uint8), OcrSettings(), "enhanced")
        h, w = img.shape
        box = word_box(inverse, w/2-5, h/2-5, 10, 10)
        self.assertAlmostEqual(box["x"] + box["width"]/2, .5, places=5)
        self.assertAlmostEqual(box["y"] + box["height"]/2, .5, places=5)

    def test_split_png_and_no_retry(self):
        data = BytesIO()
        Image.new("RGB", (240, 150), "white").save(data, format="PNG")
        with patch("app.scan_ocr.run_tesseract", return_value=[]) as run:
            result = process_document("test.png", ".png", data.getvalue(), 2,
                                      {1: {"split": "vertical"}}, OcrSettings(retry=False))
        self.assertEqual(result["status"], "processed", result.get("error"))
        self.assertEqual(run.call_count, 2)
        self.assertEqual(result["pages"][0]["width"], 120)
        self.assertFalse(result["ocr_settings"]["retry"])

    def test_six_eight_conflict_in_one_word_on_confident_page(self):
        from app.parse_context import DocumentContext
        from app.field_parser import DocumentParser
        def tokens(number, confidence):
            return [dict(text=text, confidence=confidence if i == 2 else .99,
                         bbox=dict(x=.1*i, y=.1, width=.09, height=.02))
                    for i, text in enumerate(["Имущество", "должника:", number, "ПОСТАНОВИЛ:"])]
        first = tokens("40817810000000000006", .5)
        second = tokens("40817810000000000008", .98)
        image = Image.new("L", (200, 300), 255)
        with patch("app.scan_ocr.run_tesseract", side_effect=[first, second]):
            words, info = recognize(image)
        self.assertEqual(info["digit_conflicts"], 1)
        self.assertEqual(info["selected_attempt"], 1)
        context = DocumentContext([{"page": 1, "words": words}])
        fields, accounts = DocumentParser().parse(context)
        number = next(f for f in accounts[0]["fields"] if f["key"] == "account_number")
        self.assertEqual(number["value"], first[2]["text"])
        warning = number["regions"][0]["digit_conflicts"][0]
        self.assertEqual(warning["positions"], [19])
        self.assertEqual(warning["alternative"], second[2]["text"])
        with patch("app.scan_ocr.run_tesseract", return_value=first) as run:
            recognize(image, OcrSettings(retry=False))
            self.assertEqual(run.call_count, 1)

    def test_different_rows_or_other_digits_are_not_equal(self):
        from app.digit_review import flag_conflicts
        box = dict(x=.1, y=.1, width=.2, height=.04)
        selected = [dict(text="683", bbox=box)]
        others = [dict(text="883", bbox=dict(box, y=.2)), dict(text="886", bbox=box)]
        self.assertEqual(flag_conflicts(selected, others), 0)

    def test_confidence_uses_only_words_of_extracted_value(self):
        from app.parse_context import DocumentContext
        from app.field_parser import DocumentParser
        words = [
            {"text": token, "confidence": score, "bbox": dict(x=i/10, y=0, width=.05, height=.02)}
            for i, (token, score) in enumerate(zip(
                "Должник: Иванов Иван Иванович, дата рождения: 12.03.1980".split(),
                [.1, .9, .8, 1, .4, .45, 0],
            ))
        ]
        def parse():
            fields, _ = DocumentParser().parse(DocumentContext([{"page": 1, "words": words}]))
            return {field["key"]: field["confidence"] for field in fields}

        scores = parse()
        self.assertEqual(scores["debtor"], .9)
        self.assertEqual(scores["birth_date"], 0)
        self.assertIsNone(scores["client_inn"])
        for word in words:
            del word["confidence"]
        self.assertIsNone(parse()["debtor"])
