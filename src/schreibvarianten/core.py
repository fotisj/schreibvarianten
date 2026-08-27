"""The generator: current German spelling -> spellings current 1780-1920."""
from __future__ import annotations

import difflib
import itertools
from dataclasses import dataclass, field

from . import _data, casing, compound, longs, rules
from .prereform import to_pre1996

DEFAULT_PERIOD = (1780, 1920)
_MAX_COMBINATIONS = 96


def _project(base: str, form: str, boundaries: frozenset[int]) -> frozenset[int]:
    """Carry component boundaries from ``base`` over to a rewritten ``form``.

    The historical form has been through substitutions and no longer has the same
    length, so the seams have to be tracked through the edit alignment.
    """
    if not boundaries or base == form:
        return boundaries
    opcodes = difflib.SequenceMatcher(None, base, form, autojunk=False).get_opcodes()
    moved: set[int] = set()
    for idx in boundaries:
        for tag, i1, i2, j1, j2 in opcodes:
            if i1 <= idx <= i2:
                moved.add(j1 + (idx - i1) if tag == "equal" else (j2 if idx >= i2 else j1))
                break
    return frozenset(moved)


@dataclass(frozen=True)
class Variant:
    """One historical spelling, together with the evidence that produced it."""

    form: str
    score: float
    attested: bool = False
    freq: int | None = None
    rules: tuple[str, ...] = field(default_factory=tuple)
    source: str = "rules"

    def __str__(self) -> str:  # pragma: no cover - convenience
        return self.form


class Generator:
    """Generate period spellings for modern German words.

    Parameters
    ----------
    period:
        ``(first_year, last_year)`` of interest. Rules outside the span are skipped,
        and an unchanged modern form is only offered when the span reaches past the
        1901 orthographic conference.
    long_s:
        Also emit the Fraktur spelling with the long s for every variant.
    min_freq:
        Ignore corpus-attested variants below this frequency.
    max_variants:
        Cap on the returned list.
    include_identity:
        Offer the unchanged (pre-1996) form as a variant when nothing rules it out.
    """

    def __init__(
        self,
        period: tuple[int, int] = DEFAULT_PERIOD,
        *,
        long_s: bool = False,
        min_freq: int = 1,
        max_variants: int = 12,
        include_identity: bool = True,
    ) -> None:
        self.period = period
        self.long_s = long_s
        self.min_freq = min_freq
        self.max_variants = max_variants
        self.include_identity = include_identity
        self._rules = tuple(r for r in rules.RULES if r.active(period))
        self._lapsed = tuple(r for r in rules.RULES if not r.active(period))

    # -- building blocks ------------------------------------------------------------

    def _from_lexicon(self, form: str) -> list[tuple[str, int]]:
        pairs = _data.attested().get(form, ())
        return [
            (f, n) for f, n in pairs
            if n >= self.min_freq and not self._lapsed_spelling(form, f)
        ]

    def _lapsed_spelling(self, base: str, form: str) -> bool:
        """True if ``form`` is only explicable by a convention outside the period.

        The corpus attestations carry no date, so a variant that exactly matches what
        a rule current in, say, 1780-1830 would produce is taken to belong to that
        window and is dropped when the caller asked for a later one.
        """
        if form == base or not self._lapsed:
            return False
        if any(r.apply(base) == form for r in self._rules):
            return False
        return any(r.apply(base) == form for r in self._lapsed)

    def _from_rules(self, form: str) -> dict[str, tuple[float, tuple[str, ...]]]:
        """Every combination of the active rules that changes ``form``."""
        applicable = [r for r in self._rules if r.apply(form) is not None]
        out: dict[str, tuple[float, tuple[str, ...]]] = {}
        for size in range(1, len(applicable) + 1):
            for combo in itertools.combinations(applicable, size):
                current = form
                score = 1.0
                for rule in combo:
                    stepped = rule.apply(current)
                    if stepped is None:
                        break
                    current = stepped
                    score *= rule.confidence
                else:
                    if current == form:
                        continue
                    ids = tuple(r.id for r in combo)
                    prev = out.get(current)
                    if prev is None or score > prev[0]:
                        out[current] = (score, ids)
                if len(out) >= _MAX_COMBINATIONS:
                    return out
        return out

    def _member_variants(
        self, form: str
    ) -> list[tuple[str, float, bool, int | None, tuple[str, ...]]]:
        """Variants of a single word component: corpus evidence first, rules as backup."""
        attested = self._from_lexicon(form)
        out: list[tuple[str, float, bool, int | None, tuple[str, ...]]] = []
        if attested:
            total = sum(n for _, n in attested) or 1
            for hist, n in attested:
                out.append((hist, 0.60 + 0.40 * (n / total), True, n, ("lexicon",)))
            return out
        for hist, (score, ids) in self._from_rules(form).items():
            out.append((hist, score, False, None, ids))
        out.append((form, 0.5, False, None, ()))
        return out

    # -- public API -----------------------------------------------------------------

    def variants(self, word: str) -> list[Variant]:
        """Return the historical spellings of ``word``, best evidence first."""
        if not word or not word.strip():
            return []
        surface = word.strip()
        base, stage_a = to_pre1996(surface.lower())

        found: dict[str, Variant] = {}

        def offer(form, score, *, attested=False, freq=None, ids=(), source="rules"):
            score = min(score, 1.0)
            prev = found.get(form)
            if prev is not None and prev.score >= score:
                return
            found[form] = Variant(form, score, attested, freq, stage_a + tuple(ids), source)

        # 1. Direct corpus evidence for the whole word.
        lexicon_hits = self._from_lexicon(base)
        total = sum(n for _, n in lexicon_hits) or 1
        for hist, n in lexicon_hits:
            offer(hist, 0.60 + 0.40 * (n / total), attested=True, freq=n,
                  ids=("lexicon",), source="lexicon")

        # 2. Rules over the whole word.
        for hist, (score, ids) in self._from_rules(base).items():
            offer(hist, score, ids=ids)

        # 3. Compound members, each historicised on its own evidence.
        parts = compound.split(base)
        if len(parts) > 1 and not lexicon_hits:
            per_part = [self._member_variants(part) for part, _ in parts]
            fugen = [fuge for _, fuge in parts]
            for combo in itertools.islice(itertools.product(*per_part), _MAX_COMBINATIONS):
                form = "".join(v[0] + f for v, f in zip(combo, fugen))
                score = 1.0
                for v in combo:
                    score *= v[1]
                # Geometric mean, so a long compound is not penalised for its length.
                score **= 1.0 / len(combo)
                ids = tuple(dict.fromkeys(i for v in combo for i in v[4]))
                offer(form, score * 0.95, attested=all(v[2] for v in combo),
                      ids=ids, source="compound")

        # 4. The unchanged form, when the period allows it and the evidence does not
        #    contradict it: a word the corpus knows but never spells this way is
        #    reason enough to leave it out.
        if self.include_identity and base not in found:
            contradicted = bool(lexicon_hits) and self.period[1] < 1902
            if not contradicted:
                offer(base, 0.55 if self.period[1] >= 1902 else 0.30,
                      ids=("identity",), source="identity")

        ordered = sorted(found.values(), key=lambda v: (-v.score, -(v.freq or 0), v.form))

        if self.long_s:
            # Where the components end is a fact about the modern form; the seams are
            # then carried over to each rewritten variant.
            base_ends = frozenset(longs.component_ends(base, self._boundaries(parts)))
            with_long_s: list[Variant] = []
            for v in ordered:
                with_long_s.append(v)
                fraktur = longs.apply(v.form, _project(base, v.form, base_ends))
                if fraktur != v.form:
                    with_long_s.append(
                        Variant(fraktur, v.score * 0.95, v.attested, v.freq,
                                v.rules + ("long_s",), v.source)
                    )
            ordered = with_long_s

        return [
            Variant(casing.restore(v.form, surface), round(v.score, 3), v.attested,
                    v.freq, v.rules, v.source)
            for v in ordered[: self.max_variants]
        ]

    @staticmethod
    def _boundaries(parts: tuple[tuple[str, str], ...]) -> frozenset[int]:
        ends: set[int] = set()
        pos = 0
        for part, fuge in parts[:-1]:
            pos += len(part)
            ends.add(pos)
            pos += len(fuge)
            # A linking element belongs to the member in front of it, so an -s- Fuge
            # is component-final too and stays round (Arbeitszimmer).
            ends.add(pos)
        return frozenset(ends)


