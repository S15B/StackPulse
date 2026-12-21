import re
from collections import Counter
from itertools import combinations
from statistics import median

from lexicon import PRACTICE


def breakdown(rows, role="", skill="", query="", page=1):
    """Считаем вакансии по последней версии каждого ID, отдельно от событий Kafka."""
    rows = by_role(rows, "")
    roles = Counter(r["role"] for r in rows)
    group = by_role(rows, role)
    tech = Counter(t for r in group for t in dict.fromkeys(r["skills"]))
    low = [r["low"] for r in group if r["low"]]
    histogram = [0] * 5
    for wage in low:
        histogram[min(wage // 50000, 4)] += 1
    summary = None
    if skill and skill != "__empty__":
        selected = [r for r in group if skill in r["skills"]]
        wages = [r["low"] for r in selected if r["low"]]
        summary = {
            "name": skill,
            "count": len(selected),
            "median": median(wages) if wages else None,
            "roles": Counter(r["role"] for r in selected).most_common(3),
        }
    high = [r["high"] for r in group if r.get("high")]
    pairs = Counter(
        pair
        for r in group
        for pair in combinations(sorted(set(r["skills"]) - PRACTICE.keys()), 2)
    )
    result = filtered(group, skill, query)
    page = max(1, min(page, (len(result) + 11) // 12))
    start = (page - 1) * 12
    return {
        "page": page,
        "pairs": [(*pair, n) for pair, n in pairs.most_common(8)],
        "roles": roles.most_common(),
        "count": len(group),
        "total": len(rows),
        "top": tech.most_common(),
        "practices": [k for k in tech if k in PRACTICE],
        "known": sum(bool(r["skills"]) for r in group),
        "low": min(low, default=None),
        "high": max(high, default=None),
        "median": median(low) if low else None,
        "paid": len(low),
        "histogram": histogram,
        "skill_summary": summary,
        "matches": len(result),
        "feed": result[start : start + 12],
    }


def filtered(group, skill, query):
    return [
        r
        for r in group
        if (
            not skill
            or skill in r["skills"]
            or (skill == "__empty__" and not r["skills"])
        )
        and query.strip().casefold() in (r["title"] + " " + r["region"]).casefold()
    ]


def by_region(rows, region):
    return [r for r in rows if r["region"] == region] if region else rows


# Проверяем также старые записи, где название профессии могло быть ошибочным.
OUTSIDE = re.compile(
    r"^(?:(?:главный|старший|ведущий|помощник)\s+)?(?:врач|учитель|преподаватель|педагог|тьютор|библиотекарь|"
    r"фельдшер|методист|доцент|фармацевт|экономист|маркетолог|финансовый аналитик|"
    r"аналитик (?:валютного риска|отдела продаж)|руководитель (?:тестирования маркетинговых гипотез|группы вирусных векторов)|"
    r"руководитель (?:направления (?:по рыночным рискам|рыночной аналитики)|"
    r"по агрегированным рискам|проекта по рискам финансовых рынков)|"
    r"бухгалтер|медицинский оптик|кассир|продавец|грузчик|мерч[еа]ндайзер|охранник|налоговый инспектор|"
    r"заместитель главного врача)\b",
    re.IGNORECASE,
)


def is_it(row):
    return (
        bool(row["role"])
        and row["role"] not in {"Вне ИТ", "Другое", "Программист ЧПУ", "Обучение ИТ"}
        and not OUTSIDE.search(row.get("title", "").strip())
    )


def by_role(rows, role):
    return [r for r in rows if is_it(r) and (not role or r["role"] == role)]
