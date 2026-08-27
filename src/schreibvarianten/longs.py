"""Stage C: the long s.

Until the abandonment of Fraktur, round ``s`` stood at the end of a word and at the
end of a word component; everywhere else the letter was the long s. Knowing where the
components end is therefore the whole problem, which is why the boundaries are handed
in by the caller rather than guessed here.
"""
from __future__ import annotations

LONG_S = "ſ"

# Suffixes that behave like a word component for the purpose of the s rule
# (Haeuschen, Weisheit, Ausdruck keep the round s in front of them).
_SUFFIXES = (
    "chen", "lein", "lich", "heit", "keit", "schaft", "sam", "bar", "los", "haft",
    "tum", "voll", "weise", "artig", "maessig",
)


# Inflectional endings that may follow a derivational suffix.
_INFLECTION = ("", "e", "en", "er", "es", "em", "s", "n", "ste", "sten")


def component_ends(word: str, boundaries: frozenset[int] = frozenset()) -> set[int]:
    """Indices in ``word`` at which a word component ends (exclusive)."""
    ends = {len(word)} | set(boundaries)
    for suffix in _SUFFIXES:
        idx = word.find(suffix, 1)
        while idx > 0:
            rest = word[idx + len(suffix):]
            # Only a suffix that really closes the word (bar an inflectional ending)
            # marks a boundary; otherwise it is an accidental letter sequence.
            if rest in _INFLECTION:
                ends.add(idx)
            idx = word.find(suffix, idx + 1)
    return ends


def apply(word: str, ends: set[int] | frozenset[int]) -> str:
    """Rewrite ``word`` with long s where the Fraktur convention requires it.

    ``ends`` are the indices at which a word component ends, as returned by
    :func:`component_ends` for the *modern* form and projected onto ``word``.
    """
    ends = set(ends) | {len(word)}
    out: list[str] = []
    for i, ch in enumerate(word):
        if ch != "s":
            out.append(ch)
            continue
        # A round s closes a word component; anywhere inside one it is the long s.
        if (i + 1) in ends or word[i + 1 : i + 2] == "-":
            out.append("s")
        else:
            out.append(LONG_S)
    return "".join(out)
