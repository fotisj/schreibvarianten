import re

import pytest

from schreibvarianten import LEVELS, query_tokens

# Modern word -> a spelling it really has on a 19th-century page.
CASES = [
    ("Tür", "Thür"),
    ("Kultur", "Cultur"),
    ("Lust", "Luſt"),
    ("Schloss", "Schloß"),
    ("Elefant", "Elephant"),
    ("studieren", "studiren"),
    ("frei", "frey"),
    ("Ergebnis", "Ergebniß"),
    ("Turm", "Thurm"),
    ("Teil", "Theil"),
    ("tot", "todt"),
    ("Kaiser", "Kayser"),
    ("rau", "rauh"),
    ("Nation", "Nazion"),
    ("Türschloss", "Thürschloß"),
    ("Zentrum", "Centrum"),
    ("Wasser", "Waſſer"),
    ("Missverständnis", "Mißverſtändniß"),
]


def match(word, target, **kwargs):
    pattern = query_tokens(word, **kwargs)[0].pattern
    return re.fullmatch(pattern, target, re.IGNORECASE) is not None


@pytest.mark.parametrize("modern, historical", CASES)
@pytest.mark.parametrize("level", ["balanced", "loose"])
def test_pattern_matches_the_historical_form(modern, historical, level):
    assert match(modern, historical, level=level)


@pytest.mark.parametrize("modern, historical", CASES)
@pytest.mark.parametrize("level", LEVELS)
def test_pattern_also_matches_the_modern_form(modern, historical, level):
    # The modern spelling must never stop matching: it is often what stands in the
    # later volumes of a reference work.
    assert match(modern, modern, level=level)


class TestShape:
    def test_one_token_per_word_in_order(self):
        tokens = query_tokens("Das Schloss der Lust")
        assert [t.source for t in tokens] == ["Das", "Schloss", "der", "Lust"]

    def test_patterns_are_lowercase_and_compile(self):
        for t in query_tokens("Die Leiden des jungen Werthers"):
            assert t.pattern == t.pattern.lower()
            re.compile(t.pattern)

    def test_patterns_are_safe_to_embed(self):
        tokens = query_tokens("Der Turm zu Babel")
        joined = r"\W+".join(t.pattern for t in tokens)
        assert re.search(joined, "Der Thurm zu Babel", re.IGNORECASE)

    def test_word_internal_punctuation_is_dropped(self):
        # Pointing varies too much between reference works to be worth matching.
        (token,) = query_tokens("Faust.")
        assert re.fullmatch(token.pattern, "Faust", re.IGNORECASE)

    def test_hyphens_are_escaped_not_live(self):
        (token,) = query_tokens("Sturm-Lied")
        assert re.fullmatch(token.pattern, "Sturm-Lied", re.IGNORECASE)
        assert not re.fullmatch(token.pattern, "SturmXLied", re.IGNORECASE)

    def test_varies_flag(self):
        by_source = {t.source: t for t in query_tokens("der Turm")}
        assert by_source["der"].varies is False
        assert by_source["Turm"].varies is True

    def test_punctuation_only_tokens_are_dropped(self):
        assert [t.source for t in query_tokens("Faust - Erster Teil")] == [
            "Faust", "Erster", "Teil",
        ]

    def test_empty_input(self):
        assert query_tokens("") == []

    def test_unknown_level_rejected(self):
        with pytest.raises(ValueError):
            query_tokens("Tür", level="wild")


class TestWeight:
    def test_function_words_score_low(self):
        weights = {t.source: t.weight for t in query_tokens("Das Schloss der Lust in zu und")}
        for stop in ("der", "in", "zu", "und", "Das"):
            assert weights[stop] < 0.2, stop
        assert weights["Schloss"] > 0.3
        assert weights["Lust"] > 0.3

    def test_short_function_words_are_not_treated_as_rare(self):
        # They fall below the compound-stem table's length cut-off; the frequency
        # table has to come from elsewhere or they look like the rarest words there are.
        assert query_tokens("zu")[0].weight < 0.2
        assert query_tokens("in")[0].weight < 0.2

    def test_unknown_words_score_high(self):
        assert query_tokens("Schlemihl")[0].weight > 0.8

    def test_ss_words_are_weighted_under_their_base_form(self):
        assert query_tokens("Schloss")[0].weight < 0.8


class TestLevels:
    def test_tight_uses_attested_evidence_including_compounds(self):
        assert match("Türschloss", "Thürschloß", level="tight")

    def test_tight_declines_rule_only_guesses(self):
        # No corpus evidence for this coinage, so tight offers nothing but the word.
        assert not match("Zentralkultur", "Centralcultur", level="tight")
        assert match("Zentralkultur", "Centralcultur", level="loose")

    def test_loose_admits_unattested_variation(self):
        assert match("Kultur", "Culthur", level="loose")
        assert not match("Kultur", "Culthur", level="balanced")

    def test_loose_is_a_superset_of_balanced(self):
        for modern, historical in CASES:
            if match(modern, historical, level="balanced"):
                assert match(modern, historical, level="loose"), modern


class TestOrthographyDetails:
    def test_long_s_is_admitted(self):
        assert match("Lust", "Luſt")
        assert match("Wasser", "Waſſer")

    def test_sz_offered_only_where_the_s_closes_a_syllable(self):
        assert match("Schloss", "Schloß")
        # Renaissance is French and its ss is between vowels: no ß, ever.
        assert not match("Renaissance", "Renaißance")
        assert not match("Wasser", "Waßer")

    def test_compound_may_be_hyphenated(self):
        assert match("Türschloss", "Thür-Schloß")
        assert match("Türschloss", "Thürschloß")

    def test_short_words_are_not_split(self):
        # "Leiden" is not Lei + den, and must not admit a hyphen.
        assert not match("Leiden", "Lei-den")

    def test_hyphen_can_be_disabled(self):
        assert not match("Türschloss", "Thür-Schloß", hyphen=False)


class TestInflection:
    def test_off_by_default(self):
        assert not match("Werther", "Werthers")

    def test_on_when_asked(self):
        assert match("Werther", "Werthers", inflection=True)

    def test_corpus_inflection_does_not_leak_in(self):
        # The lexicon attests "jungens" for "jungen", but that is an ending, not a
        # spelling, and the default must not quietly absorb it.
        assert not match("jungen", "jungens")


class TestPeriod:
    def test_period_narrows_the_pattern(self):
        assert match("frei", "frey", period=(1780, 1830))
        assert not match("frei", "frey", period=(1880, 1920))
