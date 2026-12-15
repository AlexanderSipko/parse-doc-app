"""Shared subdivision directory. The caller owns the SQLite transaction."""

import csv
import io
import re

COLUMNS = ("osp_code", "osp_name", "osp_address")
MAX_BYTES = 5 * 1024 * 1024


class DirectoryConflict(Exception):
    pass


def lookup(db, code):
    row = db.execute("SELECT * FROM osp_directory WHERE code=?", (code,)).fetchone()
    return dict(row) if row else None


def normalize(code, name, address):
    name = " ".join(name.split())
    address = re.sub(r"\s*,\s*", ", ", " ".join(address.split())).strip()
    if not re.fullmatch("[0-9]{5}", code):
        raise ValueError("Код ВКСП должен содержать 5 цифр")
    for value in (name, address):
        if not value or len(value) > 1024 or value[0] in "=+-@" or "\x00" in value:
            raise ValueError("Проверьте название и адрес ОСП")
    return code, name, address


def put(db, values, *, confirmed_revision=None, admin_import=False):
    code, name, address = values
    old = lookup(db, code)
    if not old:
        db.execute("INSERT INTO osp_directory VALUES (?, ?, ?, 1)", values)
        return "added"
    if (name, address) == (old["name"], old["address"]):
        return "unchanged"
    if not admin_import and confirmed_revision != old["revision"]:
        raise DirectoryConflict("Реквизиты ОСП изменились. Выберите ОСП заново через «Из справочника» и повторите сверку.")
    db.execute("UPDATE osp_directory SET name=?, address=?, revision=revision+1 WHERE code=?",
               (name, address, code))
    return "updated"


def export_csv(db):
    output = io.StringIO()
    writer = csv.writer(output, delimiter=";")
    writer.writerow(COLUMNS)
    writer.writerows(db.execute("SELECT code, name, address FROM osp_directory ORDER BY code"))
    return output.getvalue().encode("utf-8-sig")


def parse_csv(data):
    try:
        text = data.decode("utf-8-sig")
        reader = csv.reader(io.StringIO(text, newline=""),
                            delimiter=";" if ";" in text.partition("\n")[0] else ",", strict=True)
        if next(reader, []) != list(COLUMNS):
            raise ValueError("Ожидаются столбцы " + ";".join(COLUMNS))
        entries = {}
        for row in reader:
            if not row:
                continue
            if len(row) != 3:
                raise ValueError(f"Строка {reader.line_num} должна содержать три поля")
            code = row[0].strip()
            if code in entries:
                raise ValueError(f"Строка {reader.line_num} повторяет код {code}")
            try:
                entries[code] = normalize(code, *row[1:])
            except ValueError as exc:
                raise ValueError(f"Строка {reader.line_num}. {exc}") from exc
        if not entries:
            raise ValueError("Нет записей для загрузки")
        return entries.values()
    except (UnicodeError, csv.Error) as exc:
        raise ValueError("Проверьте формат CSV и кодировку UTF-8") from exc


def search(db, query, offset, limit=20):
    # SQLite lower() is ASCII-only by default. Fold Russian names in Python.
    def fold(text):
        return text.casefold().replace("ё", "е")

    words = fold(query).split()
    db.create_function("osp_matches", 2, lambda code, name: all(
        word in code or word in fold(name) for word in words
    ))
    rows = db.execute("""
        SELECT * FROM osp_directory
        WHERE osp_matches(code, name)
        ORDER BY code LIMIT ? OFFSET ?
    """, (limit + 1, offset)).fetchall()
    return {"items": [dict(row) for row in rows[:limit]], "more": len(rows) > limit}
