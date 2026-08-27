import pytest

from schreibvarianten import Generator, explain, variants
from schreibvarianten.prereform import to_pre1996


@pytest.mark.parametrize(
    "word, expected",
    [
        ("Tür", "Thür"),
        ("Kultur", "Cultur"),
        ("rau", "rauh"),
        ("frei", "frey"),
        ("Kuss", "Kuß"),
        ("Elefant", "Elephant"),
        ("Türschloss", "Thürschloß"),
        ("Ergebnis", "Ergebniß"),
        ("studieren", "studiren"),
        ("Zentrum", "Centrum"),
        ("Tor", "Thor"),
        ("Teil", "Theil"),
        ("Missverständnis", "Mißverständniß"),
        ("Fotografie", "Photographie"),
    ],
)
def test_expected_variant_is_offered(word, expected):
    assert expected in variants(word)


@pytest.mark.parametrize(
    "word, expected",
    [
        ("Türschloss", "Türschloß"),  # the post-1901 spelling is valid 1902-1920
        ("Lust", "Lust"),
        ("Elefant", "Elefant"),
    ],
)
def test_unchanged_forms_are_kept_when_the_period_allows(word, expected):
    assert expected in variants(word)


def test_ranking_puts_the_attested_form_first():
    assert variants("Tür")[0] == "Thür"
    assert variants("Kultur")[0] == "Cultur"


class TestAdelungSz:
    """ss became ß only where the s-sound closed the syllable."""

    @pytest.mark.parametrize(
        "word, expected",
        [
            ("Kuss", "kuß"),
            ("Schloss", "schloß"),
            ("dass", "daß"),
            ("Fluss", "fluß"),
            ("gewusst", "gewußt"),
            ("essbar", "eßbar"),
            ("Fassbier", "faßbier"),
            ("Nussschale", "nußschale"),
            ("Schlussstrich", "schlußstrich"),
        ],
    )
    def test_converted(self, word, expected):
        assert to_pre1996(word.lower())[0] == expected

    @pytest.mark.parametrize("word", ["Wasser", "Küsse", "hassen", "Missetat"])
    def test_left_alone_between_vowels(self, word):
        assert "ß" not in to_pre1996(word.lower())[0]

    def test_not_applied_across_a_compound_seam(self):
        # Haus + Schlüssel: two separate s, not the fortis-s.
        assert to_pre1996("hausschlüssel")[0] == "hausschlüssel"


class TestReform1996:
    @pytest.mark.parametrize(
        "word, expected",
        [
            ("Schifffahrt", "schiffahrt"),
            ("Betttuch", "bettuch"),
            ("rau", "rauh"),
            ("Gräuel", "greuel"),
            ("Stängel", "stengel"),
            ("selbstständig", "selbständig"),
        ],
    )
    def test_reversed(self, word, expected):
        assert to_pre1996(word.lower())[0] == expected


class TestLongS:
    @pytest.mark.parametrize(
        "word, expected",
        [
            ("Lust", "Luſt"),
            ("Wesen", "Weſen"),
            ("Fenster", "Fenſter"),
            ("Hauses", "Hauſes"),
            ("Wasser", "Waſſer"),
        ],
    )
    def test_long_s_inside_a_component(self, word, expected):
        assert expected in variants(word, long_s=True)

    @pytest.mark.parametrize("word", ["Haus", "das", "Ausdruck", "Arbeitszimmer"])
    def test_round_s_closing_a_word_or_component(self, word):
        # Every s in these words closes a word or a word component, so no variant
        # may carry a long s at all.
        assert not any("ſ" in v for v in variants(word, long_s=True))

    def test_wachstum_keeps_the_seam(self):
        assert "Wachsthum" in variants("Wachstum", long_s=True)
        assert "Wachſthum" not in variants("Wachstum", long_s=True)

    def test_off_by_default(self):
        assert not any("ſ" in v for v in variants("Lust"))


class TestPeriod:
    def test_ey_is_dropped_outside_its_period(self):
        assert "frey" in variants("frei", period=(1780, 1830))
        assert "frey" not in variants("frei", period=(1880, 1920))

    def test_identity_suppressed_before_the_1901_conference(self):
        assert "Tür" not in variants("Tür", period=(1780, 1900))

    def test_include_identity_flag(self):
        assert variants("Tür", include_identity=False) == ["Thür"]


class TestLoanGating:
    """c/k alternation is Latinate vocabulary only."""

    @pytest.mark.parametrize("word", ["Kind", "Kopf", "kaufen", "Kuchen", "kalt"])
    def test_native_words_keep_their_k(self, word):
        assert not any(v.lower().startswith("c") for v in variants(word))

    @pytest.mark.parametrize(
        "word, expected", [("Kultur", "Cultur"), ("Konzert", "Concert"), ("Kritik", "Critik")]
    )
    def test_loans_go_back_to_c(self, word, expected):
        assert expected in variants(word)


class TestEvidence:
    def test_explain_reports_corpus_frequency(self):
        thuer = next(v for v in explain("Tür") if v.form == "Thür")
        assert thuer.attested and thuer.freq and thuer.freq > 100
        assert thuer.source == "lexicon"

    def test_compound_variants_are_labelled(self):
        v = next(v for v in explain("Türschloss") if v.form == "Thürschloß")
        assert v.source == "compound"
        assert "adelung_sz" in v.rules

    def test_min_freq_filters_rare_attestations(self):
        assert "Küße" in variants("Küsse")
        assert "Küße" not in variants("Küsse", min_freq=50)


class TestRobustness:
    @pytest.mark.parametrize("word", ["", "   ", "\n"])
    def test_empty_input(self, word):
        assert variants(word) == []

    def test_unknown_word_still_returns_itself(self):
        assert variants("Blockchain")[0] == "Blockchain"

    def test_casing_is_preserved(self):
        assert variants("tür")[0] == "thür"
        assert variants("TÜR")[0] == "THÜR"

    def test_max_variants_is_respected(self):
        assert len(variants("Freiheit", max_variants=2)) <= 2

    def test_generator_is_reusable(self):
        gen = Generator(period=(1780, 1830))
        assert gen.variants("frei") == gen.variants("frei")