_DEFAULT = Generator()


def variants(word: str, **kwargs) -> list[str]:
    """Historical spellings of ``word`` as plain strings, best evidence first."""
    gen = _DEFAULT if not kwargs else Generator(**kwargs)
    return [v.form for v in gen.variants(word)]


def title_variants(text: str, *, limit: int = 20, **kwargs) -> list[str]:
    """Spellings of a whole phrase, best first.

    For a search box you cannot preprocess -- a library catalogue, a full-text
    engine someone else runs.  If you hold the list you are searching, prefer
    :class:`schreibvarianten.TitleIndex`, which does not have to enumerate anything.
    """
    gen = _DEFAULT if not kwargs else Generator(**kwargs)
    tokens = text.split()
    per_token: list[list[Variant]] = []
    for token in tokens:
        head = "".join(c for c in token if c.isalpha() or c == "-")
        if len(head) < 2:
            per_token.append([Variant(token, 1.0)])
            continue
        forms = gen.variants(head) or [Variant(head, 1.0)]
        per_token.append([Variant(token.replace(head, v.form), v.score) for v in forms])

    scored: list[tuple[float, str]] = []
    for combo in itertools.islice(itertools.product(*per_token), 4096):
        score = 1.0
        for v in combo:
            score *= v.score
        scored.append((score, " ".join(v.form for v in combo)))
    scored.sort(key=lambda pair: (-pair[0], pair[1]))
    seen: dict[str, None] = {}
    for _, phrase in scored:
        seen.setdefault(phrase, None)
        if len(seen) >= limit:
            break
    return list(seen)


def explain(word: str, **kwargs) -> list[Variant]:
    """Historical spellings of ``word`` with score, corpus frequency and rule trace."""
    gen = _DEFAULT if not kwargs else Generator(**kwargs)
    return gen.variants(word)
