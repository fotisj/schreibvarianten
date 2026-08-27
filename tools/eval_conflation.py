"""Measure the conflation key on the attested pairs.

Recall  -- share of real historical/modern pairs that land on the same key.  This is
           the ceiling on retrieval when both sides are conflated.
Collision -- share of distinct modern words that share a key with another distinct
           modern word.  This is the price paid in false matches.
Both are weighted by corpus frequency as well as by type, since a title search meets
common words far more often than rare ones.
"""
from __future__ import annotations

import collections
import sys

from schreibvarianten import _data
from schreibvarianten.conflate import key as _key


def main(morphology: bool = False) -> int:
    key = lambda t: _key(t, morphology=morphology)
    attested = _data.attested()

    hit = miss = 0
    hit_f = miss_f = 0
    examples: list[tuple[str, str]] = []
    for norm, pairs in attested.items():
        for orig, freq in pairs:
            if key(norm) == key(orig):
                hit += 1
                hit_f += freq
            else:
                miss += 1
                miss_f += freq
                if len(examples) < 25 and freq > 20:
                    examples.append((norm, orig))

    total = hit + miss
    print(f"pairs            {total:,}")
    print(f"recall (types)   {hit / total:6.2%}")
    print(f"recall (tokens)  {hit_f / (hit_f + miss_f):6.2%}")

    buckets: dict[str, set[str]] = collections.defaultdict(set)
    for norm in attested:
        buckets[key(norm)].add(norm)
    colliding = sum(len(v) for v in buckets.values() if len(v) > 1)
    print(f"\nmodern types     {len(attested):,}")
    print(f"collision rate   {colliding / len(attested):6.2%}")

    print("\nlargest collision buckets:")
    for k, v in sorted(buckets.items(), key=lambda kv: -len(kv[1]))[:12]:
        print(f"  {k:<18} {sorted(v)[:8]}")

    print("\nmissed pairs (frequent):")
    for norm, orig in examples:
        print(f"  {norm:<20} {orig:<20} {key(norm)!r} != {key(orig)!r}")
    return 0


if __name__ == "__main__":
    sys.exit(main("--morphology" in sys.argv))
