import asyncio
import csv
import gzip
import hashlib
import io
import json
import logging
import time
import uuid
from collections import Counter
from contextlib import asynccontextmanager, suppress
from functools import lru_cache
from pathlib import Path
from statistics import median
from typing import Literal

import httpx
from confluent_kafka import KafkaException, Producer
from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field

import db
import links
import monitor
from analytics import breakdown, by_region, by_role, filtered, is_it
from core import normalize
from lexicon import PRACTICE, TECH, VERSION
from skill_model import model_names, skill_evidence
from worker import init_dlq

logger = logging.getLogger(__name__)

with gzip.open("data/demo.json.gz", "rt", encoding="utf8") as file:
    demo = json.load(file)


TERMS = [
    "Python",
    "программист 1С",
    "машинное обучение",
    "DevOps",
    "аналитик данных",
    "Java",
    "системный администратор",
    "тестировщик",
    "Frontend",
    "информационная безопасность",
]


class Start(BaseModel):
    search: str = Field(default="", max_length=60)
    mode: Literal["replay", "live"] = "replay"
    rate: int = Field(default=10, ge=1, le=5000)
    cycles: int = Field(default=1, ge=1, le=20)


state = {
    "terms": TERMS,
    "run": "",
    "status": "ready",
    "sent": 0,
    "mode": "replay",
    "rate": 10,
    "size": len(demo),
    "info": "",
}
job = None


def publish(rows):
    errors = []

    def ack(err, msg):
        if err:
            errors.append(str(err))

    for i, r in enumerate(rows, 1):
        payload = {
            **r,
            "seq": state["sent"] + i,
            "run": state["run"],
            "sent": time.time(),
        }
        producer.produce(
            "vacancies",
            key=r["id"],
            value=json.dumps(payload, ensure_ascii=False),
            on_delivery=ack,
        )
    if producer.flush(15) or errors:
        raise RuntimeError("Kafka недоступна")
    state["sent"] += len(rows)


async def replay(rate, cycles):
    sequence = demo * cycles
    start = time.monotonic()
    while state["status"] == "running" and state["sent"] < len(sequence):
        pos = state["sent"]
        end = min(pos + 100, 1 + int(rate * (time.monotonic() - start)))
        if end > pos:
            await asyncio.to_thread(publish, sequence[pos:end])
        await asyncio.sleep(min(0.05, 1 / rate))


def changes_for(items, seen):
    changes = {}
    skipped = 0
    for obj in items:
        try:
            row = normalize(obj["vacancy"])
            fingerprint = hashlib.sha256(
                json.dumps(row, sort_keys=True).encode()
            ).hexdigest()
            row.pop("modified")
            if seen.get(row["id"]) != fingerprint:
                changes[row["id"]] = (row, fingerprint)
            else:
                # Последняя запись страницы может отменить промежуточное изменение.
                changes.pop(row["id"], None)
        except (ValueError, TypeError, KeyError, AttributeError):
            skipped += 1
    return changes, skipped


PAGE_SIZE = 100
PAGE_DELAY = 2
PAGE_ATTEMPTS = 3
REFRESH_DELAY = 300


def retry_delay(response):
    if response is None or response.status_code != 429:
        return 45
    seconds = response.headers.get("Retry-After", "")
    return max(120, int(seconds)) if seconds.isdecimal() and len(seconds) < 10 else 120


async def pause(seconds):
    state["next_poll"] = int(time.time()) + seconds
    for _ in range(seconds):
        if state["status"] != "running":
            return
        await asyncio.sleep(1)


async def fetch_page(client, term, page):
    try:
        res = await client.get(
            "https://opendata.trudvsem.ru/api/v1/vacancies",
            params={"text": term, "limit": PAGE_SIZE, "offset": page},
        )
        res.raise_for_status()
        data = res.json()
        total = int(data["meta"]["total"])
        items = (data.get("results") or {}).get("vacancies") or []
        if (
            total < 0
            or not isinstance(items, list)
            or (not items and total > page * PAGE_SIZE)
        ):
            raise ValueError("Неверный формат ответа Роструда")
        return total, items
    except (
        httpx.HTTPError,
        ValueError,
        TypeError,
        KeyError,
        AttributeError,
        OverflowError,
    ) as err:
        return err


