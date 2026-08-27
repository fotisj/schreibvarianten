"""Command line front end.

    schreibvarianten Tuer Kultur                    # variants of single words
    schreibvarianten --phrase "Das Schloss der Lust"
    schreibvarianten --key "Das Schloss der Lust"
    schreibvarianten --titles titles.tsv "Das Schloss der Lust"
    schreibvarianten --tokens --level loose "Das Schloss der Lust"
"""
from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

from .conflate import key
from .core import DEFAULT_PERIOD, Generator, title_variants
from .patterns import LEVELS, query_tokens
from .retrieval import TitleIndex


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="schreibvarianten",
        description="Historical German spelling variants for the long 19th century.",
    )
    p.add_argument("words", nargs="*", help="modern German words; omit to read stdin")
    p.add_argument("--from", dest="year_from", type=int, default=DEFAULT_PERIOD[0])
    p.add_argument("--to", dest="year_to", type=int, default=DEFAULT_PERIOD[1])
    p.add_argument("--long-s", action="store_true", help="also emit Fraktur long-s forms")
    p.add_argument("--min-freq", type=int, default=1, help="drop rarer attested variants")
    p.add_argument("-n", "--max", type=int, default=12, help="variants per word")
    p.add_argument("--no-identity", action="store_true", help="omit the unchanged form")
    p.add_argument("--json", action="store_true", help="emit JSON with scores and evidence")

    g = p.add_argument_group("phrases and retrieval")
    g.add_argument("--phrase", action="store_true",
                   help="treat each argument as a whole title, not a word")
    g.add_argument("--key", action="store_true",
                   help="print the conflation key instead of variants")
    g.add_argument("--titles", metavar="FILE",
                   help="match the arguments against this list of historical titles "
                        "(one per line, optional TAB-separated payload)")

    q = p.add_argument_group("query expansion")
    q.add_argument("--tokens", action="store_true",
                   help="emit one regex per title word, for your own search")
    q.add_argument("--level", choices=LEVELS, default="balanced",
                   help="how much variation the patterns admit (default: balanced)")
    q.add_argument("--inflection", action="store_true",
                   help="also allow a trailing inflectional ending")
    q.add_argument("--no-hyphen", action="store_true",
                   help="do not allow compounds to be split by a hyphen")
    return p


def _load_index(path: str) -> TitleIndex:
    index = TitleIndex()
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        line = line.rstrip("\n")
        if not line.strip():
            continue
        title, _, payload = line.partition("\t")
        index.add(title, payload or None)
    return index


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    if args.words:
        items = args.words
    elif args.phrase or args.key or args.titles or args.tokens:
        items = [line.strip() for line in sys.stdin if line.strip()]
    else:
        items = [w for line in sys.stdin for w in line.split()]

    if args.key:
        for item in items:
            print(f"{item}\t{key(item)}\t{key(item, morphology=True)}")
        return 0

    if args.tokens:
        result = {
            item: [
                asdict(t)
                for t in query_tokens(
                    item,
                    level=args.level,
                    inflection=args.inflection,
                    hyphen=not args.no_hyphen,
                    period=(args.year_from, args.year_to),
                )
            ]
            for item in items
        }
        if args.json:
            json.dump(result, sys.stdout, ensure_ascii=False, indent=2)
            sys.stdout.write("\n")
            return 0
        for item, tokens in result.items():
            print(item)
            for t in tokens:
                print(f"  {t['weight']:>5}  {t['source']:<20} {t['pattern']}")
        return 0

    if args.titles:
        index = _load_index(args.titles)
        result = {
            item: [asdict(m) for m in index.find(item, limit=args.max)] for item in items
        }
        if args.json:
            json.dump(result, sys.stdout, ensure_ascii=False, indent=2)
            sys.stdout.write("\n")
            return 0
        for item, matches in result.items():
            print(item)
            for m in matches:
                payload = f"\t{m['payload']}" if m["payload"] else ""
                print(f"  {m['score']:>5}  {m['level']:<14} {m['title']}{payload}")
            if not matches:
                print("  (no match)")
        return 0

    common = dict(
        period=(args.year_from, args.year_to),
        long_s=args.long_s,
        min_freq=args.min_freq,
        max_variants=args.max,
        include_identity=not args.no_identity,
    )

    if args.phrase:
        for item in items:
            for phrase in title_variants(item, limit=args.max, **common):
                print(phrase)
        return 0

    gen = Generator(**common)
    if args.json:
        out = {w: [asdict(v) for v in gen.variants(w)] for w in items}
        json.dump(out, sys.stdout, ensure_ascii=False, indent=2)
        sys.stdout.write("\n")
        return 0

    for word in items:
        print(f"{word}\t{', '.join(v.form for v in gen.variants(word))}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
