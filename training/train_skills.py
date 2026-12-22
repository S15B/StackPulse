"""Обучение независимых линейных классификаторов навыков на общей матрице."""

import argparse
import json
from collections import Counter
from pathlib import Path

import numpy as np
from sklearn.feature_extraction.text import CountVectorizer
from sklearn.metrics import precision_recall_fscore_support
from sklearn.preprocessing import MultiLabelBinarizer
from sklearn.svm import LinearSVC

from core import clean
from lexicon import PRACTICE, TECH, extract
from skill_model import features, predict_skills, skill_evidence

from .corpus import split


def metrics(y, p):
    precision, recall, f1, _ = precision_recall_fscore_support(
        y, p, average="micro", zero_division=0
    )
    return {
        "precision": float(precision),
        "recall": float(recall),
        "micro_f1": float(f1),
    }


def train(path):
    rows, _, tr, te = split(path)
    counts = Counter(name for i in tr for name in set(rows[i]["skills"] or []))
    labels = sorted(name for name, n in counts.items() if n >= 20)
    selected = set(labels)
    binarizer = MultiLabelBinarizer(classes=labels).fit([[]])

    def encode(groups):
        return binarizer.transform([selected.intersection(group) for group in groups])

    def docs(indices):
        return [(rows[i]["title"], clean(rows[i]["text"])) for i in indices]

    def targets(indices):
        return encode(rows[i]["skills"] or [] for i in indices)

    vector = CountVectorizer(analyzer=lambda x: features(*x), binary=True, min_df=3)
    x = vector.fit_transform(docs(tr)).astype(float).tocsc()
    y = targets(tr)
    names = vector.get_feature_names_out()
    terms = {}
    bias = []
    test = docs(te)
    xt = vector.transform(test)
    predictions = []
    for j in range(len(labels)):
        clf = LinearSVC(
            C=0.1, penalty="l1", dual=False, random_state=42, tol=0.01, max_iter=5000
        ).fit(x, y[:, j])
        bias.append(float(clf.intercept_[0]))
        for idx in np.flatnonzero(clf.coef_[0]):
            terms.setdefault(str(names[idx]), []).append([j, float(clf.coef_[0, idx])])
        predictions.append(clf.predict(xt))
    weights = [labels, bias, terms]
    truth = targets(te)
    predicted = encode(predict_skills(*r, weights) for r in test)
    if not np.array_equal(predicted, np.array(predictions).T):
        raise RuntimeError("Прогноз после экспорта не совпал со sklearn")
    baseline = encode(extract(*r) for r in test)
    common = [j for j, name in enumerate(labels) if name in TECH or name in PRACTICE]
    report = {
        "train": len(tr),
        "test": len(te),
        "labels": len(labels),
        "minimum": 20,
        "test_labels": int(truth.sum()),
        "all_test_labels": sum(len(set(rows[i]["skills"] or [])) for i in te),
        "dictionary": metrics(truth, baseline),
        "model": metrics(truth, predicted),
        "combined": metrics(truth, encode(skill_evidence(*r, weights) for r in test)),
        "common_labels": len(common),
        "common_dictionary": metrics(truth[:, common], baseline[:, common]),
        "common_model": metrics(truth[:, common], predicted[:, common]),
    }
    print(report)
    Path("data/skill_weights.json").write_text(
        json.dumps(weights, ensure_ascii=False, separators=(",", ":")), encoding="utf8"
    )
    Path(__file__).with_name("skill_quality.json").write_text(
        json.dumps(report, indent=2), encoding="utf8"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("source")
    train(parser.parse_args().source)