async def collect_pass(client, terms, seen):
    # Запрашиваем разные темы параллельно, публикация и проверка дублей последовательны.
    pending = [(term, 0) for term in terms]
    attempts = Counter()
    state.update(completed=0, topics=len(terms), failed_pages=[])
    while pending and state["status"] == "running":
        batch, pending = pending[:2], pending[2:]
        state.update(
            requesting=True,
            requested=int(time.time()),
            next_poll=0,
            term=batch[0][0],
            page=batch[0][1] + 1,
            active_pages=[f"{t} · стр. {p + 1}" for t, p in batch],
        )
        tasks = {
            asyncio.create_task(fetch_page(client, t, p)): (t, p) for t, p in batch
        }
        delay = PAGE_DELAY
        try:
            # Ответы обрабатываем по мере готовности. Вставки в Kafka остаются последовательными.
            async for task in asyncio.as_completed(tasks):
                state["requesting"] = False
                if state["status"] != "running":
                    return
                term, page = tasks.pop(task)
                result = task.result()
                state["active_pages"] = [
                    f"{t} · стр. {p + 1}" for t, p in tasks.values()
                ]
                if isinstance(result, Exception):
                    res = (
                        result.response
                        if isinstance(result, httpx.HTTPStatusError)
                        else None
                    )
                    delay = max(delay, retry_delay(res))
                    info = "Ошибка запроса · " + (
                        str(res.status_code)
                        if res is not None
                        else type(result).__name__
                    )
                    attempts[term, page] += 1
                    if attempts[term, page] < PAGE_ATTEMPTS:
                        pending.append((term, page))
                    else:
                        state["failed_pages"] = [
                            *state["failed_pages"],
                            {"term": term, "page": page + 1},
                        ]
                        info += " · тема отложена до следующего обхода"
                else:
                    total, items = result
                    changes, skipped = changes_for(items, seen)
                    if changes:
                        await asyncio.to_thread(
                            publish, [v[0] for v in changes.values()]
                        )
                    seen.update({k: v[1] for k, v in changes.items()})
                    if items and (page + 1) * PAGE_SIZE < min(total, 10000):
                        pending.append((term, page + 1))
                    else:
                        state["completed"] += 1
                    state["last_ok"] = int(time.time())
                    info = f"Найдено {total} · получено {len(items)} · новых или обновлённых {len(changes)} · пропущено {skipped}"
                record = {
                    "term": term,
                    "page": page + 1,
                    "time": int(time.time()),
                    "info": info,
                }
                state.update(
                    term=term,
                    page=page + 1,
                    info=info,
                    history=[record, *state["history"][:4]],
                )
                if state["status"] != "running":
                    return
                state["requesting"] = bool(tasks)
        finally:
            state.update(requesting=False, active_pages=[])
            for task in tasks:
                task.cancel()
            if tasks:
                await asyncio.gather(*tasks, return_exceptions=True)
        if pending:
            await pause(delay)
        elif delay > REFRESH_DELAY:
            await pause(delay - REFRESH_DELAY)


async def live():
    seen = {}
    terms = [state["search"]] if state["search"] else TERMS
    async with httpx.AsyncClient(timeout=100, follow_redirects=True) as client:
        while state["status"] == "running":
            await collect_pass(client, terms, seen)
            if state["status"] == "running":
                if not state["failed_pages"]:
                    state["passes"] += 1
                await pause(REFRESH_DELAY)


async def process(cfg):
    try:
        if cfg.mode == "live":
            await live()
        else:
            await replay(cfg.rate, cfg.cycles)
        state.update(status="stopped" if state["status"] == "stopping" else "finished")
    except (KafkaException, RuntimeError, BufferError):
        state.update(status="error", info="Ошибка отправки в Kafka")
        logger.exception("Ошибка отправки в Kafka")
    except Exception:
        state.update(status="error", info="Ошибка обработки потока", requesting=False)
        logger.exception("Ошибка обработки потока")


cluster_state = {"state": "UNKNOWN", "members": [], "partitions": [], "lag": None}
transitions = []


