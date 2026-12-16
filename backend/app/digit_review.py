"""Flag conflicting readings of the same printed number without guessing a digit."""
import re
from collections import defaultdict


def needs_digit_review(words, threshold):
    for word in words:
        text = word.get("text", "")
        if word["confidence"] * 100 >= threshold or not re.search("[68]", text):
            continue
        if sum(char.isdigit() for char in text) >= 3:
            return True
    return False


def overlap(a, b):
    width = min(a["x"] + a["width"], b["x"] + b["width"]) - max(a["x"], b["x"])
    height = min(a["y"] + a["height"], b["y"] + b["height"]) - max(a["y"], b["y"])
    area = max(a["width"] * a["height"], b["width"] * b["height"])
    return max(0, width) * max(0, height) / area if area else 0


def flag_conflicts(selected, alternative):
    # Both attempts use coordinates relative to the original page, even after deskew.
    candidates = defaultdict(list)
    for word in alternative:
        text = word.get("text", "")
        if re.search("[68]", text):
            candidates[re.sub("[68]", "#", text)].append(word)
    count = 0
    for word in selected:
        text = word.get("text", "")
        if not re.search("[68]", text):
            continue
        for other in candidates.get(re.sub("[68]", "#", text), ()):
            if other["text"] == text or overlap(word["bbox"], other["bbox"]) < .65:
                continue
            positions = [i for i, (a, b) in enumerate(zip(text, other["text"])) if {a, b} == {"6", "8"}]
            if positions:
                word["digit_conflict"] = {"text": text, "alternative": other["text"], "positions": positions}
                count += 1
                break
    return count
