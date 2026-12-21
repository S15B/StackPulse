"""Проверка работающего локального стенда после запуска Docker Compose."""

import argparse
import csv
import io
import time

import httpx


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--workers", type=int, required=True)
    args = parser.parse_args()
    with httpx.Client(base_url="http://127.0.0.1:8077/api/", trust_env=False) as api:
        started = time.monotonic()
        run = (
            api.post("start", json={"mode": "replay", "rate": 5000, "cycles": 5})
            .raise_for_status()
            .json()
        )
        expected = run["size"] * 5
        while time.monotonic() - started < 120:
            time.sleep(0.25)
            s = api.get("stats").raise_for_status().json()
            if s["run"] != run["run"] or s["status"] in ["stopped", "error"]:
                raise RuntimeError(s["status"])
            if s["total"] == expected and s["sent"] == expected:
                elapsed = time.monotonic() - started
                print(
                    f"{s['total']} событий, {s['vacancies']} вакансий, {len(s['workers'])} обработчиков, {elapsed:.2f} с, {expected / elapsed:.0f} событий/с, задержка {s['latency']} мс"
                )
                if (
                    len(s["workers"]) != args.workers
                    or s["vacancies"] != run["size"]
                    or not s["top"]
                ):
                    raise RuntimeError("Проверьте распределение и результаты NLP")
                params = {"run": s["run"], "total": s["total"]}
                loads = s["loads"]
                if sum(int(w["n"]) for w in loads) != expected or {
                    part for w in loads for part in w["partitions"]
                } != set(range(8)):
                    raise RuntimeError("Не совпадают разделы или суммы по обработчикам")
                runs = api.get("history").raise_for_status().json()
                if not any(
                    r["run"] == s["run"]
                    and r["total"] == expected
                    and r["vacancies"] == run["size"]
                    for r in runs
                ):
                    raise RuntimeError("Запуск не найден в истории")
                filters = {
                    **params,
                    "role": "Разработчик 1С",
                    "skill": "SQL",
                    "compare": "ML-инженер",
                }
                comparison = api.get("market", params=filters).raise_for_status().json()
                if (
                    comparison["comparison"]["count"] != 6
                    or ["Python", 5] not in comparison["comparison"]["top"]
                    or comparison["count"] != 99
                    or ["1С", "ERP", 30] not in comparison["pairs"]
                ):
                    raise RuntimeError(
                        "Проверьте сравнение и совместные упоминания в контрольном архиве"
                    )
                body = api.get("export", params=filters).raise_for_status().content
                data = list(
                    csv.reader(io.StringIO(body.decode("utf-8-sig")), delimiter=";")
                )
                if (
                    len(data) != 13
                    or data[0][6:] != ["Навыки"]
                    or any(
                        r[3] != "Разработчик 1С" or "SQL" not in r[6].split(", ")
                        for r in data[1:]
                    )
                ):
                    raise RuntimeError("Нарушена фильтрация CSV")
                for role in ["Разработчик 1С", "ML-инженер"]:
                    m = (
                        api.get("market", params={**params, "role": role})
                        .raise_for_status()
                        .json()
                    )
                    if (
                        not m["top"]
                        or not m["count"]
                        or m["total"] != 1867
                        or any(r in ("Вне ИТ", "Другое") for r, _ in m["roles"])
                    ):
                        raise RuntimeError("Нарушена группировка по профессиям")
                    skill, n = m["top"][0]
                    subset = (
                        api.get(
                            "market", params={**params, "role": role, "skill": skill}
                        )
                        .raise_for_status()
                        .json()
                    )
                    if subset["matches"] != n or any(
                        r["role"] != role or skill not in r["skills"]
                        for r in subset["feed"]
                    ):
                        raise RuntimeError("Не совпадают навыки и вакансии")
                    card = (
                        api.get(
                            "detail",
                            params={"run": s["run"], "uid": subset["feed"][0]["id"]},
                        )
                        .raise_for_status()
                        .json()
                    )
                    if not card["text"] or card["role"] != role:
                        raise RuntimeError("Неверная карточка")
                    if (
                        sorted(card["evidence"]) != card["skills"]
                        or {"required", "optional"} & card.keys()
                    ):
                        raise RuntimeError("Нарушен единый список навыков")
                    print(role, m["count"], skill, n)
                return
        raise TimeoutError("Не все события обработаны за две минуты")


if __name__ == "__main__":
    main()
