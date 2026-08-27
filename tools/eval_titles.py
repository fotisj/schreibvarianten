"""Title-level evaluation of TitleIndex.

The per-word collision rate of the morphological key looks alarming on its own, but a
title is several words and all of them have to agree.  This measures what actually
matters: given a haystack of historical titles and a query in modern spelling, does
the right one come back first?

Title pairs are synthesised from the attested lexicon.  A "historical title" is a run
of words drawn from the historical side; the query is the same run on the modern
side.  Distractor titles are drawn independently, so the haystack is full of the same
vocabulary -- a harder test than a random one.
"""
from __future__ import annotations

import random
import sys

from schreibvarianten import TitleIndex, _data

FUNCTION_WORDS = ["der", "die", "das", "und", "von", "in", "des", "eines", "aus", "im"]


def build(seed: int = 20, n_titles: int = 4000, n_queries: int = 600):
    rng = random.Random(seed)
    attested = _data.attested()
    # Only types that actually differ historically make this a real test.
    interesting = [
        (norm, pairs[0][0])
        for norm, pairs in attested.items()
        if len(norm) > 3 and pairs and pairs[0][0] != norm
    ]
    plain = [norm for norm, pairs in attested.items() if len(norm) > 3]
    rng.shuffle(interesting)
    rng.shuffle(plain)

    pairs = []
    for i in range(n_titles):
        length = rng.choice([2, 3, 3, 4, 4, 5, 6])
        modern, historical = [], []
        for j in range(length):
            if rng.random() < 0.3:
                w = rng.choice(FUNCTION_WORDS)
                modern.append(w)
                historical.append(w)
            else:
                norm, orig = interesting[(i * 7 + j * 13) % len(interesting)]
                modern.append(norm)
                historical.append(orig)
        pairs.append((" ".join(modern), " ".join(historical)))

    index = TitleIndex()
    for _, hist in pairs:
        index.add(hist)
    queries = [pairs[i] for i in rng.sample(range(len(pairs)), n_queries)]
    return index, queries


def main() -> int:
    index, queries = build()
    print(f"haystack {len(index):,} historical titles, {len(queries)} queries\n")

    top1 = top5 = zero = 0
    levels: dict[str, int] = {}
    misses: list[tuple[str, str]] = []
    for modern, historical in queries:
        found = index.find(modern, limit=5)
        if not found:
            zero += 1
            if len(misses) < 8:
                misses.append((modern, historical))
            continue
        if found[0].title == historical:
            top1 += 1
            levels[found[0].level] = levels.get(found[0].level, 0) + 1
        elif any(m.title == historical for m in found[:5]):
            top5 += 1
        elif len(misses) < 8:
            misses.append((modern, historical))

    n = len(queries)
    print(f"correct at rank 1   {top1 / n:6.2%}")
    print(f"correct in top 5    {(top1 + top5) / n:6.2%}")
    print(f"nothing returned    {zero / n:6.2%}")
    print(f"\nrank-1 matches by pass: {levels}")
    if misses:
        print("\nfailures:")
        for modern, historical in misses:
            print(f"  query {modern!r}\n  gold  {historical!r}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
