"""A spelling-insensitive key for matching across the 1901 divide.

Generating variants is the wrong tool when both sides of the comparison are in hand:
instead of expanding ``Schloss`` into every 19th-century spelling and testing each,
map ``Schloß``, ``Schloss`` and ``Schlos`` onto one key and compare keys.  The key is
deliberately lossy -- it destroys distinctions that no period orthography maintained
reliably -- and is only ever meaningful when both sides pass through it.

    >>> key("Das Schloss der Lust") == key("Das Schloß der Luſt")
    True
"""
from __future__ import annotations

import re
import unicodedata

__all__ = ["key", "key_tokens"]

_NONWORD = re.compile(r"[^a-zäöüß ]+")
_SPACE = re.compile(r"\s+")

# Order matters throughout: each step assumes the ones before it have run.
_STEPS: tuple[tuple[re.Pattern[str], str], ...] = (
    # Protect the digraphs that must survive the c-rules below.
    (re.compile(r"cch"), "ch"),
    (re.compile(r"sch"), "\x01"),
    (re.compile(r"ch"), "\x02"),
    # Latin c: /k/ before a back vowel or a consonant, /ts/ before a front vowel.
    (re.compile(r"cc(?=[eiy])"), "kz"),
    (re.compile(r"cc"), "kk"),
    (re.compile(r"c(?=[eiy])"), "z"),
    (re.compile(r"c"), "k"),
    # Scepter/Zepter: the s of the Latin sc- was not pronounced and often not written.
    (re.compile(r"sz"), "z"),
    (re.compile(r"\x01"), "sch"),
    (re.compile(r"\x02"), "ch"),
    # -tion/-zion, venetianisch/venezianisch: Latin ti before a vowel is /tsi/.
    (re.compile(r"ti(?=[ao])"), "zi"),
    # French ou for u (Coulissen/Kulissen).
    (re.compile(r"ou"), "u"),
    # ph/f and th/t were never distinguished consistently.
    (re.compile(r"ph"), "f"),
    (re.compile(r"th"), "t"),
    # y and j both stand for i (frey, Kayser, Meynung; Bajonett/Bayonnet).
    (re.compile(r"[yj]"), "i"),
    # Word-initial ue-/oe-/ae- for the umlauts (Ueber), then the umlauts themselves.
    (re.compile(r"^ue"), "ü"),
    (re.compile(r"^oe"), "ö"),
    (re.compile(r"^ae"), "ä"),
    (re.compile(r"ä"), "a"),
    (re.compile(r"ö"), "o"),
    (re.compile(r"ü"), "u"),
    # ie/i alternates freely (studiren/studieren, Vieh/Vih).
    (re.compile(r"ie"), "i"),
    # Etymological d before t (todt) and before the s of a suffix (beredtsam), and
    # silent h lengthening a vowel (Rath, Noht, rauh) -- but never the h that starts
    # a syllable (gehen keeps its shape only because both sides lose it alike).
    (re.compile(r"dt"), "t"),
    (re.compile(r"d(?=s)"), "t"),
    (re.compile(r"([aeiou])h"), r"\1"),
    # tz for z (Besitz/Besiz, Netz/Nez, Platz/Plaz).
    (re.compile(r"tz"), "z"),
    # Fortis s in all its guises.
    (re.compile(r"ß"), "s"),
    # Finally collapse every doubled letter: Litteratur/Literatur, Schiffahrt/
    # Schifffahrt, Kuss/Kus, and the ss/ß rule fall out together.
    (re.compile(r"(.)\1+"), r"\1"),
)


_VOWELS = frozenset("aeiou")
_SONORANTS = frozenset("rnlm")


def _syncope(token: str) -> str:
    """Drop the unstressed schwa before a sonorant: andere/andre, bessern/besseren.

    Only an ``e`` that already has a vowel in front of it in the same word is a
    candidate, which keeps the stressed first syllable intact (Werther stays
    Werther rather than collapsing to Wrther).
    """
    out: list[str] = []
    seen_vowel = False
    for i, ch in enumerate(token):
        if (
            ch == "e"
            and seen_vowel
            and i > 0
            and token[i - 1] not in _VOWELS
            and i + 1 < len(token)
            and token[i + 1] in _SONORANTS
        ):
            continue
        if ch in _VOWELS:
            seen_vowel = True
        out.append(ch)
    return "".join(out)


_MORPH: tuple[tuple[re.Pattern[str], str], ...] = (
    # -lig for -lich (allmälig/allmählich, billig/billich).
    (re.compile(r"ig$"), "ich"),
    # Weak inflection on proper nouns (Amalie/Amalien, Werther/Werthern), the
    # genitive -s that titles are full of (Werther/Werthers), and the apocopated
    # final -e (Auge/Aug, beinahe/beinah).
    (re.compile(r"e?n$"), ""),
    (re.compile(r"e?s$"), ""),
    (re.compile(r"e$"), ""),
)


def _fold(token: str, morphology: bool) -> str:
    out = token
    for pattern, repl in _STEPS:
        out = pattern.sub(repl, out)
    if morphology and len(out) > 2:
        out = _syncope(out)
        for pattern, repl in _MORPH:
            if len(out) > 3:
                out = pattern.sub(repl, out)
    return out


def key_tokens(text: str, *, morphology: bool = False) -> list[str]:
    """The conflation key of ``text``, one entry per word.

    With ``morphology`` the key also absorbs the inflectional variation of the
    period -- syncope, apocope and weak forms of proper nouns.  That buys recall at
    the cost of a good many more collisions, so it belongs in a second pass rather
    than a first.
    """
    text = unicodedata.normalize("NFC", text).lower()
    text = text.replace("ſ", "s")
    text = text.replace("æ", "ae").replace("œ", "oe")
    text = _NONWORD.sub(" ", text)
    return [_fold(t, morphology) for t in _SPACE.split(text.strip()) if t]


def key(text: str, *, morphology: bool = False) -> str:
    """The conflation key of ``text`` as a single string."""
    return " ".join(key_tokens(text, morphology=morphology))
