"""Latin-script names in the Gothic alphabet (Wulfila's script, Unicode U+10330-U+1034F), for the Gothic (`got`)
labels the Cometan batch writes. Ported 2026-12-04 from order.life's wiki-scripts/gothic.py (itself from the
ostrogoth-gf repository), so the labels on Wikidata match gaiad.ged's Gothic names. Letter for letter where Gothic
has the letter, digraphs first; w as 𐍅 (winja); v as 𐌱, as Greek beta and Cyrillic ve carry it; y as 𐌾 (jer) before
a vowel and 𐌹 otherwise; ck as 𐌺𐌺 (Emma, 2026-12-07: "I would make CK turn into KK, and V, W, and Y is probably not
right to go that way ... Gothic has an equivalent of Y, and it has an equivalent of W"); a/ae as ai, o-umlaut and o-slash as e,
a-ring as o; accents dropped; German "von" as fon. Gothic labels are always in the Gothic alphabet: a name that does
not come out wholly Gothic (Roman numerals, another script) gets no label. Stdlib only.
"""
import re
import unicodedata

LETTERS = {
    'a': '𐌰', 'b': '𐌱', 'c': '𐌺', 'd': '𐌳', 'e': '𐌴', 'f': '𐍆', 'g': '𐌲',
    'h': '𐌷', 'i': '𐌹', 'j': '𐌾', 'k': '𐌺', 'l': '𐌻', 'm': '𐌼', 'n': '𐌽',
    'o': '𐍉', 'p': '𐍀', 'q': '𐌵', 'r': '𐍂', 's': '𐍃', 't': '𐍄', 'u': '𐌿',
    'v': '𐌱', 'w': '𐍅', 'x': '𐌺𐍃', 'y': '𐌹', 'z': '𐌶', 'þ': '𐌸',
}
DIGRAPHS = [
    ('sch', '𐍃𐌺'), ('th', '𐌸'), ('ch', '𐍇'), ('ph', '𐍆'), ('qu', '𐌵'),
    ('ck', '𐌺𐌺'), ('ae', '𐌰𐌹'), ('oe', '𐌴'), ('hw', '𐍈'), ('wh', '𐍈'),
]
SPECIAL = {'ä': '𐌰𐌹', 'æ': '𐌰𐌹', 'ö': '𐌴', 'ø': '𐌴', 'œ': '𐌴', 'å': '𐍉', 'ü': '𐍅', 'ł': '𐌻'}
WORD_OVERRIDES = {'theodoric': '𐌸𐌹𐌿𐌳𐌰𐍂𐌴𐌹𐌺𐍃'}   # *Þiudareiks, reconstructed
WHOLE = re.compile(r"^[\U00010330-\U0001034F]+(?:[ '\-][\U00010330-\U0001034F]+)*$")


# The rules before 2026-12-07 (v and y as 𐍅, ck as one 𐌺), kept only to recognise labels this repo wrote with them,
# so they are rewritten (Emma, 2026-12-07: "Yes, you should be correcting the labels").
LEGACY = {'v': '𐍅', 'y': '𐍅'}


def word(w, legacy=False):
    low = w.lower()
    if low in WORD_OVERRIDES:
        return WORD_OVERRIDES[low]
    if low == 'von':
        return '𐍆𐍉𐌽'
    out, i = [], 0
    while i < len(low):
        for dg, g in DIGRAPHS:
            if low.startswith(dg, i):
                out.append({'ck': '𐌺', 'wh': '𐍅𐌷'}.get(dg, g) if legacy else g)   # wh as hwair from 2026-12-07 (Emma)
                i += len(dg)
                break
        else:
            ch = low[i]
            if legacy and ch in LEGACY:
                out.append(LEGACY[ch])
            elif ch == 'y' and i + 1 < len(low) and low[i + 1] in 'aeiouäöüåæø':
                out.append('𐌾')   # consonantal y, as in Yuri or Maya: jer
            elif ch in SPECIAL:
                out.append(SPECIAL[ch])
            else:
                out.append(LETTERS.get(unicodedata.normalize('NFD', ch)[0], ch))
            i += 1
    return ''.join(out)


def gothic(name, legacy=False):
    """The name in the Gothic alphabet, or None if it does not come out wholly Gothic (or has a Roman numeral).
    legacy=True gives the form the pre-2026-12-07 rules wrote, only to recognise those labels."""
    if re.search(r"\b[IVXLCDM]{2,}\b|\bI\b", name):
        return None
    g = re.sub(r"[A-Za-zÀ-ÖØ-öø-ÿĀ-žþÞ]+", lambda m: word(m.group(0), legacy), re.sub(r"\s+", " ", name).strip())
    return g if WHOLE.match(g) else None
