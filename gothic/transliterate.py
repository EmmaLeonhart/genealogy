"""Transliterate Latin-script personal names into Gothic script.

Rules: docs/gothic-transliteration.md (derived from Gothic Wikipedia's titles).
English pronunciations come from CMUdict; names not in CMUdict use spelling
rules.

    >>> to_gothic("Bob Marley")
    '𐌱𐌰𐌿𐌱 𐌼𐌰𐍂𐌻𐌴𐌹'
"""
import re
import unicodedata
from functools import lru_cache

# ARPAbet phoneme -> Gothic. Vowels carry stress digits in CMUdict; stripped here
# except AH, where unstressed (AH0) is schwa.
CONS = {
    "B": "𐌱", "CH": "𐍄𐍃", "D": "𐌳", "DH": "𐌸", "F": "𐍆", "G": "𐌲", "HH": "𐌷",
    "JH": "𐌳𐌾", "K": "𐌺", "L": "𐌻", "M": "𐌼", "N": "𐌽", "NG": "𐌲𐌲", "P": "𐍀",
    "R": "𐍂", "S": "𐍃", "SH": "𐍃𐌾", "T": "𐍄", "TH": "𐌸", "V": "𐌱", "W": "𐍅",
    "Y": "𐌾", "Z": "𐌶", "ZH": "𐍃𐌾",
}
VOWELS = {
    "AA": "𐌰𐌿", "AO": "𐌰𐌿", "AE": "𐌰", "AW": "𐌰𐍅", "AY": "𐌰𐌾", "EH": "𐌰𐌹",
    "ER": "𐌰𐌹𐍂", "EY": "𐌴", "IH": "𐌹", "IY": "𐌴𐌹", "OW": "𐍉", "OY": "𐌰𐌿𐌾",
    "UH": "𐌿", "UW": "𐌿",
}
# Spelling letter -> the phoneme it writes, for keeping doubled letters double.
DOUBLE_OF = {"b": "B", "d": "D", "f": "F", "g": "G", "k": "K", "c": "K", "l": "L",
             "m": "M", "n": "N", "p": "P", "r": "R", "s": "S", "t": "T", "z": "Z"}

# Spelling fallback: longest match first.
SPELL = [
    ("sch", "𐍃𐌾"), ("tsch", "𐍄𐍃"), ("ch", "𐍄𐍃"), ("sh", "𐍃𐌾"), ("th", "𐌸"),
    ("ph", "𐍆"), ("ng", "𐌲𐌲"), ("qu", "𐌵"), ("ck", "𐌺"),
    ("ee", "𐌴𐌹"), ("ie", "𐌴𐌹"), ("ei", "𐌰𐌹"), ("ai", "𐌰𐌹"), ("ay", "𐌰𐌹"),
    ("ae", "𐌰𐌹"), ("au", "𐌰𐌿"), ("ou", "𐌿"), ("oo", "𐍉"), ("eu", "𐌹𐌿"),
    ("a", "𐌰"), ("b", "𐌱"), ("d", "𐌳"), ("f", "𐍆"), ("g", "𐌲"), ("h", "𐌷"),
    ("i", "𐌹"), ("j", "𐌾"), ("k", "𐌺"), ("l", "𐌻"), ("m", "𐌼"), ("n", "𐌽"),
    ("p", "𐍀"), ("q", "𐌵"), ("r", "𐍂"), ("s", "𐍃"), ("t", "𐍄"), ("u", "𐌿"),
    ("v", "𐌱"), ("w", "𐍅"), ("x", "𐌺𐍃"), ("z", "𐌶"),
]
LETTER_VOWELS = set("aeiouy")


@lru_cache(maxsize=1)
def _cmu():
    try:
        import cmudict
        return cmudict.dict()
    except Exception:  # cmudict not installed: spelling rules only
        return {}


def strip_diacritics(s):
    s = s.replace("ß", "ss").replace("ø", "o").replace("æ", "ae").replace("œ", "oe")
    s = s.replace("đ", "d").replace("ł", "l").replace("ı", "i")
    return "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))


# Unstressed reduced vowels are written from the spelling, as Gothic Wikipedia
# does (Manson -> 𐌼𐌰𐌹𐌽𐍃𐌰𐌿𐌽, not 𐌼𐌰𐌽𐍃𐌰𐌽).
REDUCED = {"AH0", "IH0", "ER0"}
GROUP_VOWEL = {"a": "𐌰", "e": "𐌰𐌹", "i": "𐌹", "y": "𐌹", "o": "𐌰𐌿", "u": "𐌿"}


