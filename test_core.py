import unittest

from pydantic import ValidationError

from core import classify, normalize, skills
from service import Start, demo


class Tests(unittest.TestCase):
    def test_model(self):
        self.assertEqual(
            classify(
                {
                    "title": "Программист Python",
                    "text": "Разработка backend сервисов на Python и PostgreSQL",
                }
            ),
            "Backend",
        )

    def test_general_developer(self):
        role = classify(
            {
                "title": "Программист Python",
                "text": "Разработка сервисов на Python и PostgreSQL",
            }
        )
        self.assertIn(role, {"Backend", "Разработка"})

    def test_replay(self):
        self.assertGreater(len(demo), 500)
        self.assertEqual(len({r["id"] for r in demo}), len(demo))
        self.assertTrue(
            all(
                set(r)
                == {"id", "title", "text", "region", "date", "low", "high", "url"}
                for r in demo
            )
        )
        self.assertEqual([r["date"] for r in demo], sorted(r["date"] for r in demo))

    def test_limits(self):
        for params in ({"rate": 0}, {"cycles": 21}, {"mode": "unknown"}):
            with self.assertRaises(ValidationError):
                Start(**params)

    def test_specialties(self):
        for title, role in [
            ("Программист 1С", "Разработчик 1С"),
            ("ML Engineer", "ML-инженер"),
            ("Data Engineer", "Инженер данных"),
            ("Инженер по тестированию", "QA-инженер"),
        ]:
            with self.subTest(title=title):
                self.assertEqual(classify({"title": title, "text": ""}), role)

    def test_context(self):
        from core import analyze

        result = analyze(
            {
                "title": "Backend",
                "text": "Обязательно Python и SQL. Docker будет плюсом. Желательно знание Kafka. Работа с Git.",
            }
        )
        self.assertEqual(
            set(result["skills"]), {"Git", "Python", "SQL", "Docker", "Kafka"}
        )
        self.assertIn("Git", result["skills"])

    def test_tokens(self):
        self.assertEqual(
            set(skills("JavaScript, Postgres и Питон, C++ и C#. GitHub.")),
            {"JavaScript", "PostgreSQL", "Python", "C++", "C#", "GitHub"},
        )

    def test_alias(self):
        self.assertEqual(skills("K8s, Kubernetes"), ["Kubernetes"])

    def test_live(self):
        item = normalize(
            {
                "id": "12",
                "job-name": "QA",
                "duty": "<p>SQL</p>",
                "requirement": {"qualification": "Git"},
                "contact_person": "Иван",
            }
        )
        self.assertIn("Git", item["text"])
        self.assertNotIn("Иван", str(item))
        self.assertNotIn("<p>", item["text"])

    def test_scoped_skills(self):
        from analytics import breakdown

        rows = [
            {
                "role": "ML",
                "skills": ["Python"],
                "title": "Инженер",
                "region": "Москва",
                "low": 100000,
            },
            {
                "role": "ML",
                "skills": [],
                "title": "Аналитик",
                "region": "Казань",
                "low": 0,
            },
            {
                "role": "1С",
                "skills": ["SQL", "1С"],
                "title": "Стажёр",
                "region": "Москва",
                "low": 30000,
            },
        ]
        group = breakdown(rows, "ML", "Python", "москва")
        self.assertEqual(group["count"], 2)
        self.assertEqual(group["known"], 1)
        self.assertEqual(group["top"], [("Python", 1)])
        self.assertEqual(group["median"], 100000)
        self.assertEqual(group["feed"], rows[:1])
        self.assertEqual(breakdown(rows, "1С", "Python")["matches"], 0)

    def test_live_updates(self):
        from service import changes_for

        raw = {"vacancy": {"id": "a", "job-name": "Разработчик", "salary_min": 100000}}
        rows, bad = changes_for([raw, raw, {}], {})
        self.assertEqual(bad, 1)
        self.assertEqual(len(rows), 1)
        seen = {"a": rows["a"][1]}
        self.assertFalse(changes_for([raw], seen)[0])
        raw["vacancy"]["salary_min"] = 120000
        self.assertEqual(changes_for([raw], seen)[0]["a"][0]["low"], 120000)

    def test_no_invented_requirements(self):
        from core import analyze

        r = analyze(
            {
                "title": "Администратор Linux",
                "text": "Работа с PostgreSQL. Git не обязателен.",
            }
        )
        self.assertEqual(r["skills"], ["Git", "Linux", "PostgreSQL"])
