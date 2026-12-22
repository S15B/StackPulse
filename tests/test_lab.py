import unittest
from unittest.mock import patch

import httpx

import service
from tools import lab


class ScaleTests(unittest.IsolatedAsyncioTestCase):
    async def test_worker_target(self):
        client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=service.app), base_url="http://test"
        )
        self.addAsyncCleanup(client.aclose)
        for value in (0, 9, True, 1.5, "4"):
            self.assertEqual(
                (await client.post("/api/scale", json={"count": value})).status_code,
                422,
            )
        for n in (1, 8, 3):
            with patch.object(service.monitor, "set_target") as change:
                response = await client.post("/api/scale", json={"count": n})
                self.assertEqual(response.status_code, 200)
                change.assert_called_once_with(n)
            with patch.object(service.monitor, "target", return_value=n):
                self.assertEqual((await client.get("/api/cluster")).json()["target"], n)


class LabTests(unittest.TestCase):
    def test_partitions_are_assigned_once(self):
        info = {
            "state": "STABLE",
            "members": [{"partitions": [0, 1, 2, 3]}, {"partitions": [4, 5, 6, 7]}],
        }
        self.assertTrue(lab.ready(info, 2))
        info["members"][1]["partitions"] = [3, 5, 6, 7]
        self.assertFalse(lab.ready(info, 2))

    def test_no_false_success(self):
        audit = {"total": 100, "first": 1, "last": 100, "vacancies": 20, "workers": 3}
        lab.verify(audit, 100, 20, 3)
        for k, v in [
            ("total", 99),
            ("first", 0),
            ("last", 101),
            ("workers", 2),
            ("vacancies", 19),
        ]:
            with self.assertRaises(RuntimeError):
                lab.verify({**audit, k: v}, 100, 20, 3)

    def test_adjacent_windows(self):
        rows = [
            {"age": age, "skills": ["SQL"], "low": salary, "role": role}
            for age, salary, role in [
                (0, 80, "QA"),
                (0, 0, "QA"),
                (1, 40, "QA"),
                (1, 70, "Вне ИТ"),
            ]
        ]
        with patch.object(service.db, "windows", return_value=rows):
            data = service.window("run", 60)
            self.assertEqual(
                data["current"],
                {"count": 2, "top": [("SQL", 2)], "paid": 1, "median": 80},
            )
            self.assertEqual(data["previous"]["median"], 40)
            self.assertIsNone(service.window("run", 0)["previous"])
