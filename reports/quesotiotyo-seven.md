# The seven edits that actually interfered, one at a time

Emma, 2026-12-19: "it's only 7 items, and I think in part you have a tendency to aggressively
go after large numbers when it's like only these 7 actually matter. But I want you to explain
for each one of them what they are, what the state that they were left in was, etc."

Seven edits across six items, out of 137 on our items and 3,000 overall.

Reading them one at a time turned up something larger than what he did: **three of the six
carry katakanized Latin labels in ja, zh and ko, written by us.** That is precisely the failure
the two-worlds rule exists to prevent — "the multi-language label derived from English in Latin
characters was being katakanized or transliterated into Chinese" — and removing his mul exposed
it, because the item now falls back to displaying one of them.

---

## 1. Q141679715 — the wife of Naftali Hersch Treves

Two of the seven edits are on this item: the undo, and a mul removal.

    en   wife of Naftali Hersch Treves
    ja   ヴィフェ          zh  维费          ko  위페
    mul  (removed)
    Geni 6000000188864200876, one spouse, two children

**What he did.** Undid our edit with "those are her husband's given names", then removed mul.
He is right: Geni puts the husband in the GIVN field and our pipeline took it as hers.

**The state it is in, and it is worse than he left it.** `ヴィフェ`, `维费` and `위페` are not
names. They are the English word **"wife"** transliterated into katakana, Chinese and hangul.
Our own NN rule forbids exactly this: "Japanese, Chinese and Korean labels of NN people are the
relationship phrase, never a transliteration of NN."

**Fix.** mul becomes NN, since her own name is unknown and the en label is a phrase, not a
name. The three transliterations of "wife" are removed.

---

## 2. Q141679526 — Hodo II of the Niederlausitz, circa 1008-1032

    de   Hodo II. von Niederlausitz
    ja   ホド・イイ・ヴォン・ニエデルラウシトズ
    zh   霍多·伊伊·翁·尼埃德尔拉乌西特兹
    ko   호도 이이 본 니에데라우시츠
    en   (removed)      mul  (removed)
    Geni 6000000002187651725, father and mother

**What he did.** Removed en and mul and kept the German. Emma: "He said it was the German
label. I don't know what to make of that ... I feel like that's a very subjective thing to do."

**The state it is in.** This is the item she noticed "shows up in Japanese now", and the
Japanese is `ホド・イイ・ヴォン・ニエデルラウシトズ` — "Hodo ii von Niederlausitz" spelled out
in katakana, including the Roman numeral II read as the English letters "ii". The Chinese and
Korean are the same thing in their own scripts. An eleventh-century German margrave has no CJK
name, and these three were produced by the transliteration pass that has since been switched
off in favour of composing from name items.

**Fix.** mul takes "Hodo II. von Niederlausitz" from the German. The three transliterations go.

---

## 3. Q141679540 — an unnamed person, born before 1325

    en   NN
    ja   ン        zh  恩        ko  느
    mul  (removed)
    Geni 6000000061899225846, one child

**What he did.** Removed mul, with the LabelLister summary "not an appropriate mul label".

**The state it is in.** `ン` is the Japanese syllable *n*. `恩` and `느` are the same idea in
Chinese and Korean. This is "NN" transliterated character by character, which the NN rule names
as a specific error and gives this exact example for: "never a transliteration of NN (ン・…)".

**Fix.** mul becomes NN. The three transliterations go; by the NN rule a relationship phrase
belongs in those slots, and this person has one child to phrase it from, which is a separate
job for the relational pass rather than something to invent here.

---

## 4. Q141636849 — a daughter of Ichikawa Magozaemon

    ja   ？(市川孫左衛門の娘) 市川
    zh   ？(市川孫左衛門の娘) 市川
    mul  (removed)
    Geni 6000000003005390714, father, spouse, one child

**What he did.** Removed the kanji mul through LabelLister.

**The state it is in.** He was right, and this one is genuinely Japanese, so the kanji ja label
is correct and ours to leave alone. But the item now has no Latin label at all and displays as
`？(市川孫左衛門の娘) 市川` everywhere else. The label itself says "? (daughter of Ichikawa
Magozaemon) Ichikawa" — a relationship phrase standing in for an unknown given name.

**Fix.** Blocked. There is no Latin form anywhere on the item, and romanising it needs the
Wikidata name-item store that only CI builds. Recorded in `cjk-mul-unromanised.md`.

---

## 5. Q141640658 — Ichikawa Magozaemon, her father

    ja   孫左衛門 市川
    zh   孫左衛門 市川
    mul  (removed — it was 孫左衛門 市川)
    Geni 6000000003005408785, one child

**What he did.** `wbsetlabel-remove:1|mul 孫左衛門 市川`, through LabelLister.

**The state it is in.** The same as his daughter above: correct in Japanese, invisible outside
it. 市川 romanises to Ichikawa reliably; 孫左衛門 is a given name whose reading is not
one-to-one, which is the case `build-cjk-romanisation.py` marks rather than guesses.

**Fix.** Blocked, same as 4.

---

## 6. Q724807 — Sune Berg Hansen, Danish chess player

    en   Sune Berg Hansen      de  Sune Berg Hansen      da  Sune Berg Hansen
    mul  (removed)
    Geni 6000000181961176901, no family links on the item

**What he did.** Removed mul.

**The state it is in.** The only living person in the seven, and the least damaged: three
languages agree on the name and only mul is missing.

**Fix.** mul takes "Sune Berg Hansen". Trivial.

---

## What the seven come to

| | |
| --- | --- |
| items where he was right | 6 of 6 |
| items we can fix now | 4 — Q141679715, Q141679526, Q141679540, Q724807 |
| items blocked on the name-item store | 2 — the two Ichikawa |
| **our own defects his edits exposed** | **9 katakanized labels across 3 items** |

The nine are the real finding. His seven edits cost us four small label promotions; what they
uncovered is that three of these six items were carrying "wife", "NN" and a German margrave's
name spelled out in katakana, Chinese characters and hangul.
