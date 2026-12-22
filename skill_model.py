"""Прогноз меток навыков независимо от статистики явных упоминаний."""

import itertools
import json
import re
from functools import lru_cache
from pathlib import Path

from lexicon import TECH, clauses, extract

TOKEN = re.compile(r"(?u)\.net\b|\w+(?:[./-]\w+)*(?:\+\+|#)?")


def features(title, text):
    words = TOKEN.findall((title + " " + text).casefold())
    return sorted(
        set(words)
        | {a + " " + b for a, b in itertools.pairwise(words)}
        | {"@" + name for name in extract(title, text)}
    )


@lru_cache
def load_skills():
    return json.loads(
        (Path(__file__).parent / "data" / "skill_weights.json").read_text(
            encoding="utf8"
        )
    )


def predict_skills(title, text, weights=None):
    labels, bias, terms = load_skills() if weights is None else weights
    scores = bias.copy()
    for token in features(title, text):
        for j, value in terms.get(token, ()):
            scores[j] += value
    return [label for label, score in zip(labels, scores) if score > 0]


# Учитываем варианты названий, не дублируя их в списке.
ALIASES = {
    "Vue.js": "Vue",
    "Express": "Express.js",
    "Битрикс24": "Битрикс",
    "Group Policy": "GPO",
    "Microsoft Exchange": "Exchange",
    "1С-Битрикс": "Битрикс",
    "1С:ERP": "ERP",
    "1С:ЗУП": "ЗУП",
    "1С:УПП": "УПП",
}


@lru_cache(maxsize=512)
def literal(name):
    return re.compile(r"(?<!\w)" + re.escape(name) + r"(?!\w)", re.IGNORECASE)


KNOWN = {k.casefold(): k for k in TECH}


def model_names():
    return {
        ALIASES.get(label, KNOWN.get(label.casefold(), label))
        for label in load_skills()[0]
    }


def skill_evidence(title, text, weights=None):
    evidence = extract(title, text).copy()
    for label in predict_skills(title, text, weights):
        name = ALIASES.get(label, KNOWN.get(label.casefold(), label))
        if name in evidence or label in TECH:
            continue
        # Предположение без подтверждения в тексте не попадает в аналитику.
        for source, value in (("Название", title), ("Описание", text)):
            match = next(
                (m for part in clauses(value) if (m := literal(label).search(part))),
                None,
            )
            if match:
                evidence[name] = {
                    "source": source,
                    "phrase": match.group(),
                    "kind": "Технология",
                }
                break
    return evidence
