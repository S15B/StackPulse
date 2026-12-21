import json
import unittest
from unittest.mock import Mock, patch

import worker


def event(raw, n=5):
    m = Mock()
    m.value.return_value = raw
    m.partition.return_value = 2
    m.offset.return_value = n
    m.error.return_value = None
    return m


def vacancy(**changes):
    row = {
        "run": "demo",
        "seq": 1,
        "id": "42",
        "title": "QA",
        "region": "",
        "date": "",
        "text": "",
        "url": "",
        "low": 0,
        "high": 0,
        "sent": 1000,
    }
    row.update(changes)
    return json.dumps(row).encode()


class DeadLetters(unittest.TestCase):
    def setUp(self):
        self.consumer = Mock()
        self.producer = Mock()
        self.producer.flush.return_value = 0
        self.consumer.commit.return_value = []
        self.insert = self.enterContext(patch.object(worker.db, "insert"))
        self.log = self.enterContext(patch.object(worker.db, "sql"))

    def process(self, *messages):
        worker.process_batch(self.consumer, self.producer, "node", messages)

    def test_mixed(self):
        self.process(event(b"private"), event(vacancy(), 6))
        self.assertEqual(self.insert.call_args.args[0][0]["worker"], "node")
        self.assertNotIn("private", self.log.call_args.args[1])
        self.assertEqual(self.producer.produce.call_args.args[0], "vacancies.dlq")
        self.assertEqual(self.producer.produce.call_args.kwargs["value"], b"private")
        self.assertEqual(self.consumer.commit.call_args.kwargs["offsets"][0].offset, 7)

    def test_irrelevant_event_keeps_only_technical_data(self):
        self.process(event(vacancy(title="Грузчик", text="Работа с SQL", low=60000)))
        row = self.insert.call_args.args[0][0]
        self.assertEqual((row["seq"], row["id"]), (1, "42"))
        self.assertEqual(
            (row["title"], row["text"], row["low"], row["skills"]), ("", "", 0, [])
        )

    def test_invalid_only(self):
        for raw in [
            None,
            b"[]",
            b"{}",
            b"\xff",
            vacancy(low=-1),
            vacancy(sent=float("nan")),
            vacancy(title=" "),
            vacancy(seq=True),
            vacancy(text="\ud800"),
        ]:
            self.process(event(raw))
        self.assertEqual(self.consumer.commit.call_count, 9)
        self.assertEqual(self.producer.produce.call_count, 9)
        self.insert.assert_not_called()

    def test_storage_failure(self):
        self.insert.side_effect = RuntimeError()
        with self.assertRaises(RuntimeError):
            self.process(event(vacancy()))
        self.log.side_effect = RuntimeError()
        with self.assertRaises(RuntimeError):
            self.process(event(b"bad"))
        self.consumer.commit.assert_not_called()

    def test_timeout(self):
        self.producer.flush.return_value = 1
        with self.assertRaises(RuntimeError):
            self.process(event(b"bad"))
        self.consumer.commit.assert_not_called()
        self.log.assert_not_called()

    def test_delivery_error(self):
        def reject(*args, **kwargs):
            kwargs["on_delivery"]("error", None)

        self.producer.produce.side_effect = reject
        with self.assertRaises(RuntimeError):
            self.process(event(b"bad"))
        self.consumer.commit.assert_not_called()
        self.log.assert_not_called()
