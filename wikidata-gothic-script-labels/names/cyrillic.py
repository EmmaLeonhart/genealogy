"""Write Latin-script names in Cyrillic: Tatar (tt) and Old Church Slavonic (cu).

Russian-style practical transcription from pronunciation, which is what the
existing tt/cu labels on Wikidata use (Вайнона Райдер, Җон Маккейн; Доналдъ
Трампъ, Роналдъ Рєиганъ). Tatar writes h as һ and j as җ; Old Church Slavonic
writes е as є, у as оу, я as ꙗ, й as и, and ends words in ъ (ь after ж ш ч).

    >>> to_cyrillic("John McCain", variant="tt")
    'Җон Маккейн'
"""
import re

from names.phonemes import reduced_vowel_letters, spelling_phonemes, split_name, word_phonemes
from gothic.transliterate import _vowel_groups, strip_diacritics

CONS = {"B": "б", "CH": "ч", "D": "д", "DH": "д", "F": "ф", "G": "г", "HH": "х", "JH": "дж",
        "K": "к", "L": "л", "M": "м", "N": "н", "NG": "нг", "P": "п", "R": "р", "S": "с",
        "SH": "ш", "T": "т", "TH": "т", "V": "в", "W": "у", "Z": "з", "ZH": "ж", "X": "х"}
LETTER_VOWEL = {"a": "а", "e": "е", "i": "и", "o": "о", "u": "у", "y": "и"}
DOUBLE = {"b": "B", "d": "D", "f": "F", "g": "G", "k": "K", "c": "K", "l": "L", "m": "M",
          "n": "N", "p": "P", "r": "R", "s": "S", "t": "T", "z": "Z"}
IOTATED = {"AA": "я", "AE": "я", "AH": "я", "EH": "е", "EY": "ей", "UW": "ю", "UH": "ю",
           "OW": "йо", "AO": "йо", "IY": "и", "IH": "и", "ER": "ер"}


def _vowel(p, hint, initial):
    base = re.sub(r"\d", "", p)
    if p in ("AH0", "IH0") and hint:
        return LETTER_VOWEL.get(hint, "а")
    if base == "ER":
        if hint in ("o", "a", "u", "i", "y"):  # Kurt -> Курт, Taylor -> Тейлор
            return LETTER_VOWEL[hint] + "р"
        return "ер"
    if base == "AA":
        return "о" if hint == "o" else "а"
    if base in ("AE", "EH"):
        return "э" if initial else "е"
    if base == "EY":
        return "эй" if initial else "ей"
    return {"AH": "а", "AO": "о", "AW": "ау", "AY": "ай", "IH": "и", "IY": "и", "OW": "о",
            "OY": "ой", "UH": "у", "UW": "у"}[base]


def word_to_cyrillic(word, lang="en", variant="tt"):
    if word == "-":
        return "-"
    key = strip_diacritics(word.rstrip(".")).lower()
    initial_only = word.endswith(".") and len(key) == 1
    if initial_only:  # F. -> Ф., not the letter name "ef"
        phones, from_dict = spelling_phonemes(key, lang), False
    else:
        phones, from_dict = word_phonemes(word.rstrip("."), lang)
    groups = _vowel_groups(key)
    vowel_idx = [i for i, p in enumerate(phones) if p[-1].isdigit()]
    hints = {i: g[0] for i, g in zip(vowel_idx, groups)} if len(groups) == len(vowel_idx) else {}
    reduced = reduced_vowel_letters(phones, key) if from_dict else {}
    out, i = [], 0
    while i < len(phones):
        p = phones[i]
        base = re.sub(r"\d", "", p)
        nxt = re.sub(r"\d", "", phones[i + 1]) if i + 1 < len(phones) else None
        if base == "Y" and nxt in IOTATED:
            out += [IOTATED[nxt], ""]  # placeholder keeps out aligned with phones
            i += 2
            continue
        if base == "Y":
            out.append("й")
        elif p[-1].isdigit():
            initial = i == 0 or phones[i - 1][-1].isdigit()
            out.append(_vowel(p, reduced.get(i) or hints.get(i), initial))
        else:
            c = CONS[base]
            if variant == "tt" and base == "HH":
                c = "һ"
            if variant == "tt" and base == "JH":
                c = "җ"
            out.append(c)
        i += 1
    # Keep doubled consonant letters double (Russell -> Рассел).
    # The k-th time a letter is written (a double counts once) is matched to the
    # k-th phoneme for that sound (Lilly -> Лилли, not Ллили).
    for m in re.finditer(r"([bcdfgklmnprstz])\1(?=.)", key):  # not word-final: Russell -> Рассел
        letter = m.group(1)
        k = len(re.findall(rf"{letter}+", key[:m.start()]))
        target = DOUBLE[letter]
        hits = [j for j, p in enumerate(phones) if re.sub(r"\d", "", p) == target]
        if k < len(hits) and len(out[hits[k]]) == 1:
            out[hits[k]] *= 2
    w = "".join(out)
    if variant == "cu":
        w = w.replace("э", "є").replace("е", "є").replace("я", "ꙗ").replace("й", "и")
        w = re.sub(r"(?<![аоꙗ])у", "оу", w)  # Браунъ, not Браоунъ
        if w and w[-1] not in "аєиоꙗюѹу":
            w += "ь" if w[-1] in "жшчщ" else "ъ"
    if initial_only:
        w = w[:2] if w.startswith("дж") else w[:1]
        w += "."
    return w[:1].upper() + w[1:]


def to_cyrillic(name, lang="en", variant="tt"):
    words = [word_to_cyrillic(w, lang, variant) for w in split_name(name)]
    return " ".join(words).replace(" - ", "-")


if __name__ == "__main__":
    import sys
    sys.stdout.reconfigure(encoding="utf-8")
    for v in ("tt", "cu"):
        for arg in sys.argv[1:]:
            print(v, arg, "->", to_cyrillic(arg, variant=v))
