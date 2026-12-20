"""Every label defect this pipeline knows how to repair, emitted as QuickStatements, every run.

Emma, 2026-12-19: "I want it to be a thing where the pipeline both produces specific fixes on
these items to fix all their issues, and the pipeline generally fixes these issues as a rule,
and you kind of didn't really do that. You kind of never actually did that because you took my
statement and you didn't go with it far enough."

She is right about what was wrong. The session had been appending correction lines to
reports/wikidata-corrections.txt by hand. That is data, not a rule: it repairs the instances
somebody happened to look at, and the next hundred like them go unnoticed. This script is the
rule. It reads the live item snapshot and emits a repair for every instance of every class
below, so a defect that appears tomorrow is fixed by the next batch without anyone finding it.

Written out of the seven edits Quesotiotyo made that interfered with ours
(reports/quesotiotyo-seven.md), every one of which turned out to be an instance of a class
rather than a one-off.

## The classes

Each is a rule already written in this repo; the script is only the enforcement.

1. **mul empty, a Latin name on the item** -> promote it.
   "The Latin names are always promoted" (Emma, 2026-12-19). Q724807 lost its mul and kept
   "Sune Berg Hansen" in three languages.

2. **mul not in Latin script** -> replace from a Latin label, else clear.
   "Kanji in multi-language labels is strictly wrong, and every multi-language label that
   exists in kanji needs to go into Latin" (Emma, 2026-12-19). mul is categorically Latin
   (2026-09-21) and this is not the Sinosphere protection, which covers ja, zh, ko and the
   internal pan-CJK label only.

3. **mul shouting in capitals** -> title-case it, particles kept lower.
   From Geni source data in capitals. Quesotiotyo fixed the en label of Q142619213 to "James
   Whitehead" and left mul as JAMES WHITEHEAD, because mul was not what he was editing.

4. **mul is a relationship phrase** -> the person's own name, or NN.
   "A NAME FIELD THAT NAMES A RELATIVE IS NOT A NAME." Q141679715 was labelled with her
   husband's given names, which is the edit of ours he undid, correctly.

5. **ja, zh or ko is a transliteration of the Latin name** -> remove it.
   This is the original two-worlds failure, in the direction the rule was actually written
   for: "the multi-language label derived from English in Latin characters was being
   katakanized or transliterated into Chinese ... that was the problem" (Emma, 2026-12-19).
   Q141679526, an eleventh-century German margrave, carried ホド・イイ・ヴォン・ニエデルラウシトズ.
   Transliteration has been phased out in favour of composing from name items (2026-09-27);
   what it already wrote is still live.

6. **ja, zh or ko is a transliteration of NN** -> remove it.
   The NN interview names this exact error and gives this exact example: "Japanese, Chinese
   and Korean labels of NN people are the relationship phrase, never a transliteration of NN
   (ン・…)" (Emma, 2026-10-03). Q141679540 carried ン, 恩 and 느.

## What it will not touch

- **A kanji ja, zh or ko label.** That is the Sinosphere signal and those labels are not ours
  in any language. Only the person's mul is repaired, never their CJK name.
- **A mixed Latin-and-Cyrillic label.** 622 of them, and the rule is that they are not a
  campaign; label agreement resolves them.
- **Anything already live.** compose-published-batch.py runs every line through still_to_do.

## Class 5 is held back, and the reason is its size

Classes 1-4 and 6 are a defect tail: 4,365 lines over 26,688 items. Class 5 is 40,581, which
is not a tail, it is the whole CJK layer of the universe — almost every European in it carries
a kana or hangul spelling of their Latin name, because the transliteration pass ran over all of
them before it was switched off. Emitting that as an ordinary repair would be the pipeline
deciding on its own to strip the CJK labels off the entire tree, and Emma has just said this
session goes after large numbers when a handful is what matters. So it needs her word, and it
is off unless --with-translit is passed. The count is printed either way.

    PYTHONPATH= python scripts/build-label-repairs.py                  # counts only
    PYTHONPATH= python scripts/build-label-repairs.py --write          # classes 1-4 and 6
    PYTHONPATH= python scripts/build-label-repairs.py --write --with-translit
"""
import glob
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "reports" / "wikidata-label-repairs.txt"
SNAP = str(ROOT / "reports" / "garborg-live-items-*.json")

LATIN = r"\x00-\x7F\u00C0-\u024F\u1E00-\u1EFF\u2000-\u206F"
NON = re.compile(f"[^{LATIN}]")
HAN = re.compile(r"[\u3400-\u4DBF\u4E00-\u9FFF\uF900-\uFAFF]")
KANA = re.compile(r"[\u3040-\u30FF]")
HANGUL = re.compile(r"[\uAC00-\uD7AF\u1100-\u11FF]")
CYR = re.compile(r"[\u0400-\u04FF]")
LAT_LETTER = re.compile(r"[A-Za-z]")
REL = re.compile(r"^(wife|husband|daughter|son|mother|father|child|sister|brother|spouse)\b[,: ]"
                 r"|\b(wife|husband|daughter|son|mother|father|child|sister|brother|spouse) of\b", re.I)
LEAD_NAME = re.compile(r"^(?P<name>[^,]+),\s*(wife|husband|daughter|son|mother|father|child"
                       r"|sister|brother|spouse) of\b", re.I)
