"""Обучение на разметке ru-it-vacancies и подготовка отдельной выборки для демонстрации."""

import argparse
import gzip
import json
import re
from pathlib import Path

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics import confusion_matrix, f1_score
from sklearn.svm import LinearSVC

from core import ROLE_TOKEN, classify, clean, document, model, predict, salary
from skill_model import skill_evidence

from .corpus import split


def label(role):
    return {
        "non_it": "Вне ИТ",
        "developer_1c": "Разработчик 1С",
        "ml_engineer": "ML-инженер",
        "data_scientist": "ML-инженер",
        "data_engineer": "Инженер данных",
        "backend": "Backend",
        "frontend": "Frontend",
        "devops": "DevOps",
        "data_analyst": "Аналитик данных",
        "system_analyst": "Системный аналитик",
        "business_analyst": "Бизнес-аналитик",
        "support": "Техническая поддержка",
        "security": "Информационная безопасность",
        "sysadmin": "Системный администратор",
        "qa": "QA-инженер",
        "software_engineer": "Разработка",
        "embedded": "Встраиваемые системы",
        "designer": "Дизайнер",
        "manager": "Управление ИТ",
        "mobile": "Мобильная разработка",
        "fullstack": "Fullstack",
    }.get(role, "Другое")


# Для уточнённых профессий в исходном наборе есть только родительская категория.
parents = {
    **{
        k: "Другое"
        for k in [
            "Обучение ИТ",
            "ИТ-консультант",
            "ИТ-специалист общего профиля",
        ]
    },
    "Менеджер продукта": "Управление ИТ",
    "Администратор БД": "Системный администратор",
    "Сетевой инженер": "Системный администратор",
    "Специалист по применению ИИ": "ML-инженер",
    "Data Scientist": "ML-инженер",
    "MLOps": "DevOps",
    "Технический писатель": "Другое",
    "Промышленная автоматизация": "Разработка",
    "Архитектор": "Другое",
    "Консультант 1С": "Другое",
    "Программист ЧПУ": "Разработка",
    "Руководитель проекта": "Управление ИТ",
}


def base_role(r):
    role = classify(r)
    return parents.get(role, role)


def evaluate(rows, train, test):
    labels = model()[0]
    expected = [label(rows[i]["role"]) for i in test]

    def metrics(predictor):
        forecasts = [predictor(rows[i]) for i in test]
        return {
            "matrix": confusion_matrix(expected, forecasts, labels=labels).tolist(),
            "macro": round(f1_score(expected, forecasts, average="macro"), 6),
        }

    demo = json.loads(gzip.decompress(Path("data/demo.json.gz").read_bytes()))
    report = {
        "train": len(train),
        "test": len(test),
        "labels": labels,
        "linear": metrics(predict),
        "combined": metrics(base_role),
        "demo": len(demo),
        "known": sum(bool(skill_evidence(r["title"], r["text"])) for r in demo),
    }
    Path(__file__).with_name("quality.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf8"
    )
    print(
        "macro-F1",
        report["combined"]["macro"],
        "LinearSVC",
        report["linear"]["macro"],
        "known",
        report["known"],
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("source")
    parser.add_argument(
        "--evaluate-only",
        action="store_true",
        help="Оценить сохранённую модель без переобучения",
    )
    args = parser.parse_args()
    rows = []
    source, _, train, test = split(args.source)
    for x in source:
        if not x["title"] or not x["text"] or not x["role"]:
            continue
        rows.append(
            {
                "id": x["vacancy_id"],
                "title": x["title"],
                "text": clean(x["text"]),
                "low": salary(x["stated_salary_from"]),
                "high": salary(x["stated_salary_to"]),
                "url": x["url"] or "",
                "region": x["region"] or "—",
                "date": str(x["published_date"]),
                "role": x["role"],
            }
        )
    if not args.evaluate_only:
        docs = [document(r) for r in rows]
        tf = TfidfVectorizer(
            token_pattern=ROLE_TOKEN, max_features=8500, min_df=4, sublinear_tf=True
        )
        X = tf.fit_transform([docs[i] for i in train])
        clf = LinearSVC(random_state=42, class_weight="balanced").fit(
            X, [label(rows[i]["role"]) for i in train]
        )
        weights = {
            w: [round(tf.idf_[j], 6), *clf.coef_[:, j].round(6).tolist()]
            for w, j in tf.vocabulary_.items()
        }
        Path("data/model.json").write_text(
            json.dumps(
                [clf.classes_.tolist(), clf.intercept_.tolist(), weights],
                ensure_ascii=False,
                separators=(",", ":"),
            ),
            encoding="utf8",
        )
        demo = []
        for i in sorted(test, key=lambda j: rows[j]["date"]):
            r = rows[i].copy()
            if r.pop("role") == "non_it":
                continue
            if re.search(r"@|https?:|(?:\d[ ()\-]*){9}", document(r)):
                continue
            demo.append(r)
        Path("data/demo.json.gz").write_bytes(
            gzip.compress(json.dumps(demo, ensure_ascii=False).encode(), mtime=0)
        )
        print("demo", len(demo))
    evaluate(rows, train, test)


if __name__ == "__main__":
    main()
