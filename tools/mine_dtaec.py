"""Mine the DTA-EC parallel lexicon into the data tables shipped with the package.

Source: https://huggingface.co/datasets/aehrm/dtaec-lexicon (CC0), derived from the
DTA EvalCorpus -- historical prints (mostly 1780-1900) aligned with modern editions.

Note that the *modern* side of that corpus predates the 1996 reform (it has ``daß``,
``Kuß``, ``rauh``).  That is why the runtime pipeline reverses the modern reforms
first and only then consults this table.

Writes:
  src/schreibvarianten/data/attested.tsv.gz   norm <TAB> orig <TAB> freq
  src/schreibvarianten/data/stems.tsv.gz      lowercase norm form <TAB> freq   (compound inventory)
"""
from __future__ import annotations

import collections
import difflib
import gzip
import re
import sys
from pathlib import Path

import pandas as pd
from huggingface_hub import hf_hub_download

REPO = "aehrm/dtaec-lexicon"
SPLITS = ("train", "dev", "test")
DATA = Path(__file__).resolve().parents[1] / "src" / "schreibvarianten" / "data"

WORD = re.compile(r"[A-Za-zÄÖÜäöüß]+(?:-[A-Za-zÄÖÜäöüß]+)*")


def load() -> pd.DataFrame:
    frames = [
        pd.read_parquet(hf_hub_download(REPO, f"data/{s}-00000-of-00001.parquet", repo_type="dataset"))
        for s in SPLITS
    ]
    df = pd.concat(frames, ignore_index=True)
    return df.groupby(["norm", "orig"], as_index=False)["freq"].sum()


def clean(df: pd.DataFrame) -> pd.DataFrame:
    ok = df["norm"].map(lambda s: bool(WORD.fullmatch(s))) & df["orig"].map(lambda s: bool(WORD.fullmatch(s)))
    df = df[ok].copy()
    # Alignment noise and dialect readings (das -> dat, dass -> daz) show up as a tiny
    # share of a modern type that is otherwise well attested.  A real orthographic
    # variant competes with its rivals; a stray alignment does not.
    best = df.groupby("norm")["freq"].transform("max")
    keep = df["freq"] * 50 >= best
    df = df[keep]

    # A spelling variant stays close to its modern form.  Where one form simply
    # contains the other plus several characters, the alignment has caught a
    # prefixed or suffixed relative instead (Fluß -> Verfluß), not a variant.
    def plausible(orig: str, norm: str) -> bool:
        a, b = orig.lower(), norm.lower()
        if abs(len(a) - len(b)) > 3:
            return False
        if a != b and (a in b or b in a) and abs(len(a) - len(b)) >= 3:
            return False
        return difflib.SequenceMatcher(None, a, b, autojunk=False).ratio() >= 0.6

    ok2 = [plausible(o, n) for o, n in zip(df["orig"], df["norm"])]
    return df[ok2].sort_values(["norm", "freq"], ascending=[True, False])


def main() -> int:
    DATA.mkdir(parents=True, exist_ok=True)
    df = clean(load())
    print(f"attested pairs: {len(df)}  modern types: {df['norm'].nunique()}")

    with gzip.open(DATA / "attested.tsv.gz", "wt", encoding="utf-8", newline="\n") as fh:
        fh.write("norm\torig\tfreq\n")
        for norm, orig, freq in df.itertuples(index=False):
            fh.write(f"{norm}\t{orig}\t{freq}\n")

    # Compound inventory: modern types that may act as a member of a compound.
    stems: collections.Counter[str] = collections.Counter()
    for norm, freq in df.groupby("norm")["freq"].sum().items():
        if "-" in norm:
            continue
        stems[norm.lower()] += int(freq)
    with gzip.open(DATA / "stems.tsv.gz", "wt", encoding="utf-8", newline="\n") as fh:
        fh.write("stem\tfreq\n")
        for stem, freq in sorted(stems.items()):
            if len(stem) >= 3:
                fh.write(f"{stem}\t{freq}\n")
    print(f"stems: {sum(1 for s in stems if len(s) >= 3)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
