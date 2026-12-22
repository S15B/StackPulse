import asyncio
import unittest
from unittest.mock import patch

import httpx

import service


class PollingTests(unittest.IsolatedAsyncioTestCase):
    async def test_first_page_does_not_wait_for_slow_partner(self):
        release = asyncio.Event()
        published = asyncio.Event()
        loop = asyncio.get_running_loop()
        received = []

        async def handler(req):
            term = req.url.params["text"]
            if term == "slow":
                await release.wait()
            return httpx.Response(
                200,
                json={
                    "meta": {"total": 1},
                    "results": {
                        "vacancies": [{"vacancy": {"id": term, "job-name": "QA"}}]
                    },
                },
            )

        def publish(rows):
            received.extend(r["id"] for r in rows)
            loop.call_soon_threadsafe(published.set)

        with (
            patch.dict(service.state, status="running", history=[]),
            patch.object(service, "publish", publish),
        ):
            async with httpx.AsyncClient(
                transport=httpx.MockTransport(handler)
            ) as client:
                task = asyncio.create_task(
                    service.collect_pass(client, ["slow", "fast"], {})
                )
                try:
                    await asyncio.wait_for(published.wait(), 1)
                    self.assertEqual(received, ["fast"])
                finally:
                    release.set()
                    await task
                self.assertEqual(received, ["fast", "slow"])

    async def test_stop_cancels_pending_page_after_fast_response(self):
        cancelled = asyncio.Event()

        async def fetch(client, term, page):
            if term == "slow":
                try:
                    await asyncio.Event().wait()
                finally:
                    cancelled.set()
            return 0, []

        with (
            patch.dict(service.state, status="running", history=[]),
            patch.object(service, "fetch_page", fetch),
        ):
            task = asyncio.create_task(service.collect_pass(None, ["slow", "fast"], {}))
            with patch.object(service, "job", task):
                async with asyncio.timeout(2):
                    while not service.state["history"]:
                        await asyncio.sleep(0)
                    self.assertEqual(service.state["active_pages"], ["slow · стр. 1"])
                    await service.stop()
                    with self.assertRaises(asyncio.CancelledError):
                        await task
            self.assertTrue(cancelled.is_set())
            self.assertFalse(service.state["requesting"])
            self.assertEqual(service.state["active_pages"], [])
            self.assertEqual(service.state["history"][0]["term"], "fast")

    async def test_pause_between_batches_only(self):
        events = []

        async def fetch(client, term, page):
            events.append(term)
            return 0, []

        async def delay(seconds):
            events.append(seconds)

        with (
            patch.dict(service.state, status="running", history=[]),
            patch.object(service, "fetch_page", fetch),
            patch.object(service, "pause", delay),
        ):
            await service.collect_pass(None, ["A", "B", "C"], {})
        self.assertEqual(events, ["A", "B", 2, "C"])

    async def test_unavailable_page_does_not_block_next_pass(self):
        requests = []

        async def handler(req):
            term = req.url.params["text"]
            requests.append(term)
            if requests.count("broken") > 4:
                raise AssertionError("Бесконечный повтор страницы")
            if term == "broken" and requests.count(term) <= 3:
                return httpx.Response(503)
            return httpx.Response(200, json={"meta": {"total": 0}})

        with (
            patch.dict(service.state, status="running", history=[]),
            patch.object(service, "pause"),
        ):
            async with httpx.AsyncClient(
                transport=httpx.MockTransport(handler)
            ) as client:
                await service.collect_pass(client, ["broken", "ok"], {})
                self.assertEqual(requests.count("broken"), 3)
                self.assertEqual(service.state["completed"], 1)
                self.assertEqual(
                    service.state["failed_pages"], [{"term": "broken", "page": 1}]
                )
                await service.collect_pass(client, ["broken", "ok"], {})
                self.assertEqual(service.state["completed"], 2)
                self.assertEqual(service.state["failed_pages"], [])

    async def test_late_record_survives_temporary_outage(self):
        with (
            patch.object(
                service.db, "record", side_effect=[httpx.ConnectError("db"), None]
            ) as record,
            patch.object(asyncio, "sleep"),
        ):
            await service.record_final({"status": "finished", "sent": 120})
        self.assertEqual(record.call_count, 2)

    async def test_final_record_retries_clickhouse_503(self):
        snapshot = {
            "run": "test",
            "started": 1,
            "mode": "replay",
            "search": "",
            "rate": 10,
            "cycles": 1,
            "status": "finished",
            "sent": 120,
        }
        with (
            patch.object(
                service.db.client,
                "post",
                side_effect=[
                    httpx.Response(503, request=httpx.Request("POST", "http://db/")),
                    httpx.Response(200, request=httpx.Request("POST", "http://db/")),
                ],
            ) as post,
            patch.object(asyncio, "sleep"),
        ):
            await service.record_final(snapshot)
        self.assertEqual(post.call_count, 2)

    async def test_pass(self):
        requests = []
        active = peak = 0
        emitted = []

        async def handler(req):
            nonlocal active, peak
            active += 1
            peak = max(active, peak)
            await asyncio.sleep(0)
            active -= 1
            term = req.url.params["text"]
            page = int(req.url.params["offset"])
            requests.append((term, page))
            if len(requests) > 5:
                raise AssertionError("Лишний повтор")
            return httpx.Response(
                200,
                json={
                    "meta": {"total": 101 if term == "b" else 1},
                    "results": {
                        "vacancies": [{"vacancy": {"id": str(page), "job-name": "QA"}}]
                    },
                },
            )

        with (
            patch.dict(service.state, status="running", history=[]),
            patch.object(service, "publish", side_effect=emitted.extend),
            patch.object(service, "PAGE_DELAY", 0),
        ):
            async with httpx.AsyncClient(
                transport=httpx.MockTransport(handler)
            ) as client:
                await service.collect_pass(client, ["a", "b", "c"], {})
        self.assertCountEqual(requests, [("a", 0), ("b", 0), ("c", 0), ("b", 1)])
        self.assertEqual(peak, 2)
        self.assertEqual([x["id"] for x in emitted], ["0", "1"])

    def test_limit_response(self):
        self.assertEqual(
            service.retry_delay(httpx.Response(429, headers={"retry-after": "180"})),
            180,
        )
        self.assertEqual(service.retry_delay(httpx.Response(429)), 120)
        self.assertEqual(service.retry_delay(httpx.Response(503)), 45)
