import re

import pytest

from tokipona.transliterate import to_toki_pona


# Existing Wikidata tok labels the rules reproduce exactly.
@pytest.mark.parametrize("name, tok", [
    ("Justin Bieber", "jan Sasin Pipa"),
    ("Stephen Harper", "jan Siwen Apa"),
    ("Melanie Martinez", "jan Melani Masine"),
    ("Fidel Castro", "jan Pite Kaso"),
])
def test_precedent(name, tok):
    assert to_toki_pona(name, person=True) == tok


def test_only_toki_pona_letters():
    out = to_toki_pona("Gizdavic-Nikolaidis Schwarzenegger Xavier Dvořák")
    assert re.fullmatch(r"[ptksmnljwaeiou ]+", out.lower())


def test_no_forbidden_syllables():
    for name in ["Timothy", "Wolfgang", "Woody", "Tim", "Jim"]:
        out = to_toki_pona(name).lower()
        assert not re.search(r"ti|ji|wo|wu|n[nm]", out), (name, out)


def test_name_items_have_no_jan():
    assert not to_toki_pona("Kelly").startswith("jan ")


def test_rejects_non_latin():
    with pytest.raises(ValueError):
        to_toki_pona("王")


def test_no_vowel_pairs():
    for name in ["Jae", "Weißling", "Breitrainer", "Youn"]:
        out = to_toki_pona(name, lang="de").lower()
        assert not re.search(r"[aeiou]{2}", out), (name, out)