def _vowel_groups(spelling):
    s = spelling
    if len(s) > 2 and s.endswith("e") and s[-2] not in LETTER_VOWELS:
        s = s[:-1]  # silent final e
    s = re.sub(r"^y(?=[aeiou])", "j", s)
    return [m.group(0) for m in re.finditer(r"[aeiouy]+", s)]


def _from_phonemes(phones, spelling):
    out = []
    groups = _vowel_groups(spelling)
    vowel_idx = [i for i, p in enumerate(phones) if p[-1].isdigit()]
    aligned = dict(zip(vowel_idx, groups)) if len(groups) == len(vowel_idx) else {}
    for i, p in enumerate(phones):
        base = re.sub(r"\d", "", p)
        if p in REDUCED and i in aligned and len(aligned[i]) == 1:
            out.append(GROUP_VOWEL[aligned[i]] + ("𐍂" if base == "ER" else ""))
        elif base == "Z" and "z" not in spelling:
            out.append("𐍃")
        elif base == "AH":
            out.append("𐌰" if p.endswith("0") else "𐌿")
        elif base == "AA" and i + 1 < len(phones) and phones[i + 1] == "R":
            out.append("𐌰")
        elif base in VOWELS:
            out.append(VOWELS[base])
        else:
            out.append(CONS[base])
    # Keep doubled consonant letters double (Harry -> 𐌷𐌰𐍂𐍂𐌴𐌹).
    pos = 0
    for m in re.finditer(r"([bdfgklmnprstz])\1", spelling):
        target = DOUBLE_OF[m.group(1)]
        for j in range(pos, len(phones)):
            if phones[j] == target:
                out[j] = out[j] * 2
                pos = j + 1
                break
    return "".join(out)


def _from_spelling(w):
    w = w.lower()
    out, i = [], 0
    while i < len(w):
        c = w[i]
        if c == "c":
            out.append("𐍃" if i + 1 < len(w) and w[i + 1] in "eiy" else "𐌺")
            i += 1
            continue
        if c == "y":
            out.append("𐌴𐌹" if i == len(w) - 1 else ("𐌾" if i + 1 < len(w) and w[i + 1] in LETTER_VOWELS else "𐌹"))
            i += 1
            continue
        if c in "eo":
            nxt = w[i + 1:i + 3]
            if nxt[:1] and nxt[:1] not in LETTER_VOWELS and (len(nxt) == 1 or nxt[1:2] not in LETTER_VOWELS):
                closed = True
            else:
                closed = False
            if not (w[i:i + 2] in ("ee", "ei", "eu", "oo", "ou")):
                out.append(("𐌰𐌹" if c == "e" else "𐌰𐌿") if closed else ("𐌴" if c == "e" else "𐍉"))
                i += 1
                continue
        for src, dst in SPELL:
            if w.startswith(src, i):
                out.append(dst)
                i += len(src)
                break
        else:
            out.append(c)  # digits, apostrophes etc. pass through
            i += 1
    return "".join(out)


def word_to_gothic(word):
    """One word (letters, possibly with apostrophe/hyphen parts) to Gothic."""
    if "-" in word:
        return "-".join(word_to_gothic(p) for p in word.split("-"))
    plain = strip_diacritics(word)
    key = plain.lower()
    if re.fullmatch(r"[a-z]\.?", key):  # initial: J. -> 𐌾.
        return _from_spelling(key[0]) + ("." if key.endswith(".") else "")
    if not re.search(r"[a-z]", key):
        return word
    pron = _cmu().get(key)
    if pron:
        return _from_phonemes(pron[0], key)
    return _from_spelling(key)


def to_gothic(name):
    """Transliterate a full name. Non-Latin text is returned unchanged."""
    if any(ord(c) > 0x24F and not unicodedata.combining(c) for c in name):
        raise ValueError(f"not a Latin-script name: {name!r}")
    return re.sub(r"[A-Za-zÀ-ɏ'’.\-]+", lambda m: _word_or_punct(m.group(0)), name)


def _word_or_punct(tok):
    # Split off leading/trailing punctuation except an initial's dot.
    m = re.fullmatch(r"([^A-Za-zÀ-ɏ]*)(.*?)([^A-Za-zÀ-ɏ.]*)", tok)
    pre, core, post = m.groups()
    if "'" in core or "’" in core:
        parts = re.split(r"(['’])", core)
        core_g = "".join(p if p in "'’" else word_to_gothic(p) if p else "" for p in parts)
    elif core.endswith(".") and len(core.rstrip(".")) > 1:
        core_g = word_to_gothic(core.rstrip(".")) + "."
    else:
        core_g = word_to_gothic(core) if core else ""
    return pre + core_g + post


if __name__ == "__main__":
    import sys
    sys.stdout.reconfigure(encoding="utf-8")
    for arg in sys.argv[1:]:
        print(arg, "->", to_gothic(arg))
