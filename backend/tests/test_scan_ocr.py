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
