"""Names to phonemes (ARPAbet), the shared first step for every script writer.

English-language names use CMUdict. Other names use spelling rules for the
person's language (ISO 639-1 code), so a German Schmidt is not read as English.
One extra phoneme is used beyond ARPAbet: "X" for the sound of German/Dutch/
Spanish ch/j/g (as in Bach), which English lacks.

Every phoneme comes with the spelling letters it came from where known, so
writers can keep doubled letters and take reduced vowels from the spelling.
"""
import re
import unicodedata

from gothic.transliterate import _cmu, _vowel_groups, strip_diacritics

VOWEL_LETTER = {"a": "AA1", "e": "EH1", "i": "IY1", "o": "OW1", "u": "UW1", "y": "IY1",
                "ä": "EH1", "ö": "EH1", "ü": "UW1", "å": "OW1", "ø": "EH1", "æ": "EH1"}

# Per-language spelling rules: (letters, phonemes), longest first, tried
# before the generic table.
LANG = {
    "de": [("tsch", ["CH"]), ("sch", ["SH"]), ("ch", ["X"]), ("ei", ["AY1"]), ("ai", ["AY1"]),
           ("eu", ["OY1"]), ("äu", ["OY1"]), ("ie", ["IY1"]), ("au", ["AW1"]), ("tz", ["T", "S"]),
           ("z", ["T", "S"]), ("v", ["F"]), ("w", ["V"]), ("j", ["Y"]), ("s", ["S"])],
    "nl": [("sch", ["S", "X"]), ("ch", ["X"]), ("g", ["X"]), ("oe", ["UW1"]), ("ij", ["AY1"]),
           ("ei", ["AY1"]), ("ui", ["AW1"]), ("aa", ["AA1"]), ("ee", ["EY1"]), ("oo", ["OW1"]),
           ("j", ["Y"]), ("v", ["F"]), ("w", ["V"])],
    "es": [("ch", ["CH"]), ("ll", ["Y"]), ("ñ", ["N", "Y"]), ("qu", ["K"]), ("j", ["X"]),
           ("ge", ["X", "EH1"]), ("gi", ["X", "IY1"]), ("z", ["S"]), ("h", []), ("v", ["B"])],
    "pt": [("ch", ["SH"]), ("nh", ["N", "Y"]), ("lh", ["L", "Y"]), ("qu", ["K"]), ("j", ["ZH"]),
           ("ç", ["S"]), ("ão", ["AW1"]), ("h", [])],
    "it": [("gli", ["L", "Y", "IY1"]), ("gn", ["N", "Y"]), ("sch", ["S", "K"]), ("sci", ["SH", "IY1"]),
           ("sce", ["SH", "EH1"]), ("cch", ["K"]), ("ch", ["K"]), ("gh", ["G"]), ("ci", ["CH", "IY1"]),
           ("ce", ["CH", "EH1"]), ("gi", ["JH", "IY1"]), ("ge", ["JH", "EH1"]), ("z", ["T", "S"]), ("h", [])],
    "fr": [("eau", ["OW1"]), ("ou", ["UW1"]), ("oi", ["W", "AA1"]), ("ch", ["SH"]), ("qu", ["K"]),
           ("au", ["OW1"]), ("ai", ["EH1"]), ("ei", ["EH1"]), ("eu", ["ER1"]), ("j", ["ZH"]),
           ("ge", ["ZH", "EH1"]), ("gi", ["ZH", "IY1"]), ("h", [])],
    "pl": [("szcz", ["SH", "CH"]), ("sz", ["SH"]), ("cz", ["CH"]), ("rz", ["ZH"]), ("ch", ["X"]),
           ("dz", ["D", "Z"]), ("c", ["T", "S"]), ("w", ["V"]), ("j", ["Y"]), ("ł", ["W"]),
           ("ś", ["SH"]), ("ć", ["CH"]), ("ż", ["ZH"]), ("ź", ["ZH"]), ("ń", ["N"])],
    "cs": [("ch", ["X"]), ("c", ["T", "S"]), ("č", ["CH"]), ("š", ["SH"]), ("ž", ["ZH"]),
           ("ř", ["R", "ZH"]), ("j", ["Y"]), ("w", ["V"])],
    "sv": [("skj", ["SH"]), ("sj", ["SH"]), ("stj", ["SH"]), ("tj", ["CH"]), ("j", ["Y"]), ("w", ["V"])],
    "da": [("sj", ["SH"]), ("j", ["Y"]), ("w", ["V"])],
    "nb": [("skj", ["SH"]), ("sj", ["SH"]), ("kj", ["CH"]), ("j", ["Y"]), ("w", ["V"])],
    "fi": [("j", ["Y"]), ("w", ["V"])],
    "zh": [("zh", ["JH"]), ("ch", ["CH"]), ("sh", ["SH"]), ("x", ["SH"]), ("q", ["CH"]),
           ("j", ["JH"]), ("c", ["T", "S"]), ("z", ["D", "Z"]), ("ng", ["NG"])],
    "ja": [("tsu", ["T", "S", "UW1"]), ("shi", ["SH", "IY1"]), ("chi", ["CH", "IY1"]),
           ("sh", ["SH"]), ("ch", ["CH"]), ("ts", ["T", "S"]), ("j", ["JH"]), ("ō", ["OW1"]),
           ("ū", ["UW1"])],
    "id": [("sy", ["SH"]), ("ng", ["NG"]), ("ny", ["N", "Y"]), ("c", ["CH"]), ("j", ["JH"]), ("y", ["Y"])],
    "ms": [("sy", ["SH"]), ("ng", ["NG"]), ("ny", ["N", "Y"]), ("c", ["CH"]), ("j", ["JH"]), ("y", ["Y"])],
}
LANG["tr"] = [("c", ["JH"]), ("ç", ["CH"]), ("ş", ["SH"]), ("ğ", []), ("ı", ["IH1"]), ("j", ["ZH"])]
LANG["az"] = LANG["tr"]
LANG["sk"] = LANG["cs"]
LANG["nn"] = LANG["no"] = LANG["nb"]

