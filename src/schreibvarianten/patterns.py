"""Query expansion: a modern title in, one regex per title word out.

The library's job stops at orthography.  It says how each word of a title could have
been spelled between 1780 and 1920; it takes no view on which words are worth
searching for, how far apart they may sit on the page, or what counts as a hit.  That
is the caller's search strategy, and keeping it out here means it can be tuned against
a real reference work without touching any of the spelling rules.

    >>> [t.pattern for t in query_tokens("Das Schloss der Lust")]
    ['das', '[sſ]chlo(?:ß|[sſ][sſ])', 'der', 'lu[sſ]t']

Patterns are lowercase and expect ``re.IGNORECASE``.  They are plain ``re`` syntax
with nothing that would break under PCRE, and every one of them is safe to embed in a
larger expression -- literals come back escaped.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache
from math import log

from . import _data, compound
from .core import Generator, _project
from .prereform import to_pre1996

__all__ = ["Token", "query_tokens", "LEVELS"]

LEVELS = ("tight", "balanced", "loose")

# Optional inflectional endings.  Deliberately not on by default: in a bibliography
# the ending can be the whole point -- "Die Leiden des jungen Werthers" is the 1774
# text and "... des jungen Werther" a later one -- so absorbing it can merge works
# that a bibliography is at pains to keep apart.
_INFLECTION = r"(?:e[nrms]?|s|n)?"

_SEAM = r"[-­\s]?"

# Sequence -> what it may look like on a 19th-century page.  The third column is the
# extra latitude taken at the "loose" level, where the point is to match spellings no
# rule predicted rather than to keep the noise down.
_ALTERNATIONS: tuple[tuple[str, str, str | None], ...] = (
    # Longer sequences first: sch/ch protect their c, ei/ie must beat bare e and i.
    ("sch", "[sſ]ch", None),
    ("ch", "ch", None),
    ("ß", "(?:ß|[sſ][sſ])", None),
    ("th", "th", "th?"),
    ("ei", "ei", "e[iy]"),
    ("ie", "ie", "ie?"),
    ("ck", "ck", "c?k"),
    ("s", "[sſ]", None),
    ("ä", "(?:ä|ae)", None),
    ("ö", "(?:ö|oe)", None),
    ("ü", "(?:ü|ue)", None),
    ("t", "t", "th?"),
    ("y", "y", "[yi]"),
    # Both members of each pair below compile to the same alternation on purpose, so
    # that Elefant and Elephant, Kultur and Cultur collapse to one branch instead of
    # two that say the same thing.
    ("ph", "ph", "(?:f|ph)"),
    ("f", "f", "(?:f|ph)"),
    ("k", "k", "[kc]"),
    ("c", "c", "[kc]"),
    ("z", "z", "[zc]"),
)

_VOWELS = "aeiouäöü"
_MAX_FREQ_CACHE: list[float] = []


@dataclass(frozen=True)
class Token:
    """One word of the query, with the shapes it may take on the page."""

    source: str
    pattern: str
    varies: bool
    weight: float

    def __str__(self) -> str:  # pragma: no cover - convenience
        return self.pattern


def _compile_form(form: str, *, loose: bool, seams: frozenset[int]) -> str:
    """Turn one historical spelling into a regex that also admits its neighbours."""
    out: list[str] = []
    i = 0
    while i < len(form):
        if i in seams and out:
            out.append(_SEAM)
        # A doubled s is the fortis-s and may stand as ß, but only where the s-sound
        # closes the syllable; between vowels it never was (Renaissance, Wasser).
        # Checked ahead of the table, which would otherwise match the first s alone.
        if form.startswith("ss", i) and not form.startswith("sch", i):
            after = form[i + 2 : i + 3]
            closes = not after or after not in _VOWELS
            # Spelled exactly as the ß branch of the table, so that Schloß and
            # Schloss collapse to one alternative instead of two identical ones.
            out.append("(?:ß|[sſ][sſ])" if closes else "[sſ][sſ]")
            i += 2
        else:
            for seq, tight, wide in _ALTERNATIONS:
                if form.startswith(seq, i):
                    out.append(wide if (loose and wide) else tight)
                    i += len(seq)
                    break
            else:
                out.append(re.escape(form[i]))
                i += 1
        # A vowel could be followed by a lengthening h that modern spelling dropped
        # (rauh, Rath, Noth).  It only ever lengthened a syllable, so it belongs
        # before a consonant or at the end of the word, never before another vowel,
        # and never where an h already stands.
        # An empty slice is "in" every string, so the end of the word has to be
        # tested for explicitly rather than falling out of the membership check.
        nxt = form[i : i + 1]
        if loose and form[i - 1] in _VOWELS and nxt != "h" and (not nxt or nxt not in _VOWELS):
            out.append("h?")
    return "".join(out)


def _weight(word: str) -> float:
    """How much of an anchor this word is: 0 for der/die/das, 1 for a rare name.

    Straight inverse document frequency over the corpus the lexicon was mined from.
    A word the corpus has never seen is treated as maximally distinctive, which is
    the right guess for the proper nouns that titles are full of.
    """
    freqs = _frequencies()
    if not _MAX_FREQ_CACHE:
        _MAX_FREQ_CACHE.append(float(max(freqs.values())))
    ceiling = _MAX_FREQ_CACHE[0]
    freq = freqs.get(word.lower())
    if not freq:
        return 1.0
    return max(0.0, min(1.0, log(ceiling / freq) / log(ceiling)))


@lru_cache(maxsize=1)
def _frequencies() -> dict[str, int]:
    """Corpus frequency per modern type.

    Taken from the attested pairs rather than the compound-stem table, which drops
    everything under three letters and would leave ``zu`` and ``in`` looking like the
    rarest words in the language.
    """
    return {
        norm: sum(freq for _, freq in pairs)
        for norm, pairs in _data.attested().items()
    }


def query_tokens(
    title: str,
    *,
    level: str = "balanced",
    inflection: bool = False,
    hyphen: bool = True,
    period: tuple[int, int] | None = None,
) -> list[Token]:
    """Expand a modern title into one regex per word, in the original order.

    ``level`` trades precision for recall:

    ``tight``
        Only what the corpus attests -- for the whole word, or composed from compound
        members that are each attested -- plus the typographic givens (long s, ß for
        ss).  Fewest false hits, and nothing that rests on a rule.
    ``balanced``
        Also the rule-derived spellings -- Latinate c for k, -iren for -ieren, ey for
        ei, th for t on the stems that took it.  The default.
    ``loose``
        Additionally lets every t, k, z, f, ei and vowel vary wherever it structurally
        could, whether or not anything attests it.  Use when a title is not turning up
        and you would rather sift false positives than miss it.

    ``inflection`` allows a trailing inflectional ending.  Off by default, because in
    a bibliography that ending may distinguish two versions of a text rather than two
    spellings of one.

    ``hyphen`` lets a compound be split by a hyphen or a line break at seams that can
    be identified (``Thür-Schloß``).
    """
    if level not in LEVELS:
        raise ValueError(f"level must be one of {LEVELS}, not {level!r}")

    gen = Generator(
        period=period or (1780, 1920),
        min_freq=1,
        max_variants=24,
        include_identity=True,
    )
    loose = level == "loose"

    tokens: list[Token] = []
    for word in title.split():
        # Punctuation inside a word is dropped rather than matched: a title is quoted
        # with wildly varying pointing, and a full stop or comma carries nothing.
        # Hyphens and apostrophes stay, since they are part of the word.
        head = "".join(c for c in word if c.isalpha() or c in "-'’")
        if not any(c.isalpha() for c in head):
            continue
        low = head.lower()
        base, _ = to_pre1996(low)

        if level == "tight":
            # Corpus evidence only -- either for the whole word, or composed from
            # members that are each attested.  No rule-derived guesses.
            forms = {
                v.form.lower()
                for v in gen.variants(head)
                if v.attested and v.source in ("lexicon", "compound")
            }
        else:
            forms = {v.form.lower() for v in gen.variants(head)}
        # Both the pre-1996 base and the word exactly as given: the reform spelling is
        # what stands in the later volumes of a reference work, and the pattern has to
        # keep matching it (rau as well as rauh).
        forms.add(base)
        forms.add(low)
        if not inflection:
            forms = {f for f in forms if not _only_inflection(base, f)}

        seams = frozenset(_boundaries(base)) if hyphen else frozenset()
        compiled = {
            _compile_form(f, loose=loose, seams=_project(base, f, seams)) for f in forms
        }
        pattern = (
            next(iter(compiled))
            if len(compiled) == 1
            else "(?:" + "|".join(sorted(compiled)) + ")"
        )
        if inflection:
            pattern += _INFLECTION

        tokens.append(
            Token(
                source=word,
                pattern=pattern,
                varies=pattern != re.escape(low),
                # The stem table is in pre-1996 spelling, so the frequency has to be
                # looked up under the base form or every ss-word reads as unknown.
                weight=round(_weight(base), 3),
            )
        )
    return tokens


_ENDINGS = frozenset({"s", "es", "e", "en", "n", "m", "em", "er", "ern", "ns"})


def _only_inflection(base: str, form: str) -> bool:
    """True if ``form`` differs from ``base`` by nothing but an inflectional ending.

    The corpus contains such pairs (jungen/jungens, Wachstum/Wachsthume) and they are
    real, but they are not spelling variants, and in a bibliography the ending can be
    what separates two versions of a work.  So they stay out unless asked for.
    """
    if form == base:
        return False
    longer, shorter = (form, base) if len(form) > len(base) else (base, form)
    return longer.startswith(shorter) and longer[len(shorter):] in _ENDINGS


def _boundaries(word: str) -> set[int]:
    """Compound seams solid enough to allow a hyphen at.

    The splitter will happily decompose ``leiden`` into ``lei`` + ``den``; a seam is
    only offered for a word long enough to plausibly be a compound, with both members
    substantial in their own right.
    """
    parts = compound.split(word)
    if len(parts) < 2 or len(word) < 8:
        return set()
    if any(len(part) < 3 for part, _ in parts):
        return set()
    ends: set[int] = set()
    pos = 0
    for part, fuge in parts[:-1]:
        pos += len(part) + len(fuge)
        ends.add(pos)
    return ends
