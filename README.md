# schreibvarianten

Given a word in present-day German, return the spellings it plausibly had in the long
19th century (1780–1920) — `Tür → Thür`, `Kultur → Cultur`, `frei → frey`,
`Kuss → Kuß`, `Türschloss → Thürschloß`, `Lust → Luſt`.

The direction matters. Existing tools for historical German (DTA::CAB, `transnormer`,
`hybrid_textnorm`) all normalise *historical → modern*. This package goes the other
way, which is what you need for query expansion over uncorrected historical corpora,
for building test data, and for stylistic rendering.

## Which half of this library you want

**If you hold the list you are searching** — a 19th-century title list, a catalogue
dump, a corpus you can index — do *not* generate variants. Collapse both sides onto a
shared key instead. It is one pass instead of a combinatorial expansion, and it
catches spellings no rule would have predicted.

```python
from schreibvarianten import TitleIndex

index = TitleIndex([
    ("Das Schloß der Luſt", "Musaeus"),
    ("Die Leiden des jungen Werthers", "Goethe"),
])
index.find("Das Schloss der Lust")[0].payload          # 'Musaeus'
index.find("Die Leiden des jungen Werther")[0].payload  # 'Goethe'
```

`find` returns `Match(title, payload, score, level)`, best first. `level` says which
pass caught it — `orthographic` (spelling only, trust it), `morphological` (also
inflection, still strong for a multi-word title), `partial` (weighted token overlap,
for dropped subtitles and reordered words). The key itself is exposed if you would
rather do your own joining, in SQL or pandas:

```python
from schreibvarianten import key
key("Das Schloss der Lust") == key("Das Schloß der Luſt")   # True
```

**If you are searching into a text** — a digitised reference work, a bibliography,
anything you grep rather than join against — use `query_tokens`. It returns one regex
per title word, in the original order, and leaves the search strategy to you:

```python
from schreibvarianten import query_tokens

for t in query_tokens("Das Schloss der Lust"):
    print(t.weight, t.source, t.pattern)
# 0.095 Das      da[sſ]
# 0.438 Schloss  [sſ]chlo(?:ß|[sſ][sſ])
# 0.041 der      der
# 0.461 Lust     lu[sſ]t
```

Patterns are lowercase and expect `re.IGNORECASE`; they are plain `re` syntax that
also survives PCRE, and each one is safe to embed in a larger expression. `weight` is
inverse document frequency over the corpus — near 0 for `der` and `und`, near 1 for a
proper noun — so you can anchor on the words worth anchoring on:

```python
tokens = query_tokens(title)
anchors = [t for t in tokens if t.weight > 0.4][:3]
# Allow a few unmatched words between the anchors: the ones you dropped were
# dropped because they are weak, not because they are absent from the page.
gap = r"(?:\W+\w+){0,3}\W+"
rx = re.compile(gap.join(t.pattern for t in anchors), re.IGNORECASE)
```

That gap is the whole of the search strategy, and it is deliberately yours rather
than the library's — how far apart the anchors may sit, whether a line break counts,
how many words may intervene, all of it depends on the reference work you are
searching and is best tuned against it.

`level` is the precision/recall dial:

| | admits |
|---|---|
| `tight` | corpus-attested spellings only, whole-word or composed from attested compound members |
| `balanced` *(default)* | plus rule-derived spellings — `c` for `k`, `-iren`, `ey`, `th` on the stems that took it |
| `loose` | plus every structurally possible `t`/`k`/`z`/`f`/`ei` and lengthening `h`, attested or not |

`inflection=True` allows a trailing ending. It is off by default on purpose: in a
bibliography the ending can be the point rather than noise — *Die Leiden des jungen
Werthers* is the 1774 text and *… des jungen Werther* a later one.

`hyphen=True` (the default) lets a compound break at seams it can identify, so
`Türschloss` also matches `Thür-Schloß` and survives a line break.

**If you are querying a search box someone else runs** — a library OPAC, a remote
full-text index — you have no choice but to enumerate, and that is what generation is
for:

```python
from schreibvarianten import variants, title_variants, explain

variants("Tür")                            # ['Thür', 'Tür']
variants("Türschloss")                     # ['Thürschloß', 'Türschloß']
variants("Lust", long_s=True)              # ['Lust', 'Luſt']
variants("frei", period=(1780, 1830))
title_variants("Das Schloss der Lust", long_s=True, limit=20)

for v in explain("Kultur"):
    print(v.form, v.score, v.freq, v.rules, v.source)
```

Going the other way, if you would rather hold your title list in modern spelling:

```python
from schreibvarianten import modernize
modernize("Der Proceß um des Eſels Schatten")   # 'Der Prozeß um des Esels Schatten'
```

Command line:

```
schreibvarianten Tür Kultur Türschloss
schreibvarianten --from 1780 --to 1830 --long-s --json frei
schreibvarianten --phrase --long-s "Das Schloss der Lust"
schreibvarianten --key "Das Schloss der Lust"
schreibvarianten --titles titles.tsv "Das Schloss der Lust"
schreibvarianten --tokens --level loose "Das Schloss der Lust"
```

## How it works

Three stages, because no single mechanism covers the ground.

**A — undo the modern reforms.** The historical evidence and the 19th-century rules
both live in the Duden orthography of 1902–1996, so a present-day word has to be moved
there first. This reverses the 1996 reform (`rau → rauh`, `Schifffahrt → Schiffahrt`),
applies the Adelung ß rule (`ss → ß` when the s-sound closes the syllable: `Kuss → Kuß`,
`Schloss → Schloß`, but `Wasser` stays), and undoes 20th-century `ph → f` respellings
(`Fotografie → Photographie`). See `data/prereform.tsv` and `prereform.py`.

