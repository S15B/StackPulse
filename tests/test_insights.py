import csv
import unittest
from unittest.mock import patch

import analytics
import service


class Insights(unittest.TestCase):
    def setUp(self):
        self.row = {
            "title": "=1+1",
            "region": "Москва",
            "role": "QA",
            "low": 0,
            "high": 0,
            "skills": ["Python", "SQL", "Git", "Python"],
            "date": "",
        }

    def test_pairs_by_vacancy(self):
        rows = [
            self.row,
            dict(self.row, role="Вне ИТ"),
            dict(self.row, skills=["SQL", "Python"]),
        ]
        pairs = analytics.breakdown(rows)["pairs"]
        self.assertEqual(pairs[0], ("Python", "SQL", 2))
        self.assertEqual(len(pairs), 3)

    def test_export_all_filtered_pages(self):
        rows = [self.row] * 14 + [
            dict(self.row, region="Тула"),
            dict(self.row, skills=[]),
        ]
        with patch.object(service.db, "listings", return_value=rows):
            result = service.export("saved", "QA", "SQL", "моск")
        data = list(
            csv.reader(result.body.decode("utf-8-sig").splitlines(), delimiter=";")
        )
        self.assertEqual(len(data), 15)
        self.assertIn("'=1+1", data[1])

    def test_previous_run(self):
        with patch.object(service.db, "listings", return_value=[self.row]):
            self.assertEqual(service.market("old", 1)["total"], 1)

    def test_market_filters_legacy_results(self):
        rows = [
            self.row,
            dict(
                self.row,
                title="Врач-рентгенолог",
                role="Информационная безопасность",
                region="Рязань",
            ),
            dict(self.row, role="Другое"),
            dict(self.row, role="Вне ИТ"),
        ]
        with (
            patch.object(service, "cached_rows", return_value=rows),
            patch.object(service.db, "listings", return_value=rows),
        ):
            m = service.market("old", 4)
            self.assertEqual(m["roles"], [("QA", 1)])
            self.assertEqual(m["regions"], [("Москва", 1)])
            self.assertEqual(len(service.export("old").body.splitlines()), 2)
            self.assertFalse(service.market("old", 4, role="Другое")["feed"])

    def test_market_region(self):
        rows = [dict(self.row, low=n) for n in (0, 49999, 50000, 200000)]
        rows += [
            dict(self.row, region="Крым", low=90000),
            dict(self.row, role="ML", low=70000),
        ]
        with (
            patch.object(service, "cached_rows", return_value=rows),
            patch.object(service.db, "listings", return_value=rows),
        ):
            m = service.market(
                "demo", 6, role="QA", compare="ML", region="Москва", skill="Python"
            )
            data = service.export("demo", role="QA", region="Москва")
        self.assertEqual(m["total"], 5)
        self.assertEqual(dict(m["regions"]), {"Москва": 5, "Крым": 1})
        self.assertEqual(m["comparison"]["median"], 70000)
        self.assertEqual(m["histogram"], [1, 1, 0, 0, 1])
        self.assertEqual(dict(m["top"])["Python"], 4)
        self.assertEqual(m["skill_summary"]["median"], 50000)
        self.assertEqual(len(data.body.decode("utf-8-sig").splitlines()), 5)
