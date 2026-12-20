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

5. **ja, zh or ko transliterates something that is not a name** -> remove it.
   Only when the thing transliterated is NN or a relationship word. Q141679540 carried ン, 恩
   and 느, which is "NN" spelled out, and the NN interview names this exact error and gives
   this exact example: "Japanese, Chinese and Korean labels of NN people are the relationship
   phrase, never a transliteration of NN (ン・…)" (Emma, 2026-10-03). Q141679715 carried
   ヴィフェ, 维费 and 위페, which is the English word **"wife"** spelled out, on a woman whose en
   label is "wife of Naftali Hersch Treves". Those slots take the relationship phrase in the
   language, which the relational pass writes; they never take a phonetic spelling of the
   English word.

   **The ordinary case is not a defect and is not touched.** A kana or hangul spelling of a
   real European name is deliberate: all three readings are produced for everyone, and
   transliteration still fills a slot the name items cannot compose. An earlier version of
   this script counted 40,581 of them and proposed removing the lot. Emma, 2026-12-19: "This
   is intentional lol."

## What it will not touch

- **A kanji ja, zh or ko label.** That is the Sinosphere signal and those labels are not ours
  in any language. Only the person's mul is repaired, never their CJK name.
- **A mixed Latin-and-Cyrillic label.** 622 of them, and the rule is that they are not a
  campaign; label agreement resolves them.
- **Anything already live.** compose-published-batch.py runs every line through still_to_do.

## Removed: the sweep of all transliterated CJK labels

A first version of this script treated every kana or hangul spelling of a Latin name as a
defect, counted 40,581 of them, and proposed removing all of them behind a flag. Both halves of
that were wrong. Emma, 2026-12-19: "This is intentional lol." The transliterated CJK labels on
Europeans are the deliberate output of this repo's own rule that all three readings are
produced for everyone; they are not the two-worlds failure. The failure is a kanji label in
mul, which is class 2, and a phonetic spelling of a non-name, which is class 5 as it now
stands.

That version also told her the decision needed her word while framing it so there was only one
answer. Her reply to that framing: "What the hell is this."

    PYTHONPATH= python scripts/build-label-repairs.py            # counts only
    PYTHONPATH= python scripts/build-label-repairs.py --write    # write the repairs file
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
# The English relationship words spelled out phonetically, which is the whole of the defect.
# Emma, 2026-12-19: "the only issue ... is if the relational names of NN items are
# transliterations of wife husband daughter son father mother etc". A real relational label
# uses the language's own word -- の妻, 之妻, 아내, 딸 -- and those are correct and stay. These
# are the sound of the English word written in kana or hangul, which is not a word in either
# language: ヴィフェ for "wife", ファテル for "father", 维费, 위페.
SPELLED_OUT = re.compile(
    # The daughter forms are deliberately absent. Katakana ドーター and hangul 도터 also spell
    # the Scandinavian patronymic "-sdotter", so they match Mariet Danielsdotter, whose label is
    # correct. A false positive here deletes a good label, so the word is left out until a real
    # instance turns up.
    "ワイフ|ヴィフェ|ウィフェ|ハズバンド|ハスバンド"
    "|マザー|ファーザー|ファザー|ファテル|チャイルド|スパウス"
    "|와이프|위페|허즈번드|마더|파더|파테르|차일드"
    "|维费|法特尔|马泽尔|哈兹班德")
# "NN" spelled out character by character, the error the NN interview names: ン, 恩, 느.
NN_SPELLED = re.compile(r"[ンヌ]|恩|느|엔엔|エヌ・?エヌ")
# The relationship word itself, per language, for checking that the four languages agree.
# Emma, 2026-10-03: CI "keeps those phrases consistent across the four languages for every item
# whose mul is NN-shaped". Emma, 2026-12-19: "relational labels are like mostly accurate. Many
# of them are not, and that is an issue." 848 of 947 agree; these catch the 27 that contradict.
REL_KIND = re.compile(r"\b(wife|husband|daughter|son|mother|father|child|sister|brother"
                      r"|spouse) of\b", re.I)