**B — historicise.** Three sources of evidence, in order of trust:

1. *Corpus attestation.* A lexicon of 132,333 spelling pairs mined from the
   [DTA-EC parallel corpus](https://huggingface.co/datasets/aehrm/dtaec-lexicon)
   (CC0), historical prints aligned with modern editions. `Tür → Thür` is not a guess;
   it is 699 occurrences.
2. *Compound decomposition.* Compounds are mostly absent from any lexicon, so the word
   is split against the 112,670 modern types the corpus knows and each member is
   historicised on its own evidence. That is how `Türschloß` becomes `Thürschloß`.
3. *Rules.* For everything unattested: `-nis → -niß`, `-ieren → -iren`, `ei → ey`,
   Latinate `k/kk → c/cc` and `z → c` (gated by loan-word detection, so `Kind` is
   safe), `über → ueber`. Each rule carries the period it was current in and a
   confidence; `period=` switches off the ones outside your window.

**C — the long s.** Absent from all the corpora, since they transliterate it away, so
it has to be generated. Round `s` closes a word or a word component, long `ſ` stands
everywhere else — which needs the compound boundaries from stage B to get
`Ausdruck` and `Hauſes` both right. Off by default; `long_s=True`.

Every variant comes back with a `score`, its corpus `freq` where attested, the
`rules` that produced it, and the `source` (`lexicon`, `compound`, `rules`,
`identity`), so you can filter on evidence rather than trusting the ranking.

## How well it works

Measured, not asserted. `tools/eval_conflation.py` runs the key over all 121,610
attested pairs; `tools/eval_titles.py` builds 4,000 synthetic historical titles out of
corpus vocabulary and queries them in modern spelling — a hard test, since every
distractor is drawn from the same words.

| | orthographic key | + morphology |
|---|---|---|
| pairs conflated, by type | 95.3% | 97.0% |
| pairs conflated, by token | 99.1% | 99.6% |
| distinct modern words colliding | 5.0% | 45.4% |

The morphological key is far too lossy for a single word and perfectly usable for a
title, because a title is several words and all of them have to agree — which is why
`TitleIndex` tries the strict key first and only then the loose one.

Title retrieval over the 4,000-title haystack: **93.8% correct at rank 1**, 94.2% in
the top 5, 5.2% returning nothing at all.

Speed: 100,000 titles index in about 9 s, and a query costs ~0.2 ms. The `partial`
pass gathers candidates from the rarest query words, so a title list with a normal
vocabulary stays fast no matter how common `der` is.

What still fails is mostly linking-element variation inside compounds
(`Traumzeit`/`Traumeszeit`, `Fischersfrau`/`Fischerfrau`) and hyphenation
(`Mordschloß`/`Mord-Schloß`). If your titles are long, the `partial` pass usually
rescues these; if they are two words, they may miss.

## Caveats

- The unchanged modern form is returned as a candidate when the requested period
  reaches past the 1901 conference, since the reform spellings were valid from 1902.
  Pass `include_identity=False` to suppress it, or `period=(1780, 1900)`.
- Rule-generated variants are plausible, not attested. Filter on `v.attested` if you
  need ground truth only.
- The corpus attestations carry **no date**: the lexicon aggregates over the whole
  corpus, so `period=` can only filter them indirectly, by dropping variants that
  exactly match what a rule outside the requested window would produce (`frey` is
  suppressed for `period=(1880, 1920)` this way). Rule-generated variants are dated
  properly. Narrow period queries are therefore a good deal weaker than broad ones.
- The corpus behind the lexicon is literary and mostly 1780–1900; scientific and
  administrative vocabulary is thinner.
- Regional and printer-house variation (Prussian vs. Bavarian conventions for triple
  consonants, for instance) is not modelled.
- The conflation key is lossy by design and only meaningful when **both** sides pass
  through it. It is not a normalisation and not reversible: `Hölle`, `Höhle`, `hohle`
  and `Holle` share one key.
- `modernize()` produces pre-1996 spelling (`Proceß → Prozeß`, not `Prozess`), because
  that is the state of the language the corpus was aligned against and vowel length
  cannot be read off the spelling. Use `key()` if you need present-day forms to line
  up with its output.

## Rebuilding the data

```
uv pip install -e ".[mine]"
python tools/mine_dtaec.py
```

## Sources

- Bryan Jurish, *Finite-State Canonicalization Techniques for Historical German*
  (Diss. Potsdam, 2012) — the reference work on the normalisation direction.
- Anton Ehrmanntraut, *Historical German Text Normalization Using Type- and
  Token-Based Language Modeling* ([arXiv:2409.02841](https://arxiv.org/abs/2409.02841))
  — source of the DTA-EC lexicon used here.
- [Deutsche Rechtschreibung im späten 19. Jahrhundert](https://de.wikipedia.org/wiki/Deutsche_Rechtschreibung_im_sp%C3%A4ten_19._Jahrhundert)
  — the rule inventory in `rules.py` follows this.

## License

Dual, and the split matters:

- **Code** — MIT. See [`LICENSE`](LICENSE).
- **Bundled lexicons** (`src/schreibvarianten/data/*.tsv.gz`) — CC BY-NC 4.0. See
  [`LICENSE-DATA`](LICENSE-DATA).

The lexicons come from the DTA-EC lexicon, released CC0, which is itself derived from
Deutsches Textarchiv material published under CC BY-NC. Rather than lean on the CC0
dedication to clear that, this package passes the non-commercial condition through.
So: research and teaching are fine with attribution; commercial use of the code is
fine; commercial use of the shipped data is not granted here, and you would need to
either clear it with the rights holders or rebuild the tables from a source you are
licensed for. `tools/mine_dtaec.py` shows exactly what the build does, and the package
runs on any tables in the same format.
