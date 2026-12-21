"""Одинаковое разделение корпуса для обучения и поиска терминов."""

import re

import pyarrow.parquet as pq
from sklearn.model_selection import GroupShuffleSplit

from core import clean


def split(path):
    rows = [
        r
        for r in pq.read_table(path).to_pylist()
        if r["title"] and r["text"] and r["role"]
    ]
    groups = [re.sub(r"\s+", " ", clean(r["text"]).lower()).strip() for r in rows]
    train, test = next(
        GroupShuffleSplit(n_splits=1, test_size=0.22, random_state=42).split(
            rows, groups=groups
        )
    )
    return rows, groups, train, test
