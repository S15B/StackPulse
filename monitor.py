"""Снимок группы Kafka без присоединения к потребителям и изменения смещений."""

from functools import lru_cache
from pathlib import Path
from uuid import uuid4

from confluent_kafka import ConsumerGroupTopicPartitions, KafkaException, TopicPartition
from confluent_kafka.admin import AdminClient, OffsetSpec

GROUP = "nlp"
TOPIC = "vacancies"
TIMEOUT = 2.0


POOL = Path("/pool")


def target():
    try:
        return int((POOL / "target").read_text())
    except FileNotFoundError:
        return 3


def set_target(count):
    # Замена целого файла не даёт обработчикам прочитать пустое значение.
    temp = POOL / uuid4().hex
    temp.write_text(str(count))
    temp.replace(POOL / "target")


@lru_cache(maxsize=1)
def _client():
    return AdminClient(
        {"bootstrap.servers": "kafka:9092", "client.id": "stackpulse-monitor"}
    )


def sample():
    admin = _client()
    description = admin.describe_consumer_groups([GROUP], request_timeout=TIMEOUT)[
        GROUP
    ]
    offsets = admin.list_consumer_group_offsets(
        [ConsumerGroupTopicPartitions(GROUP)], request_timeout=TIMEOUT
    )[GROUP]
    # Учитываем и неназначенные разделы, даже во время перебалансировки.
    topic = admin.list_topics(timeout=TIMEOUT).topics.get(TOPIC)
    if topic is None:
        raise RuntimeError("Топик вакансий ещё не создан")
    if topic.error:
        raise KafkaException(topic.error)
    group = description.result()
    members = []
    for member in group.members:
        assigned = member.assignment.topic_partitions if member.assignment else []
        members.append(
            {
                "id": member.client_id,
                "partitions": sorted(p.partition for p in assigned if p.topic == TOPIC),
            }
        )

    committed = {
        p.partition: p.offset
        for p in offsets.result().topic_partitions or []
        if p.topic == TOPIC and not p.error and p.offset >= 0
    }
    # Конец журнала запрашиваем после смещений, чтобы свежий коммит не опередил замер.
    ends = admin.list_offsets(
        {TopicPartition(TOPIC, i): OffsetSpec.latest() for i in topic.partitions},
        request_timeout=TIMEOUT,
    )
    partitions = []
    for tp, future in sorted(ends.items(), key=lambda entry: entry[0].partition):
        end = future.result().offset
        offset = committed.get(tp.partition)
        lag = end - offset if offset is not None and end >= offset else None
        partitions.append(
            {"id": tp.partition, "end": end, "committed": offset, "lag": lag}
        )
    lags = [p["lag"] for p in partitions]
    return {
        "state": group.state.name,
        "members": sorted(members, key=lambda m: m["id"]),
        "partitions": partitions,
        "lag": sum(lags) if lags and None not in lags else None,
    }
