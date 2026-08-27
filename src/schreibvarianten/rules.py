"""Stage B: generative rules for pre-1901 spelling variation.

These fire on words the corpus lexicon cannot vouch for.  Each rule is a substitution
over a pre-1996 form, carries the period in which it was current, and a confidence
that feeds the ranking of the generated variants.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Callable


@dataclass(frozen=True)
class Rule:
    id: str
    description: str
    example: str
    since: int
    until: int
    confidence: float
    _apply: Callable[[str], str | None]

    def apply(self, word: str) -> str | None:
        out = self._apply(word)
        return out if out and out != word else None

    def active(self, period: tuple[int, int]) -> bool:
        lo, hi = period
        return self.since <= hi and self.until >= lo


def _sub(pattern: str, repl: str) -> Callable[[str], str | None]:
    rx = re.compile(pattern)
    return lambda w: rx.sub(repl, w)


# --- loan-word detection -----------------------------------------------------------
# c/k and c/z alternation applies to the Latinate vocabulary only: nobody wrote
# *Cind for Kind.  These affixes are the practical signal.
_LOAN_SUFFIX = (
    "tion", "sion", "ion", "tät", "ismus", "ist", "istin", "ent", "ant", "anz", "enz",
    "ur", "ieren", "iert", "ierung", "ade", "age", "ell", "är", "abel", "ibel", "iv",
    "al", "or", "oren", "um", "us", "ie", "ik", "isch", "at", "eur", "ös", "itis",
    "ment", "anten", "enten", "ismen", "ial", "uell", "atur", "ator",
)
_LOAN_PREFIX = (
    "kon", "kom", "prä", "pro", "re", "de", "dis", "in", "trans", "sub", "inter",
    "ex", "prä", "per", "ab", "ad", "kol", "kor", "zir", "zen", "zi", "ko",
)
_LOAN_STEMS = re.compile(
    r"(kult|kritik|kritis|zentr|zivil|medizin|offizier|zitat|kandidat|klass|direkt"
    r"|akadem|akzent|akkord|akkusativ|kommission|konzert|kapit|kolleg|korrekt"
    r"|zeremon|zirkel|zigarr|zylind|karakter|charakter|kaplan|katholik|katholisch"
    r"|kanzl|konsul|kontor|kredit|kur|kabinett|kanal|kolon|komm|konfer|konstruk)"
)


def is_loan(word: str) -> bool:
    if _LOAN_STEMS.search(word):
        return True
    if word.endswith(_LOAN_SUFFIX) and len(word) > 5:
        return any(word.startswith(p) for p in _LOAN_PREFIX) or bool(
            re.search(r"[kzc]", word)
        ) and len(word) > 6
    return False


def _latin_c(word: str) -> str | None:
    if not is_loan(word):
        return None
    # k before a back vowel or a consonant, and kk, go back to Latin c/cc;
    # word-final k stays (Musik, Kritik).
    out = re.sub(r"kk", "cc", word)
    out = re.sub(r"k(?=[aoulrtnmp])", "c", out)
    return out


def _latin_z(word: str) -> str | None:
    if not is_loan(word):
        return None
    # /ts/ from Latin c before a front vowel was still written c.
    return re.sub(r"z(?=[eiy])", "c", word)


RULES: tuple[Rule, ...] = (
    Rule(
        "nis_niss", "Word-final -nis was written -niß.", "Ergebnis -> Ergebniß",
        1700, 1901, 0.95, _sub(r"nis$", "niß"),
    ),
    Rule(
        "ieren_iren", "Romance verbs in -ieren were commonly written -iren.",
        "studieren -> studiren", 1700, 1901, 0.80,
        _sub(r"ier(en|end|st|t|te|ten|tem|ter|tes|tet|ung|ungen)$", r"ir\1"),
    ),
    Rule(
        "ei_ey_final", "Word-final ei was written ey.", "frei -> frey",
        1700, 1850, 0.70, _sub(r"ei$", "ey"),
    ),
    Rule(
        "ei_ey_all", "ei was written ey throughout.", "Freiheit -> Freyheit",
        1700, 1830, 0.45, _sub(r"ei", "ey"),
    ),
    Rule(
        "latin_c", "Latinate k/kk go back to c/cc.", "Kultur -> Cultur",
        1700, 1901, 0.60, _latin_c,
    ),
    Rule(
        "latin_z", "Latinate z before e/i/y goes back to c.", "Zentrum -> Centrum",
        1700, 1901, 0.60, _latin_z,
    ),
    Rule(
        "ueber", "Initial über- was often set as ueber-.", "über -> ueber",
        1700, 1880, 0.35, _sub(r"^über", "ueber"),
    ),
    Rule(
        "ot_odt", "Etymological d before final t.", "tot -> todt",
        1700, 1901, 0.30, _sub(r"^(tot)$", "todt"),
    ),
)

BY_ID = {r.id: r for r in RULES}
