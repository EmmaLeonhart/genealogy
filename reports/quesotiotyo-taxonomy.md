# Quesotiotyo's edits on our items, by type

Emma, 2026-12-19: "what I want is for you to categorize his edits, his recent edits that
touched mine, based off of a taxonomy." Then, of the first attempt: "I feel like you still did
a shit taxonomy on it." It was coarse — it counted edit comments and put every label removal in
one row of six. This version classifies by **the state he left the item in**, which is the
thing that decides whether we have work.

**137 edits, on 110 of our items, 18-20 December.** "Ours" means an item carrying a Geni
(P2600) or FamilySearch (P2889) id: 111 of the 2,235 items he touched, out of 3,000 edits.

## By what the edit did

| n | type |
| --- | --- |
| 87 | bulk edit, property not named in the comment |
| 24 | name parts added, P734 / P735 / P5056 |
| 8 | **a label touched** — broken out below |
| 5 | FamilySearch id added, P2889 |
| 2 | genealogics id added, P1819 |
| 1 | Geni id changed, P2600 |
| 10 | citizenship P27, references on P22 and P21, misc |

118 of the 137 are additions. One is an undo of ours. The eight label edits are the only ones
that left anything needing attention.

## The eight label edits, by the state he left behind

**A. No Latin label left at all, so the item now displays in Japanese (2)**

    Q141636849   shows ？(市川孫左衛門の娘) 市川
    Q141640658   shows 孫左衛門 市川      (he removed mul "孫左衛門 市川")

This is Emma's observation: "it's funny how, to me, it shows up in Japanese now because he
removed it." Both are Ichikawa family and have no Latin form anywhere, so they fall in the 49
recorded in `cjk-mul-unromanised.md`, blocked on the Wikidata name-item store that CI builds.
Removing the kanji mul was right by our own rule; what is left is a person with no readable
name outside CJK.

**B. mul gone, a Latin label survives in another language (4)** — correctable now

    Q141679526   de  Hodo II. von Niederlausitz
    Q141679540   en  NN
    Q141679715   en  wife of Naftali Hersch Treves
    Q724807      de  Sune Berg Hansen

Q141679526 is the one where he removed en and mul and kept German. Emma: "He said it was the
German label. I don't know what to make of that ... I feel like that's a very subjective thing
to do." Subjective or not, the name is sitting there in de and mul is empty, so it is promoted.
Q141679715 is the only one that cannot take its en label: "wife of Naftali Hersch Treves" is a
relationship phrase, not a name, so mul becomes NN.

**C. mul present and Latin (2)** — one of them still wrong, and ours

    Q141672709   mul Johan Abraham Ulfsparre af Broxvik     fine
    Q142619213   mul JAMES WHITEHEAD                        shouting

He fixed the en label of Q142619213 to "James Whitehead" with the summary "proper
capitalization" and left mul shouting, because mul was not what he was editing. That is our
defect, from Geni source data in capitals.

**D. mul present but still non-Latin: 0.**

## The class that edit exposed

Sweeping all 26,688 items for the same defect found **23 all-caps mul labels**. 12 are
NN-shaped (`NN NN`, `NN N.N.`) and stay as they are; 11 are real names being shouted and are
title-cased in `reports/allcaps-mul-fixes.txt`:

    TORMOD TORESEN SOLSHIEM KOLD  ->  Tormod Toresen Solshiem Kold
    GUTTORM GYDASEN JONSDAL-LYSE  ->  Guttorm Gydasen Jonsdal-Lyse

Particles keep their lower case (af, von, de, til), so "Ulfsparre af Broxvik" survives a
title-casing intact.

## What this leaves us

| state | n | what we do |
| --- | --- | --- |
| A, no Latin anywhere | 2 | blocked, in `cjk-mul-unromanised.md` |
| B, mul empty, Latin available | 4 | promoted, 1 of them to NN |
| C, mul shouting | 1 | title-cased, plus 10 more found by the sweep |
| additions and the correct undo | 130 | nothing |

## "Subject named as": checked in the diffs, not the comments

Emma thought he might have corrected a `P1810` "subject named as" value for capitalization,
and said twice that it would be the funniest thing about this. 87 of his 137 edits hide their
content behind a bulk QuickStatements summary, so the edit comments cannot answer it.

**136 actual diffs were fetched and read, covering all 110 of our items. None of them touches
P1810.** He has not corrected a "subject named as" on anything of ours.

The one caveat is hers: "unless he edited Jenny, which you are not allowed to check." That item
was not looked at and is not in any count here.

## How much of his work actually interfered

Emma's own reckoning, and the diffs agree with it: "there's like 7 edits that he did that
actually interfered with me. Which isn't that, which is a tiny amount of his edits."

    1 undo of our edit                           Q141679715
    1 removed en and mul, kept the German        Q141679526
    1 removed mul, left en NN                    Q141679540
    1 removed mul, left en a relationship phrase Q141679715
    2 removed a kanji mul, left nothing Latin    Q141636849, Q141640658
    1 removed mul, left the German               Q724807

Seven, out of 137 edits on our items and 3,000 edits overall. The eighth label edit,
Q142619213, improved the en label rather than interfering, and only left mul untouched.
