"""Stage A: current spelling -> the Duden orthography of 1902-1996.

The historical evidence and the 19th-century rules both live in that older state of
the language, so anything coming from a present-day text has to be moved there first.
Three things happen: lexical reversals (``rau`` -> ``rauh``), the Adelung ss/ß rule
(``Kuss`` -> ``Kuß``), and the reduction of three identical consonants at a compound
seam (``Schifffahrt`` -> ``Schiffahrt``).
"""
from __future__ import annotations

import re

from . import _data, compound

# ``ss`` after a short vowel was written ``ß`` whenever the s-sound closed the
# syllable, i.e. at the end of a word or before a consonant.  Between two vowels the
# doubled s stayed (Wasser, Küsse) -- which is exactly the complement of this pattern.
_SS = re.compile(r"ss(?![aeiouäöüy])")

# Loans whose ``ss`` is not the German fortis-s and never took ``ß``.
_SS_EXCEPTIONS = frozenset(
    {"ass", "boss", "business", "dress", "express", "fitness", "gloss", "stewardess",
     "miss", "espresso", "jazz"}
)

# ``s`` is left out on purpose: three s at a seam were not reduced but written ßs
# (Schluss + strich -> Schlußstrich), which the ss/ß rule below produces by itself.
_TRIPLE = re.compile(r"([bcdfglmnprtz])\1\1")


def _apply_sz(word: str) -> str:
    if word in _SS_EXCEPTIONS:
        return word
    # An ss straddling a compound seam is two separate s (Hausschlüssel), so the
    # rule has to run inside each member rather than over the whole string.
    parts = compound.split(word)
    if len(parts) == 1:
        return _SS.sub("ß", word)
    return "".join(_SS.sub("ß", part) + fuge for part, fuge in parts)


def _reduce_triples(word: str) -> str:
    prev = None
    while prev != word:
        prev = word
        word = _TRIPLE.sub(lambda m: m.group(1) * 2, word, count=1)
    return word


def _lexical(word: str) -> tuple[str, str | None]:
    table = _data.prereform()
    hit = table.get(word)
    if hit is not None:
        return hit[0], hit[1]
    # Compound members: rewrite a known lexical item at either edge.
    for modern, (old, note) in table.items():
        if len(modern) < 5 or len(word) <= len(modern):
            continue
        if word.startswith(modern):
            return old + word[len(modern):], note
        if word.endswith(modern):
            return word[: -len(modern)] + old, note
    return word, None


def to_pre1996(word: str) -> tuple[str, tuple[str, ...]]:
    """Return the pre-1996 spelling of lowercase ``word`` plus the ids of rules applied."""
    applied: list[str] = []

    word, note = _lexical(word)
    if note:
        applied.append(note)

    reduced = _reduce_triples(word)
    if reduced != word:
        applied.append("triple_consonant")
        word = reduced

    with_sz = _apply_sz(word)
    if with_sz != word:
        applied.append("adelung_sz")
        word = with_sz

    return word, tuple(applied)
