"""Локальный поиск кандидатов в словарь. Никаких изменений рабочего словаря."""

import argparse
import json
import re
from collections import Counter, defaultdict

from sklearn.feature_extraction.text import TfidfVectorizer

from lexicon import skills

from .corpus import split


def discover(path, minimum, limit):
    rows, groups, train, _ = split(path)
    docs = {}
    counts = Counter()
    for i in train:
        if rows[i]["role"] == "non_it":
            continue
        counts[rows[i]["role"]] += 1
        docs.setdefault(groups[i], rows[i])
    sample = list(docs.values())
    texts = [r["text"] for r in sample]
    annotated = Counter()
    for row in sample:
        # Подсказкам из внешней разметки доверяем лишь при буквальном совпадении в тексте.
        for term in set(row.get("skills") or []):
            if re.search(
                r"(?<!\w)" + re.escape(term) + r"(?!\w)", row["text"], re.IGNORECASE
            ):
                annotated[term.lower()] += 1
    vec = TfidfVectorizer(
        token_pattern=r"(?u)(?<!\w)[a-zа-яё][\w#+]*(?:[./-]\w+)*(?!\w)",
        ngram_range=(1, 3),
        min_df=minimum,
        sublinear_tf=True,
    )
    matrix = vec.fit_transform(texts)
    words = vec.get_feature_names_out()
    groups_by_role = defaultdict(list)
    for i, row in enumerate(sample):
        groups_by_role[row["role"]].append(i)
    print(
        json.dumps(
            {
                "train_it": sum(counts.values()),
                "unique_descriptions": len(sample),
                "terms": len(words),
            }
        )
    )
    for role, indices in sorted(groups_by_role.items()):
        group = matrix[indices]
        freq = group.getnnz(axis=0)
        scores = group.sum(axis=0).A1
        candidates = []
        for j in freq.nonzero()[0]:
            word = str(words[j])
            if freq[j] < minimum or len(word) < 3:
                continue
            if not (
                annotated[word]
                or re.fullmatch(r"[a-z][a-z0-9+#./-]+", word)
                or re.match(
                    r"(?:настройк|администрир|анализ|тестирован|управлен|проектирован|разработк|мониторинг|обработк|ведение|защит|сопровожд|моделир|поддержк)\w* ",
                    word,
                )
            ):
                continue
            if re.search(r" (?:и|на|для|с|в|от|к|по|при|из)$", word):
                continue
            if word in {
                "server",
                "active",
                "directory",
                "core",
                "framework",
                "project",
                "net",
                "office",
                "review",
                "service",
                "desk",
                "power",
                "use",
                "code",
                "user",
                "microsoft",
                "development",
                "data",
                "web",
                "cloud",
                "design",
                "software",
                "management",
                "version",
                "developer",
                "system",
                "engineering",
                "experience",
                "with",
                "for",
                "the",
                "and",
            }:
                continue
            if skills(word):
                continue
            candidates.append(
                (scores[j] * (2 if annotated[word] else 1), word, int(freq[j]))
            )
        print(
            json.dumps(
                {
                    "role": role,
                    "candidates": [
                        {"name": w, "documents": n}
                        for _, w, n in sorted(candidates, reverse=True)[:limit]
                    ],
                },
                ensure_ascii=False,
            )
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path")
    parser.add_argument("--minimum", type=int, default=3)
    parser.add_argument("--limit", type=int, default=12)
    args = parser.parse_args()
    discover(args.path, args.minimum, args.limit)
