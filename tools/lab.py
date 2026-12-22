"""Воспроизводимые эксперименты с контейнерами локального StackPulse."""

import argparse
import json
import subprocess
import time
import uuid
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "reports"
api = httpx.Client(base_url="http://127.0.0.1:8077/api/", trust_env=False, timeout=15)


def docker(*args):
    return subprocess.run(
        ["docker", *args],
        cwd=ROOT,
        check=True,
        stdout=subprocess.PIPE,
        text=True,
        timeout=90,
    ).stdout.strip()


def replicas():
    return docker(
        "compose", "ps", "-q", "--status", "running", "nlp-worker"
    ).splitlines()


def scale(n):
    docker(
        "compose",
        "up",
        "-d",
        "--no-deps",
        "--no-recreate",
        "--scale",
        f"nlp-worker={n}",
        "nlp-worker",
    )


def ready(info, n):
    members = info.get("members", [])
    return (
        info.get("state") == "STABLE"
        and len(members) == n
        and all(m["partitions"] for m in members)
        and sorted(p for m in members for p in m["partitions"]) == list(range(8))
    )


def verify(audit, expected, unique, n):
    if any(
        int(audit[k]) != v
        for k, v in {
            "total": expected,
            "first": 1,
            "last": expected,
            "vacancies": unique,
            "workers": n,
        }.items()
    ):
        raise RuntimeError(f"Не совпадают итоги запуска: {audit}")


def read(path):
    return api.get(path).raise_for_status().json()


def wait_group(n, empty=False):
    start = time.monotonic()
    after = read("cluster").get("time", 0)
    while time.monotonic() - start < 70:
        data = read("cluster")
        if (
            data.get("time", 0) > after
            and ready(data, n)
            and (
                not empty
                or data["lag"] == 0
                or all(p["end"] == 0 for p in data["partitions"])
            )
        ):
            return data
        time.sleep(0.5)
    raise RuntimeError(f"Группа из {n} обработчиков не готова: {data}")


def save(report, phase):
    print(phase, flush=True)
    report.update(phase=phase, updated=time.time())
    path = REPORTS / (report["id"] + ".json")
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(report, ensure_ascii=False), encoding="utf8")
    tmp.replace(path)


def experiment(report, n, cycles, failover):
    save(report, f"Подготовка группы · {n}")
    scale(n)
    api.post("scale", json={"count": n}).raise_for_status()
    before = wait_group(n, True)
    victim = None
    if failover:
        victim = replicas()[-1]
    expected = read("stats")["size"] * cycles
    save(report, f"Измерение · {n} обр. · {expected} событий")
    start = time.monotonic()
    run = (
        api.post("start", json={"rate": 5000, "cycles": cycles})
        .raise_for_status()
        .json()
    )
    key = run["run"]

    def sample():
        data = read("stats")
        if data["run"] != key or data["status"] in ("error", "stopped", "stopping"):
            raise RuntimeError("Испытание прервано")
        return data

    def until(count):
        while time.monotonic() - start < 240:
            data = sample()
            if data["total"] >= count:
                return data
            time.sleep(0.25)
        raise TimeoutError("Не все события записаны")

    def mark(title, group, elapsed=0):
        data = sample()
        report["steps"].append(
            {
                "title": title,
                "members": group["members"],
                "lag": group["lag"],
                "total": data["total"],
                "elapsed": round(elapsed, 2),
            }
        )
        save(report, title)
        return data["total"]

    if victim:
        until(1000)
        mark("До отключения", before | {"lag": read("cluster")["lag"]})
        try:
            t = time.monotonic()
            docker("stop", "--time", "12", victim)
            reduced = wait_group(n - 1)
            count = mark("Один контейнер остановлен", reduced, time.monotonic() - t)
            if count + 2000 >= expected:
                raise RuntimeError(
                    "Недостаточно данных для проверки продолжения обработки"
                )
            until(count + 2000)
            mark("Обработка продолжается", read("cluster"))
        finally:
            t = time.monotonic()
            docker("start", victim)
        restored = wait_group(n)
        mark("Группа восстановлена", restored, time.monotonic() - t)
    data = until(expected)
    elapsed = time.monotonic() - start
    group = wait_group(n, True)
    audit = read("audit?run=" + key)
    verify(audit, expected, run["size"], n)
    if data["sent"] != expected:
        raise RuntimeError("Не все отправки подтверждены")
    if victim:
        mark("Очередь обработана", group)
    report["rows"].append(
        {
            "run": key,
            "workers": n,
            "total": expected,
            "seconds": round(elapsed, 2),
            "speed": round(expected / elapsed, 1),
            "p95": audit["p95"],
            "delay": audit["delay"],
            "vacancies": data["vacancies"],
            "lag": group["lag"],
        }
    )
    save(report, f"Проверено · {expected} событий за {elapsed:.2f} с")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["scale", "failover"])
    parser.add_argument(
        "--workers", nargs="+", type=int, choices=range(1, 9), default=[1, 2, 3, 4, 8]
    )
    parser.add_argument(
        "--cycles", nargs="+", type=int, choices=range(1, 21), default=[5]
    )
    args = parser.parse_args()
    initial = len(replicas())
    data = read("stats")
    original_target = data["cluster"]["target"]
    if not initial or data["status"] in ("running", "stopping") or data["pending"]:
        raise RuntimeError("Нужен работающий стенд без активного запуска и очереди")
    REPORTS.mkdir(exist_ok=True)
    report = {
        "id": uuid.uuid4().hex,
        "mode": args.mode,
        "rows": [],
        "steps": [],
        "status": "running",
    }
    try:
        try:
            if args.mode == "scale":
                for cycles in sorted(set(args.cycles)):
                    for n in sorted({1, *args.workers}):
                        experiment(report, n, cycles, False)
            else:
                experiment(report, 3, 20, True)
        finally:
            save(report, "Возврат исходного числа обработчиков")
            scale(initial)
            api.post("scale", json={"count": original_target}).raise_for_status()
            wait_group(min(initial, original_target))
    except BaseException as exc:
        report["status"] = "error"
        save(report, "Прервано · " + str(exc)[:250])
        raise
    report["status"] = "done"
    save(report, "Испытание завершено")


if __name__ == "__main__":
    main()
