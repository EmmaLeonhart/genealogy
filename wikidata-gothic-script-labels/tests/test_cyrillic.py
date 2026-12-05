import re

import pytest

from names.cyrillic import to_cyrillic


@pytest.mark.parametrize("name, variant, expected", [
    ("John McCain", "tt", "Җон Маккейн"),        # existing tt label
    ("Kirk Douglas", "tt", "Кирк Даглас"),       # tt label: Кирк Дуглас (spelling-based u)
    ("Donald Trump", "cu", "Доналдъ Трампъ"),     # existing cu label
    ("Ronald Reagan", "cu", "Роналдъ Рєиганъ"),  # existing cu label
    ("Kurt Russell", "tt", "Курт Рассел"),        # no word-final double
    ("Evangeline Lilly", "tt", "Евенҗелайн Лилли"),  # double on the right l
])
def test_names(name, variant, expected):
    assert to_cyrillic(name, variant=variant) == expected


def test_initial_is_the_letter_not_its_name():
    assert to_cyrillic("F. Rowland", variant="tt").startswith("Ф.")


def test_tatar_letters():
    out = to_cyrillic("Herbert Jones", variant="tt")
    assert out.startswith("Һ") and "Җ" in out


def test_old_church_slavonic_endings():
    for w in to_cyrillic("Donald Trump Bush", variant="cu").split():
        assert w[-1] in "ъьаєиоꙗю"


@pytest.mark.parametrize("name, lang, expected", [
    ("José Mujica", "es", "Хосе Мухика"),
    ("Nováková", "cs", "Новакова"),
    ("Klaus Tröger", "de", "Клаус Трегер"),
])
def test_other_languages_use_spelling_rules(name, lang, expected):
    assert to_cyrillic(name, lang, "tt") == expected


def test_only_cyrillic_output():
    out = to_cyrillic("Gizdavic-Nikolaidis Schwarzenegger Xavier", variant="cu")
    assert not re.search(r"[A-Za-z]", out)


@pytest.mark.parametrize("name, lang, expected", [
    ("Šarūnas", "lt", "Шарунас"),   # diacritic letters without per-language rules
    ("Tuzcu", "tr", "Тузҗу"),      # Turkish c (Tatar writes the j-sound җ)
])
def test_diacritics_and_turkish(name, lang, expected):
    assert to_cyrillic(name, lang, "tt") == expected


def test_old_church_slavonic_no_sign_after_vowel():
    assert to_cyrillic("Tuzcu", "tr", "cu").endswith("оу")
