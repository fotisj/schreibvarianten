"""Loading of the bundled data tables (lazy, cached)."""
from __future__ import annotations

import gzip
from functools import lru_cache
from importlib import resources

_PKG = "schreibvarianten.data"


def _open_text(name: str):
    ref = resources.files(_PKG).joinpath(name)
    if name.endswith(".gz"):
        return gzip.open(ref.open("rb"), "rt", encoding="utf-8")
    return ref.open("r", encoding="utf-8")


@lru_cache(maxsize=1)
def attested() -> dict[str, tuple[tuple[str, int], ...]]:
    """Lowercased modern (pre-1996) form -> attested historical forms with corpus freq."""
    out: dict[str, list[tuple[str, int]]] = {}
    with _open_text("attested.tsv.gz") as fh:
        next(fh)
        for line in fh:
            norm, orig, freq = line.rstrip("\n").split("\t")
            out.setdefault(norm.lower(), []).append((orig.lower(), int(freq)))
    merged: dict[str, tuple[tuple[str, int], ...]] = {}
    for key, pairs in out.items():
        acc: dict[str, int] = {}
        for form, freq in pairs:
            acc[form] = acc.get(form, 0) + freq
        merged[key] = tuple(sorted(acc.items(), key=lambda kv: -kv[1]))
    return merged


@lru_cache(maxsize=1)
def reverse() -> dict[str, tuple[str, ...]]:
    """Historical form -> modern forms, most frequent first (the lexicon as mined)."""
    acc: dict[str, dict[str, int]] = {}
    for norm, pairs in attested().items():
        for hist, freq in pairs:
            acc.setdefault(hist, {})
            acc[hist][norm] = acc[hist].get(norm, 0) + freq
    return {
        hist: tuple(k for k, _ in sorted(norms.items(), key=lambda kv: -kv[1]))
        for hist, norms in acc.items()
    }


@lru_cache(maxsize=1)
def stems() -> dict[str, int]:
    """Lowercased modern types usable as compound members -> corpus frequency."""
    out: dict[str, int] = {}
    with _open_text("stems.tsv.gz") as fh:
        next(fh)
        for line in fh:
            stem, freq = line.rstrip("\n").split("\t")
            out[stem] = int(freq)
    return out


@lru_cache(maxsize=1)
def prereform() -> dict[str, tuple[str, str]]:
    """Lowercased current spelling -> (pre-1996 spelling, rule id)."""
    out: dict[str, tuple[str, str]] = {}
    with _open_text("prereform.tsv") as fh:
        for line in fh:
            line = line.rstrip("\n")
            if not line or line.startswith("#"):
                continue
            modern, old, note = line.split("\t")
            out[modern.lower()] = (old.lower(), note)
    return out
