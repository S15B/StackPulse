import unittest

import core
from analytics import breakdown


class LanguageTests(unittest.TestCase):
    def test_network_admin(self):
        names = core.skills(
            "Настройка локальных вычислительных сетей, ЛВС. Резервное копирование. Поддержка пользователей. DHCP, DNS."
        )
        self.assertEqual(
            set(names),
            {
                "Локальные сети",
                "Резервное копирование",
                "Поддержка пользователей",
                "DHCP",
                "DNS",
            },
        )

    def test_technology_spelling(self):
        self.assertEqual(
            set(
                core.skills(
                    "Постгрес, PostgreSQL, MS SQL Server, виндовс, Линукс, АД врача, Node.js, .NET"
                )
            ),
            {"PostgreSQL", "MS SQL Server", "Windows", "Linux", "Node.js", ".NET"},
        )

    def test_no_invention(self):
        for text in [
            "Согласно должностной инструкции. Ответственность",
            "Работа с информацией, опыт работы с ПК",
            "работа по ТК РФ, отпуск, ДМС",
            "Системный администратор",
        ]:
            self.assertEqual(core.skills(text), [])

    def test_mixed(self):
        r = core.analyze(
            {
                "title": "Администратор",
                "text": "Обязательно знание DNS, резервное копирование; желательно знание PowerShell. Опыт работы с Linux не требуется.",
            }
        )
        self.assertEqual(
            set(r["skills"]), {"DNS", "Резервное копирование", "PowerShell"}
        )
        self.assertNotIn("Linux", r["skills"])

    def test_titles(self):
        for title, role in [
            ("Администратор баз данных", "Администратор БД"),
            ("Разработчик Android", "Мобильная разработка"),
            ("Специалист по работе с нейросетями", "Специалист по применению ИИ"),
            ("Технический писатель", "Технический писатель"),
            ("Программист станков с ЧПУ", "Программист ЧПУ"),
            ("Системный аналитик", "Системный аналитик"),
            ("Full-stack developer", "Fullstack"),
            ("Сетевой инженер", "Сетевой инженер"),
        ]:
            with self.subTest(title=title):
                self.assertEqual(core.classify({"title": title, "text": ""}), role)

    def test_department(self):
        r = {
            "title": "Системный администратор отдела развития систем искусственного интеллекта",
            "text": "Работа с серверами",
        }
        self.assertEqual(core.classify(r), "Системный администратор")
        self.assertNotIn("Машинное обучение", core.analyze(r)["skills"])

    def test_floor(self):
        rows = [
            {"low": n, "role": "QA", "skills": [], "title": "QA", "region": ""}
            for n in [0, 50000, 70000, 90000, 110000]
        ]
        m = breakdown(rows)
        self.assertEqual((m["median"], m["paid"]), (80000, 4))

    def test_salary_range(self):
        def summarize(*offers):
            rows = [
                {
                    "low": low,
                    "high": high,
                    "role": role,
                    "skills": [],
                    "title": "",
                    "region": "",
                }
                for low, high, role in offers
            ]
            m = breakdown(rows, role="QA")
            return m["low"], m["high"], m["median"]

        self.assertEqual(
            summarize(
                (40000, 70000, "QA"),
                (60000, 60000, "QA"),
                (0, 90000, "QA"),
                (0, 0, "QA"),
                (1000, 200000, "ML"),
            ),
            (40000, 90000, 50000),
        )
        self.assertEqual(summarize((0, 50000, "QA")), (None, 50000, None))
        self.assertEqual(summarize((70000, 0, "QA")), (70000, None, 70000))
        self.assertEqual(summarize(), (None, None, None))

    def test_missing(self):
        rows = [
            {"low": 0, "role": "QA", "skills": tags, "title": "QA", "region": ""}
            for tags in [[], ["Git"]]
        ]
        m = breakdown(rows, skill="__empty__")
        self.assertEqual(m["feed"], rows[:1])
        self.assertIsNone(m["median"])

    def test_evidence(self):
        e = core.extract("Администратор", "Настройка локальных сетей и бэкапы")
        self.assertEqual(e["Локальные сети"]["phrase"], "локальных сетей")
        self.assertEqual(e["Резервное копирование"]["source"], "Описание")

    def test_catalog_examples(self):
        from service import vocabulary

        self.assertIn("Flask", vocabulary()["technologies"])
        self.assertEqual(
            core.skills("Flask, asyncio и SQLAlchemy."),
            ["Flask", "SQLAlchemy", "asyncio"],
        )

    def test_curated_lexicon(self):
        from service import vocabulary

        catalog = vocabulary()
        before = set(catalog["technologies"] + catalog["practices"])
        self.assertEqual(
            set(
                core.skills(
                    "Настройка Asterisk и групповых политик, GPO, Helm и КвантКомпилятор123"
                )
            ),
            {"Asterisk", "GPO", "Helm"},
        )
        self.assertEqual(vocabulary(), catalog)
        self.assertNotIn("КвантКомпилятор123", before)