async def observe():
    global cluster_state
    while True:
        try:
            current = await asyncio.to_thread(monitor.sample)
        except (KafkaException, RuntimeError, TimeoutError, ValueError) as exc:
            current = {
                "state": "UNKNOWN",
                "members": [],
                "partitions": [],
                "lag": None,
                "error": type(exc).__name__,
            }
        current["time"] = time.time()
        if (current["state"], current["members"]) != (
            cluster_state["state"],
            cluster_state["members"],
        ):
            transitions.insert(
                0,
                {
                    "time": current["time"],
                    "state": current["state"],
                    "count": len(current["members"]),
                },
            )
            del transitions[12:]
        cluster_state = current
        await asyncio.sleep(0.8)


@asynccontextmanager
async def lifespan(app):
    global producer
    db.init()
    monitor.ensure_topic()
    producer = Producer(
        {"bootstrap.servers": "kafka:9092", "enable.idempotence": True, "linger.ms": 3}
    )
    init_dlq()
    watcher = asyncio.create_task(observe())
    yield
    watcher.cancel()
    with suppress(asyncio.CancelledError):
        await watcher
    if job:
        job.cancel()


app = FastAPI(lifespan=lifespan)


@app.get("/")
def index():
    return FileResponse("index.html", headers={"Cache-Control": "no-store"})


@app.get("/app.js")
def bundle():
    return FileResponse("app.js", headers={"Cache-Control": "no-cache"})


async def record_final(snapshot):
    # Повтор финальной записи с тем же ключом безопасен для ReplacingMergeTree.
    for delay in (1, 2, 4, 8, 15, 0):
        try:
            await asyncio.to_thread(db.record, snapshot)
            return
        except (httpx.TransportError, httpx.HTTPStatusError):
            if not delay:
                logger.exception("Не удалось сохранить итог запуска")
                return
            await asyncio.sleep(delay)


async def tracked(cfg):
    try:
        await asyncio.to_thread(db.record, state.copy())
    except Exception:
        logger.exception("Не удалось сохранить запуск")
        state.update(status="error", info="Ошибка записи запуска в ClickHouse")
        return
    try:
        await process(cfg)
    finally:
        if state["status"] in ("running", "stopping"):
            state.update(status="interrupted")
        await record_final(state.copy())


class Scale(BaseModel):
    count: int = Field(strict=True, ge=1, le=8)


@app.post("/api/scale")
def scale(cfg: Scale):
    try:
        monitor.set_target(cfg.count)
    except OSError as exc:
        raise HTTPException(503, "Не удалось изменить число обработчиков") from exc
    return {"target": cfg.count}


@app.get("/api/cluster")
async def cluster():
    return {**cluster_state, "changes": transitions, "target": monitor.target()}


@app.get("/api/audit")
def audit(run: str):
    return db.audit(run)


@app.get("/api/lab")
def lab():
    files = sorted(
        Path("reports").glob("*.json"), key=lambda f: f.stat().st_mtime, reverse=True
    )
    results = []
    for path in files[:30]:
        with suppress(OSError, ValueError):
            results.append(json.loads(path.read_text(encoding="utf8")))
    return {"reports": results, "errors": db.errors()}


@app.get("/api/window")
def window(run: str, seconds: int = 60):
    if seconds not in (0, 60, 300, 900):
        raise HTTPException(422, "Неизвестный интервал")
    rows = db.windows(run, seconds)

    def summary(age):
        group = [r for r in rows if is_it(r) and (not seconds or r["age"] == age)]
        wages = [r["low"] for r in group if r["low"]]
        skills = Counter(skill for r in group for skill in r["skills"])
        return {
            "count": len(group),
            "top": skills.most_common(),
            "paid": len(wages),
            "median": median(wages) if wages else None,
        }

    return {"current": summary(0), "previous": summary(1) if seconds else None}


@app.get("/api/history")
def history():
    runs = db.history()
    for r in runs:
        if r["run"] == state["run"]:
            r.update(status=state["status"], sent=state["sent"])
        elif r["status"] == "running":
            r["status"] = "interrupted"
    return runs


