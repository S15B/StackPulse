import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from confluent_kafka import OFFSET_INVALID, TopicPartition

import monitor


class MonitorTests(unittest.TestCase):
    def setUp(self):
        client = patch.object(monitor, "_client")
        self.admin = client.start().return_value
        self.addCleanup(client.stop)
        p0, p1 = [TopicPartition("vacancies", i) for i in range(2)]
        self.admin.list_topics.return_value.topics = {
            "vacancies": SimpleNamespace(partitions={1: None, 0: None}, error=None)
        }
        self.admin.list_offsets.return_value = {p1: Mock(), p0: Mock()}
        for p, end in [(p0, 20), (p1, 40)]:
            self.admin.list_offsets.return_value[p].result.return_value.offset = end
        self.group = Mock()
        self.group.state.name = "STABLE"
        worker = Mock(client_id="a")
        worker.assignment.topic_partitions = [p1, p0, TopicPartition("other", 0)]
        self.group.members = [worker]
        self.admin.describe_consumer_groups.return_value = {"nlp": Mock()}
        self.admin.describe_consumer_groups.return_value[
            "nlp"
        ].result.return_value = self.group
        self.admin.list_consumer_group_offsets.return_value = {"nlp": Mock()}
        self.commits = self.admin.list_consumer_group_offsets.return_value[
            "nlp"
        ].result.return_value
        self.commits.topic_partitions = [
            TopicPartition("vacancies", 0, 17),
            TopicPartition("vacancies", 1, 35),
            TopicPartition("other", 1, 100),
        ]

    def test_committed_lag(self):
        self.assertEqual(
            monitor.sample(),
            {
                "state": "STABLE",
                "members": [{"id": "a", "partitions": [0, 1]}],
                "partitions": [
                    {"id": 0, "end": 20, "committed": 17, "lag": 3},
                    {"id": 1, "end": 40, "committed": 35, "lag": 5},
                ],
                "lag": 8,
            },
        )

    def test_missing_offsets_are_unknown(self):
        self.commits.topic_partitions = [TopicPartition("vacancies", 0, OFFSET_INVALID)]
        result = monitor.sample()
        self.assertIsNone(result["lag"])
        for p in result["partitions"]:
            self.assertIsNone(p["committed"])
            self.assertIsNone(p["lag"])

    def test_rebalance_does_not_hide_unassigned_partitions(self):
        self.group.state.name = "PREPARING_REBALANCING"
        self.group.members[0].assignment = None
        result = monitor.sample()
        self.assertEqual(result["state"], "PREPARING_REBALANCING")
        self.assertEqual(result["members"], [{"id": "a", "partitions": []}])
        self.assertEqual(result["lag"], 8)
