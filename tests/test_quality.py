import gzip
import json
import unittest
from pathlib import Path

from core import model


class QualityTests(unittest.TestCase):
    def test_quality_report(self):
        report = json.loads(Path("training/quality.json").read_text(encoding="utf8"))
        self.assertEqual(report["labels"], model()[0])
        self.assertEqual(
            report["demo"],
            len(json.loads(gzip.decompress(Path("data/demo.json.gz").read_bytes()))),
        )
        self.assertLessEqual(report["known"], report["demo"])
        self.assertEqual(report["test"], 3490)
        for key in ["linear", "combined"]:
            matrix = report[key]["matrix"]
            self.assertEqual(len(matrix), len(report["labels"]))
            self.assertEqual(sum(map(sum, matrix)), report["test"])
            scores = []
            for i, row in enumerate(matrix):
                self.assertEqual(len(row), len(matrix))
                actual = sum(row)
                predicted = sum(r[i] for r in matrix)
                if actual + predicted:
                    scores.append(2 * row[i] / (actual + predicted))
            self.assertAlmostEqual(
                sum(scores) / len(scores), report[key]["macro"], places=5
            )
