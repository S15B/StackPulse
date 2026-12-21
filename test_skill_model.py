import unittest
from unittest.mock import patch

import core


class SkillsTests(unittest.TestCase):
    def test_scopes(self):
        for text, expected in [
            ("Python обязателен и SQL желателен", ["Python", "SQL"]),
            ("Python не нужен и SQL обязателен", ["SQL"]),
            ("Обязательны Python и SQL", ["Python", "SQL"]),
            ("Python и SQL не требуются", []),
            ("Без опыта работы с Python, SQL, Docker", []),
            ("Git обязателен, Python и SQL не нужны", ["Git"]),
            ("Python, C++, C#, SQL, Python", ["C#", "C++", "Python", "SQL"]),
            ("CMake и Wireshark", ["CMake", "Wireshark"]),
        ]:
            with self.subTest(text=text):
                result = core.analyze({"title": "", "text": text})
                self.assertEqual(set(result), {"role", "skills"})
                self.assertEqual(result["skills"], expected)

    def test_role_tokens(self):
        import re

        self.assertEqual(
            re.findall(core.ROLE_TOKEN, "c++ c# .net node.js ci/cd"),
            ["c++", "c#", ".net", "node.js", "ci/cd"],
        )

    def test_multilabel(self):
        from skill_model import predict_skills

        self.assertTrue(
            {"Python", "SQL"} <= set(predict_skills("", "Опыт Python и SQL"))
        )
        self.assertEqual(predict_skills("", ""), [])

    def test_predictions_do_not_change_evidence(self):
        import service

        row = {
            "title": "Программист",
            "role": "Разработка",
            "text": "Python и SQL",
            "url": "",
            "skills": ["Python"],
        }
        with patch.object(service.db, "detail", return_value=row):
            result = service.detail("demo", "1")
        self.assertNotIn("predicted_skills", result)
        self.assertEqual(result["skills"], ["Python"])
