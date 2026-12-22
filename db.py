import json

import httpx

from core import fullstack_role

client = httpx.Client(
    base_url="http://db:8123", auth=("pulse", "local-demo"), timeout=15
)


def sql(query, body="", **params):
    r = client.post(
        "/",
        params={"query": query, **{"param_" + k: v for k, v in params.items()}},
        content=body,
    )
    if r.is_error:
        raise httpx.HTTPStatusError(
            f"ClickHouse HTTP {r.status_code}: {r.text[:400]}",
            request=r.request,
            response=r,
        )
    return r.text


def init():
    sql("""CREATE TABLE IF NOT EXISTS events_v2 (
    run String, seq UInt64, id String, title String, region String, date String,
    text String,url String,low UInt32,high UInt32,role String, skills Array(String), worker String, sent Float64, done DateTime64(3) DEFAULT now64(3)
    ) ENGINE=ReplacingMergeTree(done) ORDER BY (run,seq) TTL toDateTime(done)+INTERVAL 7 DAY""")

    sql(
        "ALTER TABLE events_v2 ADD COLUMN IF NOT EXISTS kafka_partition Int32 DEFAULT -1"
    )
    sql("""CREATE TABLE IF NOT EXISTS launches (
        run String, started DateTime, mode String, search String, rate UInt32,
        cycles UInt32, status String, sent UInt64, revision UInt8
    ) ENGINE=ReplacingMergeTree(revision) ORDER BY run TTL started + INTERVAL 7 DAY""")


def record(state):
    row = {
        k: state[k]
        for k in (
            "run",
            "started",
            "mode",
            "search",
            "rate",
            "cycles",
            "status",
            "sent",
        )
    }
    row["revision"] = int(row["status"] != "running")
    sql("INSERT INTO launches FORMAT JSONEachRow", json.dumps(row, ensure_ascii=False))


def history():
    query = """SELECT run, toUnixTimestamp(started) AS started_at, mode, search, rate,
        cycles,status,sent FROM launches FINAL FORMAT JSONEachRow"""
    runs = {
        r["run"]: dict(r, total=0, vacancies=0)
        for r in map(json.loads, sql(query).splitlines())
    }
    query = """SELECT run, min(sent) AS first_sent,count() AS total,uniqExact(id) AS vacancies
        FROM events_v2 FINAL GROUP BY run FORMAT JSONEachRow"""
    for r in map(json.loads, sql(query).splitlines()):
        item = runs.setdefault(
            r["run"],
            {
                "run": r["run"],
                "started_at": r["first_sent"],
                "mode": "unknown",
                "status": "unknown",
            },
        )
        item.update(total=int(r["total"]), vacancies=int(r["vacancies"]))
    return sorted(runs.values(), key=lambda r: r["started_at"], reverse=True)


def insert(rows):
    sql(
        "INSERT INTO events_v2 FORMAT JSONEachRow",
        "\n".join(json.dumps(r, ensure_ascii=False) for r in rows),
    )


def snapshot(run):
    result = sql(
        """SELECT count() AS total, countIf(done>now64(3)-INTERVAL 60 SECOND) AS minute,
    round(avgOrDefault(toUnixTimestamp64Milli(done)-sent*1000)) AS latency,
    round(quantileExactOrDefault(0.95)(toUnixTimestamp64Milli(done)-sent*1000)) AS p95,
    groupUniqArray(worker) AS workers,uniqExact(id) AS vacancies
    FROM events_v2 FINAL WHERE run={run:String} FORMAT JSONEachRow""",
        run=run,
    )
    out = json.loads(result)
    for field in ("total", "minute", "vacancies"):
        out[field] = int(out[field])
    for key, query in {
        "loads": """SELECT worker,count() AS n, countIf(done>now64(3)-INTERVAL 60 SECOND) AS recent,
        arraySort(groupUniqArrayIf(kafka_partition,kafka_partition>=0)) AS partitions,
        round(avg(toUnixTimestamp64Milli(done)-sent*1000)) AS delay
        FROM events_v2 FINAL WHERE run={run:String} GROUP BY worker ORDER BY worker""",
        "top": "SELECT skill,count() AS n FROM events_v2 FINAL ARRAY JOIN skills AS skill WHERE run={run:String} AND role NOT IN ('Вне ИТ','Другое','Программист ЧПУ','Обучение ИТ') AND done>now64(3)-INTERVAL 60 SECOND GROUP BY skill ORDER BY n DESC, skill LIMIT 8",
        "rates": "SELECT toUnixTimestamp(done) AS t,count() AS n FROM events_v2 FINAL WHERE run={run:String} AND done>=now()-INTERVAL 60 SECOND GROUP BY t ORDER BY t",
    }.items():
        out[key] = [
            json.loads(s)
            for s in sql(query + " FORMAT JSONEachRow", run=run).splitlines()
        ]
    return out


def vacancy_row(raw):
    row = json.loads(raw)
    if row["role"] == "Fullstack":
        row["role"] = fullstack_role(row["title"])
    return row


def listings(run):
    query = """SELECT id,seq,title,region,date,role,skills,low,high
    FROM events_v2 FINAL WHERE run={run:String}
    ORDER BY seq DESC LIMIT 1 BY id FORMAT JSONEachRow"""
    return [vacancy_row(s) for s in sql(query, run=run).splitlines()]


def detail(run, uid):
    result = sql(
        """SELECT title,region,date,role,skills,low,high,text,url
    FROM events_v2 FINAL WHERE run={run:String} AND id={id:String}
    ORDER BY seq DESC LIMIT 1 FORMAT JSONEachRow""",
        run=run,
        id=uid,
    )
    return vacancy_row(result) if result else None


def audit(run):
    result = sql(
        """SELECT count() AS total, min(seq) AS first, max(seq) AS last,
    uniqExact(worker) AS workers,uniqExact(id) AS vacancies,
    round(avgOrDefault(toUnixTimestamp64Milli(done)-sent*1000)) AS delay,
    round(quantileExactOrDefault(0.95)(toUnixTimestamp64Milli(done)-sent*1000)) AS p95
    FROM events_v2 FINAL WHERE run={run:String} FORMAT JSONEachRow""",
        run=run,
    )
    return {k: int(v) for k, v in json.loads(result).items()}


def windows(run, seconds):
    query = """SELECT id,title,role,skills,low,age FROM (
        SELECT id,title,role,skills,low,seq, if(done>now64(3)-toIntervalSecond({seconds:UInt32}),0,1) AS age
        FROM events_v2 FINAL WHERE run={run:String}
        AND ({seconds:UInt32}=0 OR done>now64(3)-toIntervalSecond({seconds:UInt32}*2))
    ) ORDER BY seq DESC LIMIT 1 BY age,id FORMAT JSONEachRow"""
    return [
        vacancy_row(row) for row in sql(query, run=run, seconds=seconds).splitlines()
    ]


def errors():
    return [
        json.loads(row)
        for row in sql(
            """SELECT kafka_partition AS partition_id, kafka_offset AS event_offset, reason, toUnixTimestamp(created) AS timestamp FROM dlq_log FINAL ORDER BY created DESC LIMIT 20 FORMAT JSONEachRow"""
        ).splitlines()
    ]
