"""Compound splitting against the modern side of the DTA-EC lexicon.

The attested-variant table only knows word types that actually occur in the corpus,
so a word like ``Türschloß`` misses even though both of its members are well
attested.  Splitting it lets each member be historicised on its own evidence.
"""
from __future__ import annotations

import math
import re
from functools import lru_cache

from . import _data

# The stem inventory is in pre-1996 spelling, so a candidate coming from a
# present-day word has to be matched against its Adelung form as well.
_SZ = re.compile(r"ss(?![aeiouäöüy])")

# Linking elements ("Fugenelemente") that may sit between two members.
FUGEN = ("", "s", "es", "n", "en", "er", "ns")

MIN_PART = 3
MAX_PARTS = 4


@lru_cache(maxsize=4096)
def split(word: str) -> tuple[tuple[str, str], ...]:
    """Split lowercase ``word`` into ``((member, fuge), ...)``.

    Returns a single-member split when the word is not decomposable.  The last
    member always carries an empty linking element.  A word that is itself a known
    type is still decomposed if it can be: callers that trust whole-word evidence
    check that themselves, and the long-s rule needs the seams either way.
    """
    stems = _data.stems()
    n = len(word)
    # best[i] = (score, parts) for word[:i]
    best: list[tuple[float, tuple[tuple[str, str], ...]] | None] = [None] * (n + 1)
    best[0] = (0.0, ())

    for end in range(MIN_PART, n + 1):
        for start in range(0, end - MIN_PART + 1):
            head = best[start]
            if head is None or len(head[1]) >= MAX_PARTS:
                continue
            part = word[start:end]
            freq = stems.get(part) or stems.get(_SZ.sub("ß", part))
            if freq is None:
                continue
            gain = len(part) * 2.0 + math.log1p(freq)
            for fuge in FUGEN if end < n else ("",):
                nxt = end + len(fuge)
                if nxt > n or word[end:nxt] != fuge:
                    continue
                if nxt < n and n - nxt < MIN_PART:
                    continue
                score = head[0] + gain - 4.0 - 1.5 * len(fuge)
                cur = best[nxt]
                if cur is None or score > cur[0]:
                    best[nxt] = (score, head[1] + ((part, fuge),))

    result = best[n]
    if result is None or len(result[1]) < 2:
        return ((word, ""),)
    return result[1]
