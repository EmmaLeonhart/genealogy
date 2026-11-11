import pytest

from gothic.transliterate import to_gothic, _from_spelling


# Names checked against their Gothic Wikipedia titles (exact unless noted).
@pytest.mark.parametrize("latin, gothic", [
    ("Bob Marley", "𐌱𐌰𐌿𐌱 𐌼𐌰𐍂𐌻𐌴𐌹"),
    ("Will Smith", "𐍅𐌹𐌻𐌻 𐍃𐌼𐌹𐌸"),
    ("Pete Seeger", "𐍀𐌴𐌹𐍄 𐍃𐌴𐌹𐌲𐌰𐌹𐍂"),
    ("Kevin Costner", "𐌺𐌰𐌹𐌱𐌹𐌽 𐌺𐌰𐌿𐍃𐍄𐌽𐌰𐌹𐍂"),  # Gothic WP: 𐌺𐌰𐌹𐌸𐌹𐌽 (v as 𐌸, minority form)
])
def test_precedent_names(latin, gothic):
    assert to_gothic(latin) == gothic


def test_doubled_letters_stay_double():
    assert to_gothic("Will") == "𐍅𐌹𐌻𐌻"


def test_initials_keep_dots():
    assert to_gothic("J. K.").startswith("𐌾. 𐌺.")


def test_apostrophe_and_hyphen_kept():
    assert "'" in to_gothic("O'Toole")
    assert "-" in to_gothic("Ulla-Britt")


def test_output_is_gothic_script_only():
    out = to_gothic("Budi Santoso")
    assert all(0x10330 <= ord(c) <= 0x1034F or c == " " for c in out)


@pytest.mark.parametrize("word, gothic", [
    ("novakova", "𐌽𐍉𐌱𐌰𐌺𐍉𐌱𐌰"),   # open-syllable o -> 𐍉, v -> 𐌱
    ("berg", "𐌱𐌰𐌹𐍂𐌲"),           # closed-syllable e -> 𐌰𐌹
    ("cesar", "𐍃𐌴𐍃𐌰𐍂"),          # c before e -> 𐍃
    ("schmid", "𐍃𐌾𐌼𐌹𐌳"),
    ("xavy", "𐌺𐍃𐌰𐌱𐌴𐌹"),          # x -> 𐌺𐍃, final y -> 𐌴𐌹
])
def test_spelling_fallback(word, gothic):
    assert _from_spelling(word) == gothic


def test_rejects_non_latin():
    with pytest.raises(ValueError):
        to_gothic("樣")


from gothic.transliterate import pick_language


@pytest.mark.parametrize("langs, picked", [
    (set(), "en"),                 # unknown: CMUdict as before
    ({"en"}, "en"),
    ({"en", "fr"}, "en"),          # Canada
    ({"fr"}, "fr"),                # French alone is not English
    ({"cs", "sk"}, "cs"),
    ({"da", "fo", "kl"}, "da"),
])
def test_pick_language(langs, picked):
    assert pick_language(langs) == picked


@pytest.mark.parametrize("name, lang, gothic", [
    ("Matsuo Bashō", "ja", "𐌼𐌰𐍄𐍃𐌿𐍉 𐌱𐌰𐍃𐌾𐍉"),          # exact Gothic Wikipedia title
    ("Mujica", "es", "𐌼𐌿𐍇𐌹𐌺𐌰"),                       # Gothic Wikipedia: 𐍇𐌰𐌿𐍃𐌴 𐌼𐌿𐍇𐌹𐌺𐌰
    ("Bismarck", "de", "𐌱𐌹𐍃𐌼𐌰𐍂𐌺"),                    # ck is one 𐌺
    ("Weichelt", "de", "𐍅𐌰𐌹𐌷𐌰𐌹𐌻𐍄"),                   # German ch -> 𐌷
    ("Dvořák", "cs", "𐌳𐌱𐍉𐍂𐌶𐌰𐌺"),                      # ř -> 𐍂𐌶 as in Gothic Wikipedia
    ("Sebastian", "de", "𐍃𐌴𐌱𐌰𐍃𐍄𐌹𐌰𐌽"),                 # no English pronunciation
])
def test_language_rules(name, lang, gothic):
    assert to_gothic(name, lang) == gothic
