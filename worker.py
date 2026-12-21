import json
import signal
import socket
from threading import Event

from confluent_kafka import (
    Consumer,
    KafkaError,
    KafkaException,
    Producer,
    TopicPartition,
)

import db
import monitor
from analytics import is_it
from core import analyze


def init_dlq():
    db.sql("""CREATE TABLE IF NOT EXISTS dlq_log (
        kafka_partition Int32, kafka_offset Int64, reason String,
        created DateTime64(3) DEFAULT now64(3)
    ) ENGINE=ReplacingMergeTree(created) ORDER BY (kafka_partition,kafka_offset)
    TTL toDateTime(created)+INTERVAL 7 DAY""")


def decode(raw):
    try:
        row = json.loads(raw)
    except (ValueError, TypeError, RecursionError):
        raise ValueError("Повреждённый JSON") from None
    if not isinstance(row, dict):
        raise TypeError("Ожидался объект вакансии")
    for field in ("run", "id", "title", "text", "region", "date", "url"):
        value = row.get(field)
        if not isinstance(value, str) or (
            field in ("run", "id", "title") and not value.strip()
        ):
            raise ValueError(f"Некорректное поле {field}")
        try:
            value.encode("utf8")
        except UnicodeError:
            raise ValueError(f"Некорректная кодировка поля {field}") from None
    for field in ("seq", "low", "high"):
        value = row.get(field)
        if type(value) is not int or not (
            1 <= value < 2**64 if field == "seq" else 0 <= value < 2**32
        ):
            raise ValueError(f"Некорректное поле {field}")
    if type(row.get("sent")) not in (int, float) or not 0 < row["sent"] < 2**40:
        raise ValueError("Некорректное время отправки")
    if len(row) != 11:
        raise ValueError("Лишние поля вакансии")
    return row


def process_batch(consumer, producer, worker, messages):
    rows = []
    rejected = []
    errors = []
    offsets = {}

    def delivered(err, _):
        if err:
            errors.append(err)

    for msg in messages:
        if msg.error():
            if msg.error().code() == KafkaError.UNKNOWN_TOPIC_OR_PART:
                continue
            raise KafkaException(msg.error())
        part = msg.partition()
        offset = msg.offset()
        offsets[part] = offset + 1
        try:
            item = decode(msg.value())
        except (ValueError, TypeError) as exc:
            reason = str(exc)
            producer.produce(
                "vacancies.dlq",
                key=f"vacancies:{part}:{offset}",
                value=msg.value() or b"",
                headers={"reason": reason.encode("utf8")},
                on_delivery=delivered,
            )
            rejected.append(
                {"kafka_partition": part, "kafka_offset": offset, "reason": reason}
            )
            continue
        item.update(worker=worker, kafka_partition=part, **analyze(item))
        if not is_it(item):
            # Для сверки потока нужны номер и ID, но не содержимое посторонних вакансий.
            item.update(
                title="",
                text="",
                url="",
                region="",
                low=0,
                high=0,
                skills=[],
                role="Вне ИТ",
            )
        rows.append(item)
    if rows:
        db.insert(rows)
    if rejected:
        if producer.flush(15) or errors:
            raise RuntimeError("Не удалось передать сообщения в очередь ошибок")
        db.sql(
            "INSERT INTO dlq_log FORMAT JSONEachRow",
            "\n".join(json.dumps(r, ensure_ascii=False) for r in rejected),
        )
    # При сбое любой записи повторяется вся неподтверждённая часть пакета.
    if offsets:
        committed = consumer.commit(
            offsets=[TopicPartition("vacancies", p, n) for p, n in offsets.items()],
            asynchronous=False,
        )
        for part in committed:
            if part.error:
                raise KafkaException(part.error)


def main():
    stopping = Event()
    signal.signal(signal.SIGTERM, lambda *_: stopping.set())
    # Блокировки общего тома освобождаются и при аварийном завершении процесса.
    import fcntl

    while not stopping.is_set():
        for number in range(1, monitor.target() + 1):
            with (monitor.POOL / str(number)).open("a") as slot:
                try:
                    fcntl.flock(slot, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError:
                    continue
                consume(stopping, number)
                break
        stopping.wait(0.5)


def consume(stopping, number):
    db.init()
    init_dlq()
    worker = socket.gethostname()
    producer = Producer(
        {
            "bootstrap.servers": "kafka:9092",
            "enable.idempotence": True,
            "message.timeout.ms": 12000,
        }
    )
    c = Consumer(
        {
            "bootstrap.servers": "kafka:9092",
            "group.id": "nlp",
            "client.id": worker,
            "session.timeout.ms": 10000,
            "heartbeat.interval.ms": 2500,
            "auto.offset.reset": "earliest",
            "enable.auto.commit": False,
            "enable.auto.offset.store": False,
        }
    )
    c.subscribe(["vacancies"])
    try:
        while not stopping.is_set() and number <= monitor.target():
            process_batch(c, producer, worker, c.consume(100, timeout=0.25))
    finally:
        c.close()


if __name__ == "__main__":
    main()
