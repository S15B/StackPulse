import unittest
from unittest.mock import patch

import service
from analytics import breakdown
from core import analyze, classify


def item(**fields):
    return {"vacancy": {"id": "a", "job-name": "QA", **fields}}


class StreamTests(unittest.TestCase):
    def test_bad_rows_do_not_reach_kafka(self):
        rows, skipped = service.changes_for(
            [
                item(id=123),
                item(id="b", **{"job-name": ["QA"]}),
                item(id="c", **{"job-name": "   "}),
                item(id="d", region={"name": ["Москва"]}),
                item(id="e", vac_url={"url": "bad"}),
            ],
            {},
        )
        self.assertEqual(skipped, 4)
        self.assertEqual(list(rows), ["123"])
        self.assertEqual(rows["123"][0]["id"], "123")

    def test_last_version_matches_seen(self):
        original = item(salary_min=50000)
        previous, _ = service.changes_for([original], {})
        changes, _ = service.changes_for(
            [item(salary_min=60000), original], {"a": previous["a"][1]}
        )
        self.assertFalse(changes)

    def test_mixed_clauses(self):
        result = analyze(
            {
                "title": "QA",
                "text": "Python обязателен, SQL не требуется. Git обязателен, Docker будет плюсом.",
            }
        )
        self.assertEqual(result["skills"], ["Docker", "Git", "Python"])
        self.assertNotIn("SQL", result["skills"])

    def test_spacing_in_title(self):
        self.assertEqual(
            classify({"title": "Сетевой   инженер", "text": ""}), "Сетевой инженер"
        )

    def test_page_after_update(self):
        row = {"title": "QA", "region": "", "low": 0, "skills": [], "role": "QA"}
        result = breakdown([row], page=2)
        self.assertEqual(result["feed"], [row])
        self.assertEqual(result["page"], 1)


class AsyncTests(unittest.IsolatedAsyncioTestCase):
    async def test_stats_during_restart(self):
        def snapshot(run):
            service.state["run"] = "new"
            return {"total": 42 if run == "old" else 0}

        with (
            patch.dict(service.state, run="old"),
            patch.object(service.db, "snapshot", snapshot),
        ):
            result = await service.stats()
            self.assertEqual((result["run"], result["total"]), ("new", 0))

    async def test_unexpected_error_does_not_leave_stream_running(self):
        with (
            patch.dict(service.state, status="running"),
            patch.object(service, "replay", side_effect=ValueError("test")),
        ):
            with self.assertLogs(level="ERROR"):
                await service.process(service.Start())
            self.assertEqual(service.state["status"], "error")
            self.assertTrue(service.state["info"])

    async def test_stats_while_publishing(self):
        def snapshot(run):
            service.state["sent"] = 10
            return {"total": 8}

        with (
            patch.dict(service.state, sent=0),
            patch.object(service.db, "snapshot", snapshot),
        ):
            result = await service.stats()
            self.assertEqual((result["sent"], result["pending"]), (10, 2))