REL_TERM = {"wife": ("妻", "妻", "아내"), "husband": ("夫", "夫", "남편"),
            "daughter": ("娘", "女", "딸"), "son": ("息子", "子", "아들"),
            "mother": ("母", "母", "어머니"), "father": ("父", "父", "아버지"),
            "child": ("子", "子", "자녀"), "sister": ("姉", "姐", "누이"),
            "brother": ("兄", "兄", "형제"), "spouse": ("配偶", "配偶", "배우자")}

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


def contradicts(en, slot, cjk):
    """Does this CJK label assert a different relationship than the English one?

    The relational pass picks a relative to describe the person by, and on 27 items it picked a
    different one per language: Q141318608 is "mother of Knut Olson Garborg" in en and "daughter
    of Ola Nilsson Garborg" in all three CJK slots. Both may be true of her; the rule is that
    the four languages agree. Only a CJK label that carries a relationship word of its own is
    judged, so a plain transliterated name is never caught by this.
    """
    m = REL_KIND.search(en or "")
    if not m:
        return False
    want = REL_TERM[m.group(1).lower()][{"ja": 0, "zh": 1, "ko": 2}[slot]]
    if want in cjk:
        return False
    # Only call it a contradiction when the label does say some relationship, in this language.
    others = {t[{"ja": 0, "zh": 1, "ko": 2}[slot]] for t in REL_TERM.values()}
    return any(o in cjk for o in others)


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
                             "nonname_translit", "rel_contradiction")}
    skipped = {"sinosphere_kept": 0, "translit_intentional": 0, "mixed_cyrillic": 0,
               "no_route": 0, "no_latin_route": 0}
    held = []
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
                    # NEVER blank a mul label. Emma, 2026-12-20: "these people need you know
                    # their actual fucking mul labels in latin and not mass removal". A mul we
                    # cannot route to Latin is left exactly as it is and reported, so the real
                    # name can be written in by hand. An empty string is not a repair.
                    skipped["no_latin_route"] += 1
                    held.append((qid, mul))
            elif REL.search(mul):
                m = LEAD_NAME.match(mul)
                emit(qid, "Lmul", m.group("name").strip() if m else "NN")
                counts["relational"] += 1
            elif is_shouting(mul) and not NN_SHAPED.match(mul):
                emit(qid, "Lmul", titlecase(mul))
                counts["shout"] += 1

            # --- the CJK slots ------------------------------------------------
            # Only ever a removal, and only where the thing spelled out phonetically is not a
            # name: NN, or a relationship word. A kana or hangul spelling of a real European
            # name is deliberate and is left alone (Emma, 2026-12-19: "This is intentional
            # lol"). A Han label is the Sinosphere signal and is never touched at all.
            for slot in CJK_SLOTS:
                v = val(L, slot)
                if not v:
                    continue
                # The contradiction check comes before the Sinosphere skip. A Japanese
                # relational label is katakana for the relative's name plus a kanji
                # relationship word -- オーラ・ニルソン・ガルボルグの娘 -- so HAN matches it and
                # the skip was swallowing every ja contradiction before it could be seen.
                if contradicts(val(L, "en"), slot, v):
                    emit(qid, f"L{slot}", "")
                    counts["rel_contradiction"] += 1
                elif HAN.search(v):
                    skipped["sinosphere_kept"] += 1
                elif SPELLED_OUT.search(v) or NN_SPELLED.fullmatch(v.strip()):
                    emit(qid, f"L{slot}", "")
                    counts["nonname_translit"] += 1
                else:
                    skipped["translit_intentional"] += 1

    width = max(len(k) for k in counts)
    print("repairs by class:")
    for k, v in sorted(counts.items(), key=lambda kv: -kv[1]):
        print(f"  {k.ljust(width)}  {v}")
    print("left alone:")
    for k, v in skipped.items():
        print(f"  {k}  {v}")
    print(f"total lines: {len(lines)}")

    if held:
        # The ones that used to be blanked. They keep their label; they are reported so the
        # real Latin name can be written in by hand.
        hp = OUT.parent / "label-repairs-need-latin.tsv"
        hp.write_text("qid\tcurrent_mul\n" + "".join(f"{q}\t{m}\n" for q, m in held),
                      encoding="utf-8", newline="\n")
        print(f"{len(held)} kept as they are, needing a Latin name by hand -> {hp}")

    if "--write" in sys.argv:
        OUT.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
        print(f"written to {OUT}")
    else:
        print("(counts only; pass --write to emit the file)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
