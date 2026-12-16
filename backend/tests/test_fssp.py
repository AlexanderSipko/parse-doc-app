"""Run with python -m unittest discover -s tests from backend/."""
import unittest

from app.field_parser import DocumentParser
from app.parse_context import DocumentContext


def parse(*texts):
    pages = []
    for page, text in enumerate(texts, 1):
        words = [
            {"text": word, "bbox": {"x": index / 100, "y": 0, "width": .01, "height": .01}}
            for index, word in enumerate(text.split())
        ]
        pages.append({"page": page, "words": words})
    fields, accounts = DocumentParser().parse(DocumentContext(pages))
    return {f["key"]: f for f in fields}, [
        {f["key"]: f for f in account["fields"]} for account in accounts
    ]


class FsspTests(unittest.TestCase):
    def test_osp_code(self):
        for label in ("ВКСП", "ВКПС"):
            fields, _ = parse(f"Судебный пристав Тестовый ОСП (Код по {label}: 01234)")
            self.assertEqual(fields["osp_code"]["value"], "01234")
            self.assertTrue(fields["osp_code"]["regions"])
        fields, _ = parse("Код по ВКСП: 123456")
        self.assertIsNone(fields["osp_code"]["value"])

    def test_roles_and_regions(self):
        fields, _ = parse(
            "Получатель: Петров Пётр Петрович Судебный пристав-исполнитель Тестовый ОСП (код 123), "
            "Сидоров Семён Игоревич в отношении должника (тип должника: физическое лицо):",
            "ИВАНОВА-СМОЛИНА АННА ИГОРЕВНА, 02.05.1985 г.р., ИНН 1234 5678 9012, "
            "в пользу взыскателя: ООО «Пример», ИНН 111111111111",
        )
        self.assertEqual(fields["debtor"]["value"], "ИВАНОВА-СМОЛИНА АННА ИГОРЕВНА")
        self.assertEqual(fields["debtor"]["regions"][0]["page"], 2)
        self.assertAlmostEqual(fields["debtor"]["regions"][0]["bbox"]["width"], .03)
        self.assertEqual(fields["client_inn"]["value"], "123456789012")
        self.assertEqual(fields["birth_date"]["value"], "02.05.1985")
        self.assertEqual(fields["birth_year"]["value"], "1985")
        self.assertEqual(fields["recipient"]["value"], "ООО «Пример»")
        self.assertEqual(fields["osp_name"]["value"], "Тестовый ОСП")

    def test_year_only(self):
        for label in ("Должник:", "Должники:", "Сведения о должнике:", "Должник"):
            fields, _ = parse(label + " Иванов Иван Иванович, год рождения: 1987, взыскатель: "
                              "Петров Илья Петрович, ИНН 111111111111")
            self.assertEqual(fields["debtor"]["value"], "Иванов Иван Иванович")
            self.assertEqual(fields["birth_year"]["value"], "1987")
            self.assertIsNone(fields["birth_date"]["value"])
            self.assertIsNone(fields["client_inn"]["value"])

    def test_missing_roles(self):
        fields, _ = parse("Получатель: Иванов Иван Иванович, ИНН 111111111111 УСТАНОВИЛ: "
                          "должник: Сидоров Иван Иванович, дата рождения: 20.03.1990")
        for key in ("debtor", "recipient", "client_inn", "birth_date", "birth_year"):
            self.assertIsNone(fields[key]["value"])

    def test_header(self):
        fields, _ = parse("or 01.02.2025 № 77001/25/12345 Постановление о наложении ареста 01.02.2025 "
                          "исполнительного производства от 12.03.2024 № 123 / 24 / 77001 – ИП от 11.01.2019, "
                          "предмет исполнения: Административный штраф в размере: 300 р. "
                          "в отношении должника: Иванов А. В. УСТАНОВИЛ: "
                          "сумма задолженности, подлежащая взысканию с должника, составляет 500,00 руб.")
        self.assertEqual(fields["document_number"]["value"], "77001/25/12345")
        self.assertEqual(fields["date"]["value"], "01.02.2025")
        self.assertEqual(fields["proceeding_date"]["value"], "12.03.2024")
        self.assertEqual(fields["resolution_title"]["value"], "Постановление о наложении ареста")
        self.assertEqual(fields["enforcement_subject"]["value"], "Административный штраф")
        self.assertIsNone(fields["amount"]["value"])
        self.assertEqual(fields["debtor"]["value"], "Иванов А. В.")

    def test_header_with_joined_date(self):
        for line in ("от15.03.2024 № 00001/24/1234567", "от15.03.2024№00001/24/1234567",
                     "oт15.03.2024 № 00001 / 24 / 1234567"):
            with self.subTest(line=line):
                fields, _ = parse("Тестовый ОСП " + line + " Тел. +7(495)000-00-00")
                self.assertEqual(fields["date"]["value"], "15.03.2024")
                self.assertEqual(fields["document_number"]["value"], "00001/24/1234567")
                self.assertEqual(fields["document_number"]["regions"][0]["page"], 1)
        fields, _ = parse("от15.03.2024 № 12345/24/00001-ИП")
        self.assertIsNone(fields["document_number"]["value"])

    def test_no_date_from_proceeding(self):
        fields, _ = parse("исполнительного производства № 123/24/77001-ИП от 12.03.2024")
        self.assertIsNone(fields["date"]["value"])
        self.assertIsNone(fields["document_number"]["value"])

    def test_accounts(self):
        fields, accounts = parse(
            "Имущество должника: Банковские счета: 40817 810 000000000001, БИК 123456789, сумма 100 р. "
            "40820810000000000002, валюта по ОКВ 810, сумма 200 р. "
            "счет 40702810000000000003, сумма 300 р. УИН 40817810000000000004, БИК 000000001 "
            "счет получателя 40817810000000000005, сумма 400 р.",
            "40817810000000000006, БИК 123456789 счета должника 40817810000000000001 ПОСТАНОВИЛ:",
        )
        self.assertEqual(len(accounts), 3)
        self.assertEqual(accounts[0]["account_number"]["value"], "40817810000000000001")
        self.assertEqual(fields["amount"]["value"], "100 р.")
        self.assertNotIn("amount", accounts[1])
        self.assertIsNone(accounts[1]["bik"]["value"])

    def test_birth_date_adjacent_lines(self):
        for first, second in (
            ("Дата рождения: 02.05.1985", "Должник: Иванов Иван Иванович"),
            ("Должник: 02.05.1985 г.р.", "ФИО: Иванов Иван Иванович"),
            ("Должник: 02.05.1985", "Иванов Иван Иванович"),
            ("Должник: Иванов Иван Иванович", "02.05.1985 место рождения Тула"),
            ("Должник: Иванов Иван Иванович, дата рождения:", "02. 05. 1985"),
            ("Должник: Иванов Иван Иванович", "Дата рождения должника: 02.05.1985"),
        ):
            with self.subTest(first=first):
                words = [{"text": token, "bbox": {"x": i / 10, "y": y, "width": .05, "height": .02}}
                         for y, line in ((.1, first), (.13, second)) for i, token in enumerate(line.split())]
                fields, _ = DocumentParser().parse(DocumentContext([{"page": 1, "words": words}]))
                result = {f["key"]: f for f in fields}
                self.assertEqual(result["debtor"]["value"], "Иванов Иван Иванович")
                self.assertEqual(result["birth_date"]["value"], "02.05.1985")
                self.assertEqual(result["birth_year"]["value"], "1985")
                self.assertEqual(result["birth_date"]["regions"][0]["bbox"]["y"], .1 if "1985" in first else .13)

    def test_nearby_dates_are_not_birthdays(self):
        for text in (
            "от 01.02.2025 № 77001/25/12345 Должник: Иванов Иван Иванович",
            "Взыскатель: Петров Пётр Петрович, дата рождения: 12.12.1980 Должник: Иванов Иван Иванович",
            "Должник: Иванов Иван Иванович 12.03.2024 № 123/24/77001-ИП",
            "Должник: Иванов Иван Иванович, взыскатель: Петров Пётр Петрович 12.12.1980 г.р.",
            "Дата рождения: 31.02.1980 Должник: Иванов Иван Иванович",
        ):
            with self.subTest(text=text):
                self.assertIsNone(parse(text)[0]["birth_date"]["value"])

    def test_unlabelled_birthday(self):
        fields, _ = parse("Должник: Иванов Иван Иванович, 02.05.1985, место рождения Тула")
        self.assertEqual(fields["birth_date"]["value"], "02.05.1985")
        self.assertIsNone(fields["date"]["value"])
        fields, _ = parse("Должник: Иванов Иван Иванович, дата рождения: 31.02.2000")
        self.assertIsNone(fields["birth_date"]["value"])

    def test_kopecks(self):
        fields, accounts = parse("Сумма взыскания: 1 000 руб. 07 коп. Имущество должника: Счет 40817810000000000001, сумма 500 р. 3 к. ПОСТАНОВИЛ:")
        self.assertEqual(fields["amount"]["value"], "500,03 руб.")

    def test_explicit_account_with_unusual_prefix(self):
        _, accounts = parse("Имущество должника: банковские счета: 40702 810 000000000003, "
                            "валюта по ОКВ 810, БИК 012345678, сумма 250 р. "
                            "счет банка получателя 40102810000000000001 ПОСТАНОВИЛ:")
        self.assertEqual([a["account_number"]["value"] for a in accounts], ["40702810000000000003"])

    def test_company_debtor(self):
        fields, _ = parse('в отношении должника (тип должника: юридическое лицо): ООО "ОБРАЗЕЦ", ИНН 0000000012, КПП 000001001')
        self.assertEqual(fields["debtor"]["value"], 'ООО "ОБРАЗЕЦ"')
        self.assertEqual(fields["client_inn"]["value"], "0000000012")
        self.assertIsNone(fields["birth_date"]["value"])

    def test_extended_debtor_names(self):
        for name, tail in [
            ("Алиев Рашид Мамед оглы", "ИНН 123456789012"),
            ("Абдуллаева Лейла Рашид кызы", "СНИЛС 123"),
            ("АХМЕДОВ АЗИЗ АНВАР УГЛИ", "ДАТА РОЖДЕНИЯ 12.03.1980"),
            ("Асанов Бакыт Мурат уулу", "Паспорт 123"),
            ("Алиев Рашид Мамед заде", "01.02.1980"),
            ("Иванова-Петрова Анна Мария Игоревна", "Адрес должника: Тула"),
            ("Петров Иван", "АДРЕС: ТУЛА"),
            ("Ли Анна Мария Елена Вера Игоревна", "в пользу взыскателя: ООО «Пример»"),
        ]:
            with self.subTest(name=name):
                fields, _ = parse(f"Должник: {name} {tail}")
                field = fields["debtor"]
                self.assertEqual(field["value"], name)
                self.assertAlmostEqual(field["regions"][0]["bbox"]["width"], len(name.split()) / 100)

    def test_long_name_and_unlabelled_birth(self):
        fields, _ = parse("Должник: Алиев Рашид Мамед оглы, 12.03.1980")
        self.assertEqual(fields["birth_date"]["value"], "12.03.1980")
        fields, _ = parse("Должник: Ли Анна Мария Елена Вера Дарья Игоревна, ИНН 123456789012")
        self.assertIsNone(fields["debtor"]["value"])

    def test_subject_catalogue(self):
        from app.subjects import SUBJECTS
        self.assertEqual(len(set(SUBJECTS)), 27)
        for subject in SUBJECTS:
            with self.subTest(subject=subject):
                fields, _ = parse("Предмет исполнения: " + subject.upper() + " в размере 100 руб.")
                field = fields["enforcement_subject"]
                self.assertEqual(field["value"], subject)
                self.assertTrue(field["regions"])

    def test_subject_boundaries(self):
        for text, expected in [
            ("Штраф таможенного органа по НК РФ в размере 300 р.", "Штраф таможенного органа по НК РФ"),
            ("Штраф ГИБДД; Задолженность по алиментам", None),
            ("Задолженность по неизвестному договору", None),
            ("УСТАНОВИЛ: Штраф ГИБДД", None),
        ]:
            fields, _ = parse(text)
            self.assertEqual(fields["enforcement_subject"]["value"], expected)

    def test_department_address_stops_before_bailiff(self):
        address = "000001, г. Москва, ул. Примерная, д.5Б, с.8"
        fields, _ = parse(f"Судебный пристав-исполнитель Тестовый ОСП (Код по ВКСП: 00001), адрес подразделения: {address}, "
                          "Иванов Иван Иванович, рассмотрев материалы исполнительного производства "
                          "в отношении должника: ООО «Пример», адрес должника: другой адрес")
        self.assertEqual(fields["osp_address"]["value"], address)
        self.assertTrue(fields["osp_address"]["regions"])
        fields, _ = parse("Должник: ООО «Пример», адрес должника: г. Москва")
        self.assertIsNone(fields["osp_address"]["value"])

    def test_officer_details_only(self):
        heading = "Главное управление Тестовый ОСП ул. Первая, 2 "
        fields, _ = parse(heading)
        self.assertIsNone(fields["osp_name"]["value"])
        self.assertIsNone(fields["osp_address"]["value"])
        fields, _ = parse(heading, "Судебный пристав Другой ОСП по г. Москве (Код 123), адрес подразделения: ул. Новая, 1;")
        self.assertEqual(fields["osp_name"]["value"], "Другой ОСП по г. Москве")
        self.assertEqual(fields["osp_name"]["regions"][0]["page"], 2)
        self.assertEqual(fields["osp_address"]["value"], "ул. Новая, 1")

    def test_sd_dates(self):
        fields, _ = parse("01.01.2020 от 15.03.2024 № 123/24/00001-СД от 12.01.2000")
        self.assertIsNone(fields["date"]["value"])
        self.assertIsNone(fields["document_number"]["value"])
        self.assertEqual(fields["proceeding_number"]["value"], "123/24/00001-СД")
        self.assertEqual(fields["proceeding_date"]["value"], "15.03.2024")
        for suffix in ("СД", "ИП"):
            fields, _ = parse(f"Материалы производства № 123/24/00001-{suffix} от 12.01.2000")
            self.assertIsNone(fields["proceeding_date"]["value"])

    def test_property_boundaries_and_first_amount(self):
        outside = "Счет 40817810000000000000, сумма 99 руб."
        for source in (outside, outside + " ПОСТАНОВИЛ:", "Имущество должника " + outside):
            self.assertEqual(parse(source)[1], [])
        fields, accounts = parse(outside + " Имущества должника: 40817810000000000001,",
            "сумма 10 руб. 40817810000000000002, сумма 10 руб. ПОСТАНОВИЛ: " + outside)
        self.assertEqual(len(accounts), 2)
        self.assertEqual(fields["amount"]["value"], "10 руб.")
        self.assertEqual(fields["amount"]["regions"][0]["page"], 2)
