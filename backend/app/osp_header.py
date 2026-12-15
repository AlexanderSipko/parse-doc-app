"""Locate the department and its postal address in the first-page letterhead."""
import re

from .fssp_context import DATE, letterhead

REGIONAL = re.compile(
    r"\b(?:(?:главное\s+)?управление\s+(?:федеральной\s+службы\s+судебных\s+приставов|ФССП)"
    r"|Г?УФССП\s+России\s+по\b)", re.I,
)
UNIT = re.compile(r"\b(?:[А-ЯЁ]*[ОO0][СC]П|отдел(?:ение)?\s+судебных\s+приставов)\b", re.I)
END = re.compile(
    rf"\b(?:от\s+)?{DATE}|\b(?:тел(?:ефон)?\b|факс|для участия|получатель|постановление|"
    r"судебный пристав|код по ВКСП)|\d{7,}/\d{3,}-\d+|https?://", re.I,
)
ADDRESS = re.compile(
    r"(?<!\w)(?:\d{6}\b|ул(?:ица)?\.?\s|пер(?:еулок)?\.?\s|проспект\s|пр-т\s|"
    r"шоссе\s|наб(?:ережная)?\.?\s|бульвар\s|г\.\s*[^,]+,)", re.I,
)
# A tracking number can appear between the two lines in OCR reading order.
BARCODE = re.compile(r"\d{7,}/\d{3,}-\d+")


# Tesseract sometimes appends the barcode bars to the last word of the unit line.
BAR_NOISE = re.compile(r"(?<!\S)[Hil1|{}!¦][Hil1|{}!¦\s]*$", re.I)


def department_header(context):
    """Return original text spans so the viewer highlights the actual header."""
    if not context.document.pages:
        return None, None
    header = letterhead(context.text.split("\n", 1)[0])
    unit = UNIT.search(header)
    if not unit or END.search(BARCODE.sub("", header[:unit.start()])):
        return None, None
    # Token offsets match DocumentContext.text. Preserve line breaks via word boxes.
    rows = []
    offset = 0
    previous_line = None
    for word in context.document.pages[0]["words"]:
        text, box = word["text"], word["bbox"]
        end = offset + len(text)
        if end > len(header) or box["y"] > .5:
            break
        center = box["y"] + box["height"] / 2
        # OCR line numbers describe the straightened page, while boxes refer to the original.
        line = word.get("line")
        new_line = (line != previous_line if line else
                    not rows or abs(rows[-1][2] - center) > .6 * box["height"])
        previous_line = line
        if not rows or new_line or box["x"] - rows[-1][3] > .10:
            rows.append([offset, end, center, 0])
        rows[-1][1] = end
        rows[-1][3] = box["x"] + box["width"]
        offset = end + 1

    for index, (start, end, _, _) in enumerate(rows):
        if not start <= unit.start() < end:
            continue
        # Keep the regional office and city, including wrapped lines above the unit.
        regional = REGIONAL.search(header, 0, unit.start())
        if regional:
            start = regional.start()
        stop = END.search(header, unit.end(), end)
        if stop:
            end = stop.start()
        inline = ADDRESS.search(header, unit.end(), end)
        # The city after «по г.» is part of the department name.
        if inline and header[unit.end():inline.start()].rstrip().lower().endswith("по"):
            inline = ADDRESS.search(header, inline.start() + 2, end)
        name_end = inline.start() if inline else end
        name_end = len(header[:name_end].rstrip(" ,;:("))
        name = []
        for left, right, *_ in rows[:index + 1]:
            left, right = max(start, left), min(name_end, right)
            if left >= right:
                continue
            # Barcode digits or OCR bars can interrupt the heading in reading order.
            barcode = BARCODE.search(header, left, right)
            if barcode:
                right = barcode.start()
            noise = BAR_NOISE.search(header, left, right)
            if noise and len(noise[0].strip()) >= 3:
                right = noise.start()
            if header[left:right].strip():
                name.append((left, right))
        if inline:
            return name, (inline.start(), end)
        if stop and not BARCODE.match(header, stop.start()):
            return name, None
        for left, right, *_ in rows[index + 1:index + 4]:
            if BARCODE.fullmatch(header[left:right]):
                continue
            stop = END.search(header, left, right)
            if stop:
                right = stop.start()
            if ADDRESS.search(header, left, right):
                return name, (left, right)
            break
        return name, None
    return None, None