@app.get("/api/workers")
def workers(run: str):
    return db.snapshot(run)["loads"]


@app.post("/api/start")
async def start(cfg: Start):
    global job
    if job and not job.done():
        raise HTTPException(409, "Поток уже запущен")
    state.update(
        run=uuid.uuid4().hex,
        started=int(time.time()),
        status="running",
        sent=0,
        mode=cfg.mode,
        search=cfg.search.strip(),
        last_ok=0,
        next_poll=0,
        requesting=False,
        term="",
        page=1,
        active_pages=[],
        passes=0,
        failed_pages=[],
        completed=0,
        topics=1 if cfg.search.strip() else len(TERMS),
        history=[],
        rate=cfg.rate,
        cycles=cfg.cycles,
        info="",
    )
    job = asyncio.create_task(tracked(cfg))
    return state.copy()


@app.post("/api/stop")
async def stop():
    if state["status"] == "running":
        state.update(status="stopping")
        if state.get("requesting"):
            job.cancel()
            state.update(status="stopped", info="", requesting=False)
    return state.copy()


@app.get("/api/stats")
async def stats():
    while True:
        run = state["run"]
        result = await asyncio.to_thread(db.snapshot, run)
        if run == state["run"]:
            break
    base = state.copy()
    return {
        **base,
        **result,
        "cluster": await cluster(),
        "now": int(time.time()),
        "pending": max(0, base["sent"] - result["total"]),
    }


@lru_cache(maxsize=2)
def cached_rows(run, total):
    return db.listings(run)


@app.get("/api/market")
def market(
    run: str,
    total: int,
    role: str = "",
    skill: str = "",
    query: str = "",
    page: int = 1,
    compare: str = "",
    region: str = "",
):
    all_rows = by_role(cached_rows(run, total), "")
    rows = by_region(all_rows, region)
    result = breakdown(rows, role, skill, query, max(1, page))
    result["regions"] = sorted(Counter(r["region"] for r in all_rows).items())
    if compare and role and compare != role:
        other = breakdown(rows, compare)
        result["comparison"] = {
            k: other[k] for k in ("top", "low", "high", "median", "paid", "count")
        }
        result["comparison"]["role"] = compare
    return result


def safe_cell(value):
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


@app.get("/api/export")
def export(
    run: str, role: str = "", skill: str = "", query: str = "", region: str = ""
):
    rows = filtered(by_role(by_region(db.listings(run), region), role), skill, query)
    buf = io.StringIO()
    writer = csv.writer(buf, delimiter=";")
    writer.writerow(
        [
            "Вакансия",
            "Регион",
            "Дата",
            "Профессия",
            "От, ₽",
            "До, ₽",
            "Навыки",
        ]
    )
    for r in rows:
        writer.writerow(
            map(
                safe_cell,
                [
                    r["title"],
                    r["region"],
                    r["date"],
                    r["role"],
                    r["low"] or "",
                    r["high"] or "",
                    ", ".join(r["skills"]),
                ],
            )
        )
    return Response(
        buf.getvalue().encode("utf-8-sig"),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=stackpulse.csv"},
    )


@app.get("/api/lexicon")
def vocabulary():
    return {
        "version": VERSION,
        "technologies": sorted(set(TECH) | model_names(), key=str.casefold),
        "practices": sorted(PRACTICE, key=str.casefold),
    }


@app.get("/api/detail")
def detail(run: str, uid: str):
    row = db.detail(run, uid)
    if not row or not is_it(row):
        raise HTTPException(404, "Вакансия не найдена")
    row["url"] = links.validate(row["url"]) or ""
    row["evidence"] = skill_evidence(row["title"], row["text"])
    return row


@app.get("/api/link")
async def link(run: str, uid: str):
    row = await asyncio.to_thread(db.detail, run, uid)
    if not row or not is_it(row):
        raise HTTPException(404, "Вакансия не найдена")
    return {"status": await links.check(row), "checked": int(time.time())}


@app.websocket("/ws")
async def stream(ws: WebSocket):
    await ws.accept()
    with suppress(WebSocketDisconnect):
        while True:
            await ws.send_json(await stats())
            await asyncio.sleep(1)
