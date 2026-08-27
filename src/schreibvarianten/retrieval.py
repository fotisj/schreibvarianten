"""Matching modern titles against a list of historical ones.

This is the part to reach for when both sides are in hand: a title list from the
period, and a title in present-day spelling whose author you want.  Expanding the
query into every possible 19th-century spelling and searching for each is the slow
and lossy way round; conflating both sides onto a shared key is the fast and
thorough one.

    >>> index = TitleIndex([("Das Schloß der Luſt", "Ottilie Wildermuth")])
    >>> index.find("Das Schloss der Lust")[0].payload
    'Ottilie Wildermuth'
"""
from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass
from typing import Any, Iterable

from . import _data
from .conflate import key, key_tokens

__all__ = ["Match", "TitleIndex", "modernize"]

# Upper bound on titles scored per query, so a common word cannot drag in the index.
_CANDIDATE_CAP = 20_000


@dataclass(frozen=True)
class Match:
    """One candidate from the historical list."""

    title: str
    payload: Any
    score: float
    level: str  # orthographic | morphological | partial

    def __str__(self) -> str:  # pragma: no cover - convenience
        return self.title


class TitleIndex:
    """An index over historical titles, queried with modern spelling.

    Three passes, tried in order and merged best-first:

    1. the orthographic key, which absorbs the spelling of the period but nothing
       else, and is precise enough to trust outright;
    2. the morphological key, which also absorbs syncope, apocope and weak proper
       nouns -- far more collision-prone per word, but a title is several words and
       all of them have to agree;
    3. weighted token overlap, for the case where the two titles are not the same
       string at all: a subtitle dropped, a word order changed, an article added.

    Entries are ``title`` or ``(title, payload)``, where the payload is whatever you
    need back -- an author, a catalogue id, a row.
    """

    def __init__(self, entries: Iterable[Any] = ()) -> None:
        self._titles: list[str] = []
        self._payloads: list[Any] = []
        self._tokens: list[frozenset[str]] = []
        self._ortho: dict[str, list[int]] = defaultdict(list)
        self._morph: dict[str, list[int]] = defaultdict(list)
        self._postings: dict[str, set[int]] = defaultdict(set)
        for entry in entries:
            if isinstance(entry, (tuple, list)):
                self.add(*entry)
            else:
                self.add(entry)

    def __len__(self) -> int:
        return len(self._titles)

    def add(self, title: str, payload: Any = None) -> None:
        """Add one historical title, in whatever spelling it comes."""
        idx = len(self._titles)
        self._titles.append(title)
        self._payloads.append(payload)
        self._ortho[key(title)].append(idx)
        self._morph[key(title, morphology=True)].append(idx)
        tokens = frozenset(key_tokens(title, morphology=True))
        self._tokens.append(tokens)
        for token in tokens:
            self._postings[token].add(idx)

    def _candidates(self, query: frozenset[str]) -> set[int]:
        """Titles worth scoring, gathered from the rarest query words first.

        Walking the postings of ``der`` costs as much as scanning the whole index and
        tells you nothing, so the distinctive words choose the candidates and the
        common ones only contribute to the score of what those turn up.
        """
        by_rarity = sorted(query, key=lambda t: len(self._postings.get(t, ())))
        found: set[int] = set()
        for token in by_rarity:
            postings = self._postings.get(token)
            if not postings:
                continue
            if found and len(found) + len(postings) > _CANDIDATE_CAP:
                break
            found.update(postings)
        return found

    def _idf(self, token: str) -> float:
        n = len(self._titles) or 1
        df = len(self._postings.get(token, ()))
        return math.log((n + 1) / (df + 1)) + 1.0

    def find(self, title: str, *, limit: int = 10, min_score: float = 0.34) -> list[Match]:
        """Return the historical titles that could be ``title``, best first."""
        if not title or not title.strip() or not self._titles:
            return []

        best: dict[int, tuple[float, str]] = {}

        def offer(idx: int, score: float, level: str) -> None:
            prev = best.get(idx)
            if prev is None or score > prev[0]:
                best[idx] = (score, level)

        for idx in self._ortho.get(key(title), ()):
            offer(idx, 1.0, "orthographic")
        for idx in self._morph.get(key(title, morphology=True), ()):
            offer(idx, 0.92, "morphological")

        query = frozenset(key_tokens(title, morphology=True))
        if query:
            weights = {t: self._idf(t) for t in query}
            total = sum(weights.values()) or 1.0
            for idx in self._candidates(query):
                shared = query & self._tokens[idx]
                if not shared:
                    continue
                coverage = sum(weights[t] for t in shared) / total
                # Penalise a candidate carrying much else besides the query, so a
                # long title is not matched by one distinctive word alone.
                extra = len(self._tokens[idx] - query)
                offer(idx, 0.88 * coverage * (1.0 - 0.06 * min(extra, 6)), "partial")

        matches = [
            Match(self._titles[i], self._payloads[i], round(s, 3), level)
            for i, (s, level) in best.items()
            if s >= min_score
        ]
        matches.sort(key=lambda m: (-m.score, m.title))
        return matches[:limit]


def modernize(text: str) -> str:
    """Rewrite a historical string into modern spelling, word by word.

    The lexicon read in its native direction.  Useful when you would rather hold the
    title list in modern spelling than match on keys; unknown words are left alone,
    so the result is a best effort, not a normalisation you should trust blindly.

    The output is in the Duden orthography of 1902-1996 -- ``Proceß`` comes back as
    ``Prozeß``, not ``Prozess`` -- because that is the state of the language the
    corpus was aligned against, and the vowel length that would decide ss against ß
    cannot be read off the spelling.  Compare with :func:`schreibvarianten.key` if
    you need present-day forms to line up with it.
    """
    reverse = _data.reverse()
    out: list[str] = []
    for token in text.split():
        head = "".join(c for c in token if c.isalpha() or c == "-")
        if not head:
            out.append(token)
            continue
        lookup = reverse.get(head.lower().replace("ſ", "s"))
        if lookup is None:
            out.append(token)
            continue
        replaced = token.replace(head, lookup[0].capitalize() if head[0].isupper() else lookup[0])
        out.append(replaced)
    return " ".join(out)
