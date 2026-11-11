"""Adapt Latin-script personal names into Toki Pona (rules: docs/toki-pona-names.md).

    >>> to_toki_pona("Justin Bieber", person=True)
    'jan Sasin Pipa'
"""
import re
import unicodedata

from gothic.transliterate import _cmu, _vowel_groups, strip_diacritics

VOWEL = {"AA": "a", "AE": "a", "AH": "a", "AO": "o", "AW": "a", "AY": "a", "EH": "e",
         "ER": "e", "EY": "e", "IH": "i", "IY": "i", "OW": "o", "OY": "o", "UH": "u", "UW": "u"}
CONS = {"B": "p", "P": "p", "D": "t", "T": "t", "TH": "t", "DH": "t", "G": "k", "K": "k",
        "F": "p", "V": "w", "S": "s", "Z": "s", "SH": "s", "ZH": "s", "CH": "s", "JH": "s",
        "M": "m", "N": "n", "NG": "n", "L": "l", "R": "l", "W": "w", "Y": "j", "HH": ""}


def _spelling_phones(word):
    """Rough phoneme list from spelling, in CMUdict's notation."""
    w = strip_diacritics(word).lower()
    w = re.sub(r"(.)\1", r"\1", w)  # collapse doubled letters
    seq = [("sch", ["SH"]), ("tch", ["CH"]), ("ch", ["CH"]), ("sh", ["SH"]), ("th", ["T"]),
           ("ph", ["F"]), ("ck", ["K"]), ("qu", ["K", "W"]), ("ng", ["NG"]), ("x", ["K", "S"])]
    single = {"b": "B", "d": "D", "f": "F", "g": "G", "h": "HH", "j": "Y", "k": "K", "l": "L",
              "m": "M", "n": "N", "p": "P", "q": "K", "r": "R", "s": "S", "t": "T", "v": "V",
              "w": "W", "z": "Z"}
    vowels = {"a": "AA1", "e": "EH1", "i": "IY1", "o": "OW1", "u": "UW1", "y": "IY1"}
    out, i = [], 0
    while i < len(w):
        for src, ph in seq:
            if w.startswith(src, i):
                out += ph
                i += len(src)
                break
        else:
            c = w[i]
            if c == "c":
                out.append("S" if w[i + 1:i + 2] in ("e", "i", "y") else "K")
            elif c in vowels:
                if not (out and out[-1] == vowels[c]):  # ee, oo -> one vowel
                    out.append(vowels[c])
            elif c in single:
                out.append(single[c])
            i += 1
    return out


def _adapt(phones, spelling=""):
    # Unstressed reduced vowels are taken from the spelling (Justin -> Sasin).
    groups = _vowel_groups(spelling) if spelling else []
    vowel_idx = [i for i, p in enumerate(phones) if p[-1].isdigit()]
    aligned = dict(zip(vowel_idx, groups)) if len(groups) == len(vowel_idx) else {}
    items = []
    for i, p in enumerate(phones):
        base = re.sub(r"\d", "", p)
        if base in VOWEL:
            if p in ("AH0", "IH0") and len(aligned.get(i, "")) == 1:
                v = {"y": "i"}.get(aligned[i], aligned[i])
            else:
                v = "a" if p in ("AH0", "ER0") else VOWEL[base]
            items.append(("V", v))
            if base == "ER" and p != "ER0":
                items.append(("C", "R"))
        elif base == "R":
            items.append(("C", "R"))
        elif base == "NG":
            items.append(("C", "n"))
            items.append(("C", "k"))
        else:
            c = CONS[base]
            if c:
                items.append(("C", c))
    # Build syllables: each vowel takes at most one onset consonant; n may close.
    out, cluster = [], []
    for kind, val in items:
        if kind == "C":
            cluster.append(val)
            continue
        onset = ""
        if out and cluster and cluster[0] in ("n", "m") and len(cluster) > 1:
            out.append("n")
            cluster = cluster[1:]
        for c in cluster:
            if c == "R":
                c = "l" if not out or c is cluster[-1] else ""
            if c:
                onset = c
                break
        if out and not onset and out[-1][-1] in "aeiou":
            # Vowel hiatus: glide after i/e and o/u, else merge.
            glide = "j" if out[-1][-1] in "ie" else "w" if out[-1][-1] in "ou" else ""
            if glide and glide + val not in ("ji", "wo", "wu"):
                onset = glide
            else:  # merge into the previous vowel (ji/wu would be forbidden)
                cluster = []
                continue
        out.append(onset + val)
        cluster = []
    if cluster and cluster[0] in ("n", "m") and out:
        out.append("n")
    word = "".join(out)
    # Forbidden syllables and nasal clusters.
    word = re.sub(r"ti", "si", word)
    word = re.sub(r"ji", "i", word)
    word = re.sub(r"wo", "o", word)
    word = re.sub(r"wu", "u", word)
    word = re.sub(r"n(?=[nm])", "", word)
    return word


def word_to_toki_pona(word, lang="en"):
    key = strip_diacritics(word).lower()
    if not re.search(r"[a-z]", key):
        return ""
    pron = _cmu().get(key) if lang == "en" else None
    phones = pron[0] if pron else _spelling_phones(word)
    w = _adapt(phones, key if pron else "")
    return w[:1].upper() + w[1:]


def to_toki_pona(name, person=False, lang="en"):
    """Adapt a full name; person=True adds the 'jan' head noun."""
    if any(ord(c) > 0x24F and not unicodedata.combining(c) for c in name):
        raise ValueError(f"not a Latin-script name: {name!r}")
    words = [word_to_toki_pona(w, lang) for w in re.split(r"[\s\-]+", name.replace(".", " "))]
    words = [w for w in words if w]
    return ("jan " if person else "") + " ".join(words)


if __name__ == "__main__":
    import sys
    sys.stdout.reconfigure(encoding="utf-8")
    for arg in sys.argv[1:]:
        print(arg, "->", to_toki_pona(arg, person=True))
