import pytest

from schreibvarianten import TitleIndex, key, modernize, title_variants

HAYSTACK = [
    ("Das Schloß der Luſt", "Musaeus"),
    ("Die Leiden des jungen Werthers", "Goethe"),
    ("Der Thurm zu Babel", "Gerstäcker"),
    ("Die Wahlverwandtſchaften", "Goethe"),
    ("Der Proceß um des Eſels Schatten", "Wieland"),
    ("Das Käthchen von Heilbronn", "Kleist"),
    ("Peter Schlemihls wundersame Geſchichte", "Chamisso"),
    ("Bilder aus der deutſchen Vergangenheit", "Freytag"),
    ("Die Ritter vom Geiſte", "Gutzkow"),
    ("Aus dem Leben eines Taugenichts", "Eichendorff"),
]


@pytest.fixture(scope="module")
def index():
    return TitleIndex(HAYSTACK)


@pytest.mark.parametrize(
    "query, author",
    [
        ("Das Schloss der Lust", "Musaeus"),
        ("Der Turm zu Babel", "Gerstäcker"),
        ("Die Wahlverwandtschaften", "Goethe"),
        ("Der Prozess um des Esels Schatten", "Wieland"),
        ("Das Kätchen von Heilbronn", "Kleist"),
        ("Peter Schlemihls wundersame Geschichte", "Chamisso"),
        ("Bilder aus der deutschen Vergangenheit", "Freytag"),
        ("Die Ritter vom Geiste", "Gutzkow"),
        ("Aus dem Leben eines Taugenichts", "Eichendorff"),
    ],
)
def test_modern_query_finds_the_historical_title(index, query, author):
    found = index.find(query)
    assert found, f"nothing found for {query!r}"
    assert found[0].payload == author


def test_inflectional_difference_still_matches(index):
    found = index.find("Die Leiden des jungen Werther")
    assert found[0].payload == "Goethe"


def test_partial_title_matches(index):
    found = index.find("Wahlverwandtschaften")
    assert found[0].payload == "Goethe"


def test_unrelated_query_returns_nothing(index):
    assert index.find("Die Verwandlung") == []


def test_empty_index_and_query():
    assert TitleIndex().find("irgendwas") == []
    assert TitleIndex(HAYSTACK).find("") == []


def test_payload_is_optional():
    ix = TitleIndex(["Der Thurm zu Babel"])
    assert ix.find("Der Turm zu Babel")[0].payload is None


def test_level_and_score_are_reported(index):
    top = index.find("Das Schloss der Lust")[0]
    assert top.level == "orthographic"
    assert top.score == 1.0


def test_index_grows(index):
    ix = TitleIndex()
    assert len(ix) == 0
    ix.add("Der Thurm zu Babel", "x")
    assert len(ix) == 1


class TestKey:
    @pytest.mark.parametrize(
        "modern, historical",
        [
            ("Das Schloss der Lust", "Das Schloß der Luſt"),
            ("Tür", "Thür"),
            ("Kultur", "Cultur"),
            ("frei", "frey"),
            ("Elefant", "Elephant"),
            ("Zentrum", "Centrum"),
            ("studieren", "studiren"),
            ("Ergebnis", "Ergebniß"),
            ("Literatur", "Litteratur"),
            ("Nation", "Nazion"),
            ("Zepter", "Scepter"),
            ("tot", "todt"),
            ("Kaiser", "Kayser"),
            ("rau", "rauh"),
            ("Schifffahrt", "Schiffahrt"),
        ],
    )
    def test_conflates(self, modern, historical):
        assert key(modern) == key(historical)

    @pytest.mark.parametrize(
        "a, b",
        [("Schloss", "Schlacht"), ("Lust", "List"), ("Tür", "Tier"), ("Kultur", "Kutter")],
    )
    def test_keeps_distinct_words_apart(self, a, b):
        assert key(a) != key(b)

    def test_morphology_absorbs_inflection(self):
        assert key("Werthers", morphology=True) == key("Werther", morphology=True)
        assert key("Auge", morphology=True) == key("Aug", morphology=True)
        assert key("anderen", morphology=True) == key("andern", morphology=True)

    def test_morphology_is_off_by_default(self):
        assert key("Werthers") != key("Werther")


class TestModernize:
    def test_rewrites_known_historical_forms(self):
        assert modernize("Die Thür des Schloſſes") .startswith("Die Tür")

    def test_leaves_unknown_words_alone(self):
        assert "Quxbar" in modernize("Quxbar")

    def test_output_is_pre1996(self):
        # Documented behaviour: the corpus was aligned against pre-reform editions.
        assert modernize("Proceß") == "Prozeß"


class TestTitleVariants:
    def test_generates_phrase_spellings(self):
        out = title_variants("Das Schloss der Lust", long_s=True)
        assert "Das Schloß der Luſt" in out

    def test_respects_the_limit(self):
        assert len(title_variants("Die Freiheit der Kultur", limit=3)) <= 3

    def test_keeps_word_order(self):
        for phrase in title_variants("Der Turm zu Babel"):
            assert len(phrase.split()) == 4