GENERIC = [("š", ["SH"]), ("č", ["CH"]), ("ž", ["ZH"]), ("ś", ["SH"]), ("ć", ["CH"]),
           ("ż", ["ZH"]), ("ź", ["ZH"]), ("ñ", ["N", "Y"]), ("ç", ["CH"]), ("ş", ["SH"]),
           ("ř", ["R", "ZH"]), ("ł", ["W"]), ("ğ", []),
           ("tch", ["CH"]), ("sch", ["SH"]), ("ch", ["CH"]), ("sh", ["SH"]), ("th", ["TH"]),
           ("ph", ["F"]), ("ck", ["K"]), ("qu", ["K", "W"]), ("ng", ["NG"]), ("x", ["K", "S"]),
           ("b", ["B"]), ("d", ["D"]), ("f", ["F"]), ("g", ["G"]), ("h", ["HH"]), ("j", ["JH"]),
           ("k", ["K"]), ("l", ["L"]), ("m", ["M"]), ("n", ["N"]), ("p", ["P"]), ("q", ["K"]),
           ("r", ["R"]), ("s", ["S"]), ("t", ["T"]), ("v", ["V"]), ("w", ["W"]), ("z", ["Z"])]
KEEP = set("äöüåøæñłśćżźńčšžřçãõōūşğı")


def spelling_phonemes(word, lang=None):
    """Phonemes from spelling, with the person's language rules first."""
    w = "".join(c if c in KEEP else strip_diacritics(c) for c in word.lower())
    w = re.sub(r"([bcdfgklmnprstvz])\1", r"\1", w)  # doubled letters: one sound
    rules = LANG.get(lang, []) + GENERIC
    out, i = [], 0
    while i < len(w):
        c = w[i]
        hit = next(((s, p) for s, p in rules if w.startswith(s, i)), None)
        if hit:
            out += hit[1]
            i += len(hit[0])
            continue
        if c == "c":
            out.append("S" if w[i + 1:i + 2] in ("e", "i", "y") else "K")
        elif c in VOWEL_LETTER:
            v = VOWEL_LETTER[c]
            if not (out and out[-1] == v):  # aa, ee -> one vowel
                out.append(v)
        else:
            c2 = strip_diacritics(c)
            if c2 in VOWEL_LETTER:
                out.append(VOWEL_LETTER[c2])
            elif c2 != c:
                hit2 = next((p for s, p in GENERIC if s == c2), None)
                out += hit2 or []
        i += 1
    return out


def word_phonemes(word, lang="en"):
    """(phonemes, from_dictionary) for one word."""
    key = strip_diacritics(word).lower()
    if lang == "en" and key == word.lower():
        pron = _cmu().get(key)
        if pron:
            return pron[0], True
    return spelling_phonemes(word, lang), False


def reduced_vowel_letters(phones, spelling):
    """Map indexes of unstressed reduced vowels to their single spelling letter."""
    groups = _vowel_groups(spelling.lower())
    idx = [i for i, p in enumerate(phones) if p[-1].isdigit()]
    if len(groups) != len(idx):
        return {}
    return {i: g for i, g in zip(idx, groups) if phones[i] in ("AH0", "IH0", "ER0") and len(g) == 1}


def split_name(name):
    """Words of a name, keeping hyphens and initials as separate tokens."""
    if any(ord(c) > 0x24F and not unicodedata.combining(c) for c in name):
        raise ValueError(f"not a Latin-script name: {name!r}")
    return re.findall(r"[A-Za-zÀ-ɏ']+\.?|-", name)