TITLE_IN = re.compile(r"\b(Lord|Lady|Sir|King|Queen|Earl|Duke|Duchess|Count|Countess|Baron"
                      r"|Markgraf|Prince|Princess|Bishop|Abbot) of\b", re.I)
NN_SHAPED = re.compile(r"^(NN\d*|N\.N\.|NN)(\s+(NN\d*|N\.N\.|NN))*$", re.I)
PARTICLES = {"af", "av", "von", "van", "de", "der", "den", "di", "du", "la", "le", "of", "til", "på"}
PREFER = ("en", "en-us", "nl", "de", "fr", "sv", "es", "da", "no", "fi", "pl", "it", "pt", "la")
CJK_SLOTS = ("ja", "zh", "ko")


def val(labels, lang):
    v = labels.get(lang)
    return v.get("value") if isinstance(v, dict) else v


def latin_name(labels):
    """The best Latin name already on the item: not a phrase, not a title, not a shout."""
    for lg in PREFER:
        v = val(labels, lg)
        if v and not NON.search(v) and not REL.search(v) and not TITLE_IN.search(v):
            return v
    return None


def titlecase(s):
    out = []
    for i, w in enumerate(s.split()):
        lw = w.lower()
        if i and lw in PARTICLES:
            out.append(lw)
        elif re.fullmatch(r"N\.N\.|NN\d*|NN", w, re.I):
            out.append(w.upper())
        elif "-" in w:
            out.append("-".join(p.capitalize() for p in w.split("-")))
        else:
            out.append(w.capitalize())
    return " ".join(out)


def is_shouting(s):
    letters = [c for c in s if c.isalpha()]
    return len(letters) > 3 and all(c.isupper() for c in letters)


def transliterates(cjk, latin):
    """Is this CJK label a transliteration of the Latin name rather than a real CJK name?

    Kana and hangul are phonetic, so a kana or hangul label on a person whose name is Latin is
    a transliteration by construction: a European has no Japanese name. Han characters are not,
    so a Han label is left alone — that is the Sinosphere signal.
    """
    if not cjk or HAN.search(cjk):
        return False
    return bool(KANA.search(cjk) or HANGUL.search(cjk)) and bool(latin and LAT_LETTER.search(latin))


def main():
    counts = {k: 0 for k in ("promote", "replace", "clear", "shout", "relational",
                             "translit", "nn_translit")}
    skipped = {"sinosphere_mul_kept": 0, "mixed_cyrillic": 0, "no_route": 0}
    lines = []
    seen = set()

    def emit(qid, slot, value):
        k = (qid, slot)
        if k in seen:
            return
        seen.add(k)
        lines.append(f'wd:{qid}\t{slot}\t"{value}"')

    for f in sorted(glob.glob(SNAP)):
        try:
            d = json.load(open(f, encoding="utf-8"))
        except Exception:
            continue
        for it in (d.values() if isinstance(d, dict) else d):
            if not isinstance(it, dict):
                continue
            qid = it.get("id") or it.get("qid")
            if not qid:
                continue
            L = it.get("labels", {}) or {}
            mul = val(L, "mul")
            latin = latin_name(L)

            # --- the mul slot -------------------------------------------------
            if not mul:
                if latin:
                    emit(qid, "Lmul", latin)
                    counts["promote"] += 1
                else:
                    skipped["no_route"] += 1
            elif NON.search(mul):
                if CYR.search(mul) and LAT_LETTER.search(mul):
                    skipped["mixed_cyrillic"] += 1
                elif latin:
                    emit(qid, "Lmul", latin)
                    counts["replace"] += 1
                else:
                    emit(qid, "Lmul", "")
                    counts["clear"] += 1
            elif REL.search(mul):
                m = LEAD_NAME.match(mul)
                emit(qid, "Lmul", m.group("name").strip() if m else "NN")
                counts["relational"] += 1
            elif is_shouting(mul) and not NN_SHAPED.match(mul):
                emit(qid, "Lmul", titlecase(mul))
                counts["shout"] += 1

            # --- the CJK slots ------------------------------------------------
            # Only ever a removal, and only of a phonetic spelling of a Latin name. A Han
            # label is the Sinosphere signal and is never touched.
            name_for_translit = latin or (mul if mul and not NON.search(mul) else None)
            for slot in CJK_SLOTS:
                v = val(L, slot)
                if not v:
                    continue
                if HAN.search(v):
                    skipped["sinosphere_mul_kept"] += 1
                    continue
                if NN_SHAPED.match(name_for_translit or "") or (name_for_translit
                                                                and name_for_translit.upper() == "NN"):
                    emit(qid, f"L{slot}", "")
                    counts["nn_translit"] += 1
                elif transliterates(v, name_for_translit):
                    counts["translit"] += 1
                    if "--with-translit" in sys.argv:
                        emit(qid, f"L{slot}", "")

    width = max(len(k) for k in counts)
    print("repairs by class:")
    for k, v in sorted(counts.items(), key=lambda kv: -kv[1]):
        print(f"  {k.ljust(width)}  {v}")
    print("left alone:")
    for k, v in skipped.items():
        print(f"  {k}  {v}")
    if "--with-translit" not in sys.argv:
        print(f"  (class 5, translit, is HELD: {counts['translit']} lines, needs her word)")
    print(f"total lines: {len(lines)}")

    if "--write" in sys.argv:
        OUT.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
        print(f"written to {OUT}")
    else:
        print("(counts only; pass --write to emit the file)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
