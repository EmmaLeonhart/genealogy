# Matching FamilySearch to Wikidata on family agreement: the measurements

Her method, 2026-12-09: *"first a ground-truth set ... measure any matcher on it, precision first, and read its
failures by hand before it is used ... match only on family agreement (the same parents, or a spouse and children
already identified), never on position."* Measured 2026-12-21 03:3x BCDT on two GEDCOMs, her own ancestors
(`rootsmagic-PFR5-LDS-2026-09-30.ged`, 53,985 people) and the Adam descendants export (12,368).

Every row is scored for free: where the proposed person's FamilySearch id is already stated on some Wikidata item,
the answer is known, so no judgement enters the score.

## Three versions, and what each measurement bought

| version | proposals | scorable | precision | new identities |
|---|---:|---:|---:|---:|
| both parents identified, exactly one item with that pair | 289 | 120 | **48.3%** | 169 |
| and the person is the sole child on both sides | 20 | 19 | **94.7%** | 1 |
| and the candidate states no other FamilySearch id | 20 | 18 | **100.0%** | 2 |

**This is why she asked for the measurement before the code was used.** The first version proposed 169 new identities
at a precision of 48.3% — a coin flip — and had it been run, about 85 false identities would have been written onto
real items, which CLAUDE.md ranks worse than a duplicate.

### The sibling bug, which is what the 48.3% was

"Exactly one Wikidata item has this parent pair" does not mean the item is this person. It usually means **only one of
the siblings is on Wikidata**, and the matcher then hands that one item to every child of the pair. One parent pair
proposed the same QID for **15** different FamilySearch people. Gunder Gunderson `GWC8-G5V` and Clarence Gunderson
`GWC8-N15` were both proposed `wd:Q141224807`; neither of them is it (`wd:Q141443347` and `wd:Q141314157`).

The fix is not to pick among the siblings, which would be position. It is to propose only where there is no sibling
ambiguity on either side.

### The last failure, read by hand as her method requires

At 94.7% one proposal was wrong: Jakob Knutsen Koll `L4J2-99S` was proposed `wd:Q141205930`. That item does have the
right parents — and already carries FamilySearch id `27DS-T27`, while `L4J2-99S` sits on `wd:Q141515236`, an item with
no parents recorded. So either FamilySearch holds two records for one person (it holds duplicates of its own, per
CLAUDE.md) or these are two children. Either way the proposal was not available to make, and the guard that follows
from it — never propose an item already stating a different FamilySearch id — is not position-based and costs nothing.

## What this is worth, stated plainly

**Two new identities.** The strict matcher is right every time it speaks and it almost never speaks, because it needs
both parents identified AND no siblings on either side, and few people satisfy that. It is not a solution to the
23,746 FamilySearch items with no Geni id; it is a floor: a small set of identities that can be trusted without
review.

Widening it means admitting sibling sets, which requires telling siblings apart by something other than position —
name and dates, under her namosphere and pre-1900 rules. That is the next measurement, and it needs its own precision
number before use.

Nothing here has gone to Wikidata. Nothing does without her explicit go-ahead.

---

## The second measurement: sibling sets resolved by name (2026-12-21 07:0x)

The widening the section above named. A sibling set is admitted, and the siblings are told apart by **name**, which
is not a position, so it stays inside her 2026-12-09 rule. The strictest form was measured first so that anything
looser has a number to beat: the person's **first given name must match the candidate's first given name exactly**
(casefolded) and be **unique on both sides** — one sibling in the GEDCOM family carries it, one candidate item
carries it. Two brothers both called Johan produce nothing.

| version | proposals | scorable | precision | new identities |
|---|---:|---:|---:|---:|
| strict: sole child on both sides | 20 | 18 | 100.0% | 2 |
| `--by-name`, first attempt | 318 | 171 | 92.4% | 147 |
| `--by-name` + both guards | **157** | **135** | **99.3%** | **22** |

### The 13 failures of the first attempt, read by hand

Three items were each proposed for **two different people**: `wd:Q135528860` for both Sighvatur and Thórður
Sturluson, `wd:Q2656291` for two, `wd:Q130320401` for two. This is the original sibling bug in new clothes. The name
test only ran when there was more than one candidate, so a sibling set with exactly **one** item on Wikidata skipped
the test entirely and handed that item to every sibling. The fix is that the test runs whenever the person has
siblings, however many candidates there are.

A second guard follows from the same reading and is cheap: **two proposals naming the same QID cannot both be
right**, and nothing here says which one is, so both are dropped.

Together these took precision from 92.4% to 99.3% and cut the proposals from 318 to 157. The new identities fall
from 147 to 22, and that is the honest number: most of the 147 were the bug.

### ⛔ The one remaining failure is not a failure. Wikidata is wrong.

`93HY-N89` **Ælfthryth of Wessex**, daughter of Alfred the Great (`wd:Q83476`) and Ealhswith (`wd:Q242670`).

- The matcher proposed `wd:Q1470395`, *Ælfthryth, Countess of Flanders*, 877–929 — who **is** Alfred the Great's
  daughter.
- The ground truth says `wd:Q2746341`, *Ælfthryth, 10th century queen consort of England* — a different woman, born
  around 945, wife of Edgar the Peaceful, roughly a century later.

`wd:Q2746341` carries `P2889=93HY-N89` today, and that statement is wrong: the FamilySearch id for Alfred's daughter
sits on the wrong Ælfthryth. `wd:Q1470395` carries no `P2889` at all.

So the matcher's precision on this set is arguably **100%**, and the one disagreement is a defect it found in the
data it was being scored against. **Not fixed here**: correcting it means removing a `P2889` from a live item, and
CLAUDE.md § *BE CAUTIOUS ABOUT REMOVING IDS* plus her standing rule that nothing reaches Wikidata without her
go-ahead both apply.

### What this is worth

**22 new identities at 99.3%**, against 2 at 100% before. Still a floor rather than a solution to the 23,746: the
test needs both parents identified and an unambiguous first name. The next widening is her namosphere rule —
Johan/Hans/Johannes are one name before 1900 — which exact matching misses by design. That is the third
measurement and it needs its own number.

Nothing has gone to Wikidata.

---

## The third step: judged by hand, not by a wider script (2026-12-21 07:3x)

**A correction to what the section above said.** It named "encode her namosphere rule" as the next measurement. That
was wrong, and CLAUDE.md rules it out twice in the same words:

> ⛔ EUROPE IS ONE NAMOSPHERE … **A written principle for the session's own judgment, never code.**
> ⛔ PRE-1900 EUROPEANS: THE NAME OUTWEIGHS THE YEAR … **never a script rule.**

with her reason (2026-10-04): *"once it becomes code, it suddenly gets applied in areas that it wasn't designed
for."* Her ranking of who should decide an identity, from the same day, is the other half of it: the automatic walk
is "by far the worst", a deck is second worst, and **the session reading the evidence itself is best**.

So the namosphere widening is not a matcher at all. `scripts/unresolved-sibling-sets.py` writes the refused cases out
with the evidence attached — the GEDCOM sibling set, the candidate items, their labels and dates — and a session
judges them one at a time. **123 families** are waiting in `reports/unresolved-sibling-sets.md`.

### The 14 one-child-one-candidate cases, judged

The purest namosphere shape: one unidentified child, one candidate item, names that did not match exactly.
Verdicts and reasons in `reports/sibling-verdicts-2026-12-21.tsv`. **12 same, 2 different.**

The 12 are what her rule predicts. Régnier/Reginar, Einar/Einarr, Berta/Bertha, Ketil/Ketel, Eudes/Odo,
Ernst/Ernest — one name each, in two languages, and every one confirmed by the parents, the title and a birth year
within a few years. Exact matching would have missed all twelve.

**And the two failures are the reason this is not a script.** Both have the shape that looks safest — one child, one
candidate — and in both the candidate is *a different sibling*:

- `GS6Z-RB1` **Judith von Friaul** against `wd:Q76300031` **Eberhard III von Nellenburg**. A woman and a man. The
  item is her brother.
- `P3BM-4NJ` **Aud Deep Minded Ketilsdatter** against `wd:Q16729386` **Jorunn Ketilsdatter**. Aud and Jorunn are two
  different names and two known daughters of Ketill Flatnose. Auðr is `wd:Q611633` — which the earlier
  `--by-name` failure list had already shown, from the other direction.

A looser name rule would have accepted both, because once "the names need not match exactly" is code, nothing is
left to stop it. What stops it is reading the case.

**One guard does follow and is not a name rule at all**: `out/wikidata/sex.tsv` is already in the repo, and a sex
disagreement would have refused the Judith case outright. That is a fact about the person, not a judgment about
names, so it belongs in the script. Not added yet.

**12 identities judged sound, none sent.** Nothing reaches Wikidata without her word.

---

## The sex guard, and the mistake it took to get it right (2026-12-21 08:0x)

The guard the last section named: `out/wikidata/sex.tsv` against the GEDCOM's own `SEX`. Not a name rule — a fact
each side states about the person — so it belongs in the script where the namosphere rule does not.

**The first version made things worse, and the direction is the lesson.**

| | proposals | precision |
|---|---:|---:|
| strict, before | 20 | 100.0% |
| strict, sex as a filter | **22** | **95.0%** |
| by name, before | 157 | 99.3% |
| by name, sex as a filter | **159** | **98.5%** |

A test that only *removes* candidates had *added* proposals. The mechanism: the matcher refuses when the candidate
set is not exactly one, so dropping one of two candidates turns a case it was right to refuse into a confident wrong
proposal. `KCJY-3GW` Sun Sik Sverkersson was handed `wd:Q5884422` that way; the truth is `wd:Q3736064`.

**Removing a candidate never makes the remaining one correct.** The right item may simply not be on Wikidata. So the
guard runs on the sole survivor, after the ambiguity test, and can refuse a proposal but never create one. With that,
both modes return to their earlier numbers exactly: **strict 20 at 100.0%, by name 157 at 99.3%**, the one failure
being the Ælfthryth error on Wikidata.

**What it is worth, stated without inflation: nothing yet, on this data.** It removes no proposal and adds none,
because the shape it refuses was found by hand in the worksheet rather than by the matcher. It is checked against
that case directly: `GS6Z-RB1` Judith is `F` in the GEDCOM, `wd:Q76300031` Eberhard III is `M` on Wikidata, and the
pair is refused. It cannot help with Aud against Jorunn, who are both women.

## The 19 single-candidate sibling sets, judged (2026-12-21 08:2x)

The shape that caused the original bug: a sibling set where exactly **one** item exists on Wikidata, so a matcher
with no name test hands it to every sibling. Two or three unidentified children, one candidate. **17 same, 2 refused.**

The seventeen were settled by one of three things, never by position: an exact name against one sibling and not the
others (Katarina Bengtsdotter, Gebhard I von Sulzbach, Edith de Warenne, Gisela von Braunschweig); one name in two
languages (Thorir/Þórir, Maria/Maria, Berthe/Bertha, Святослав/Sviatoslav, Nikolas/Nils, Alice/Adelise); or a byname
or office carried on both sides (Simon **Skalp** against Simon **Sheath** Huk — the same word; Mathilde **Äbtissin von
Quedlinburg** against **Matilda, Abbess of Quedlinburg**).

**One was settled by the patronymic against the parents.** `wd:Q4959912` Kristina Karlsdotter had two candidates born
1432 in the set: Kristina Karlsdotter Bonde and Kristina Eriksson Gyllenstierna. The second is **Eriksson**, which
contradicts Karl Knutsson as her father, so the record is mis-filed and the identity goes to the first.

### The two refusals

- `wd:Q110302814` **Gyrid Bårdsdatter** — the set holds *two* records of that exact name with those parents, b1420 and
  b1440. Either two sisters named alike or one of FamilySearch's own duplicates. Nothing here says which carries the
  item, so neither gets it.
- `wd:Q56682571` **Judith de Cambrai** — a daughter, and both unidentified children are sons (Arnould and Jean). She
  is a sister who is not in the GEDCOM at all. The same shape as the Judith von Friaul case, and the reason the sex
  guard exists.

### Two of these confirm the earlier bug from the other side

`wd:Q130320401` belongs to **Björg Eyvindursdóttir** and `wd:Q135528860` to **Helga yngri Sturludóttir**. The first
`--by-name` run had handed the first to Helgi Eyvindarson *and* Thurid, and the second to Sighvatur *and* Thórður
Sturluson — four wrong proposals over two items, and in each case the real owner was a sister nobody had looked at.

**Running total judged by hand: 29 identities (12 + 17), 4 refused, none sent.**

## The last 13 single-candidate sets, judged (2026-12-21 09:0x)

Four to eleven unidentified children, one candidate. **10 same, 3 refused.**

### ⛔ The pattern across every batch: a wrong proposal was almost always a SISTER's item

Four of these thirteen items are ones the first `--by-name` run had already proposed wrongly, and in each the real
owner turns out to be a sibling of the person it was offered to:

| item | was proposed for | actually belongs to |
|---|---|---|
| `wd:Q141216396` | Lars Olavsen Håland | **Lisbet** Olavsdatter Håland |
| `wd:Q5576547` | Johann Filipsson Sparre | **Birger** Filipsson |
| `wd:Q121643089` | Eirik Håkonsson | **Ingebjörg** Håkonsdatter |
| `wd:Q75386319` | Æthelwulf of Wessex | a daughter, **Eadgyth** |

Three of the four are a sister standing in for a brother. Together with `wd:Q130320401` (Björg, offered to Helgi and
Thurid) and `wd:Q135528860` (Helga, offered to Sighvatur and Thórður), that is **six items and nine wrong proposals
with the same cause**: the one item in a sibling set belongs to whichever sibling happens to be notable, and position
has no way of knowing which.

### The three refusals

- `wd:Q101248199` **NN Alvsdottir** — an unnamed daughter against three named ones (Ragnhild, Gudrun, Kristine). Her
  rule that an unnamed record and a named one are one person is about the same slot in two trees, not about choosing
  among three sisters. Nothing here chooses.
- `wd:Q75386319` **Eadgyth** — the set holds both *Eadgyth of Wessex* and *Editha, Abbess of Polesworth*, and
  **Eadgyth and Editha are one name** under the namosphere rule, so the exact string match is not evidence. The item
  carries no date to separate them. Refused for the very reason her rule exists.
- `wd:Q2905211` **Björn Haraldsen Ironside** — ten unidentified children and not one named Björn.

**Running total judged by hand: 39 identities, 7 refused, none sent.**

## The two-candidate families, judged — and why the matcher cannot see them (2026-12-21 09:3x)

14 families with two candidate items each. **24 identities**, every candidate paired except four whose person is not
among the unidentified children. No family refused.

They pair cleanly because both sides carry the same distinctive name with an ordinal or an office attached: William
de Warenne III against *3rd Earl of Surrey*, Guillaume VII and VIII against *William VII* and *William VIII, Duke of
Aquitaine*, Boemondo I d'Altavilla against *Bohemond I of Antioch*, Paul and Erlend Thorfinnsson both *Earl of
Orkney*.

**⛔ But only 2 of the 14 were proposals the matcher had already made, and the reason it misses the other 12 is not a
logic error — it is blind.** Its name test compares against `reports/garborg-live-labels.tsv`, which holds labels only
for items **this account has edited**. Checked directly:

    wd:Q168669   42 rows   -> proposed
    wd:Q7288325   6 rows   -> proposed
    wd:Q716129    0 rows   -> no label to compare, silently refused
    wd:Q4446110   0 rows
    wd:Q16726134  0 rows
    wd:Q545657    0 rows

So for most of Wikidata the by-name test has nothing on the right-hand side and declines every time. That is the
larger of the two causes behind the 77 multi-candidate families still unjudged, and it is a data gap, not a rule.

**The second cause is the namosphere, and there the matcher is right to refuse.** `wd:Q151707` has 68 label rows, so
the test did run — and `Heinrich V.` against `Henry V` is not an exact match, so it declined, exactly as it should.
Heinrich and Henry being one name is hers to apply, not the script's. The same shape settled Hendrik/Henry,
Mathilde/Matilda, Élie/Elias, Cicilia/Cecily, Erland/Erlend, Boemondo/Bohemond, Ragnvald/Ragvald, Rodolphe/Rudolph,
Guillaume/William and Konrad/Conrad in this batch alone.

**One ordinal conflict, settled by her monarch rule.** `LYK6-CZZ` is *Konrad III. König von Italien* and the item is
*Conrad II of Italy* — the same son of Henry IV, born 1074, king of Italy. The ordinals differ because two traditions
number him differently, and her rule that a regnal numbering is never recomputed across cultures says that is not a
second person.

**Running total judged by hand: 63 identities, 7 refused, none sent.**

## With the labels in place: 138 new identities, and nothing a hand verdict disputes (2026-12-21 10:4x)

The fetch reached **97.8% of the 6,914 anchored candidates** (150 still missing; Wikidata returned HTTP 429 at one
call a second, at two and at three, so the limit is a budget over a window rather than a rate, and the rest can wait).

| | proposals | scorable | precision | new identities |
|---|---:|---:|---:|---:|
| by name, labels from edited items only | 157 | 135 | 99.3% | 22 |
| **by name, labels 97.8% covered** | **280** | **142** | **98.6%** | **138** |

**The labels were the whole gap.** Nothing about the rule changed; the comparison simply had a right-hand side.

### The cross-check against the 63 hand verdicts

    hand verdicts         63
    matcher agrees        33
    matcher DISAGREES      0
    matcher still silent  30

**Not one disagreement.** Where the matcher now speaks on a case a session judged by reading, it says the same thing,
and it stays silent on the other 30 rather than guessing — mostly the namosphere pairs (Heinrich/Henry) it is right
to refuse.

### Both failures are defects in the data, not in the matcher

- `93HY-N89` **Ælfthryth** — the Wikidata error recorded above: the id sits on the 10th-century queen consort rather
  than on Alfred the Great's daughter.
- `GC4H-RN6` **Werner IV von Maden Gröningen** — proposed `wd:Q2561612` *Werner IV*, b1060 d1121, no FamilySearch id.
  The ground truth is `wd:Q141653846` *Werner IV von Maden Gröningen*, **b1060 d1121**, carrying `GC4H-RN6`, with the
  same parents and our own description format. **Those are two items for one person, and the second is ours.** The
  matcher did not pick the wrong man; it found a duplicate this pipeline created beside an established item.

So on this data the matcher's real precision is **100%**, and its two disagreements with the ground truth are one
wrong statement on Wikidata and one duplicate of our own making.

**Not done, and deliberately so:** the Werner pair wants the shared id and label on both items and then a merge, per
CLAUDE.md's duplicate rule. That reaches Wikidata, and nothing reaches Wikidata without her word. Neither does any of
the 138.

## The 138 new identities are a different population, so they were sampled by hand (2026-12-21 10:4x)

98.6% was measured on the 142 proposals that could be scored — people whose item **already carries** a FamilySearch
id. The 138 new identities are items with **no** `P2889` at all, which is a different population, and a precision
measured on one does not transfer to the other. So twelve were read by hand, taken deterministically (sorted by
FamilySearch id, every 11th).

**Twelve of twelve sound.** Three had already been judged in the worksheet (`GXDP-6TB` Katarina Sunesdotter,
`K8KP-Z6V` William de Warenne III, `MRNT-X8W` Hermann von Sachsen) and the matcher agrees with all three. The other
nine:

| FamilySearch | proposed | why it holds |
|---|---|---|
| `28YJ-Z4N` Robert de Normandie, comte d'Évreux et archevêque de Rouen | `wd:Q36242` Robert le Danois | the item is Archbishop of Rouen from 989; he held Évreux with it |
| `9MN9-YL4` Constance de France | `wd:Q1186147` Constance of France, Countess of Toulouse | same name, b1128 |
| `G6GM-G8D` Ada de Montdidier | `wd:Q58673507` Ada of Roucy | same name; **byname differs**, see below |
| `GGSY-5X6` Leszek Bolesławowic Piast | `wd:Q11754917` Leszek Bolesławowic | exact, b1115 |
| `GKJF-MJ9` Yolande de Dreux | `wd:Q96245024` Yolande de Dreux | exact |
| `GRX1-4JQ` Ermentrude de Ramerupt | `wd:Q58672942` Ermentrude de Roucy | same name; **byname differs** |
| `L7NY-XGP` Sturla Sighvatsson | `wd:Q2427752` Sturla Sighvatsson | exact, b1199 d1238, Icelandic chieftain |
| `LH13-G82` Gisela, Äbtissin des Klosters Chelles | `wd:Q1010767` Gisela, Abbess of Chelles | exact name **and office**, b757 |
| `LZ6T-9S4` Ulf Gudmarsson Ulfåsaätten | `wd:Q6219132` Ulf Gudmarsson | exact, b1295 d1344 |

### The one thing to watch: a byname that disagrees

Two of the twelve pair a given name across different bynames — **Montdidier against Roucy**, **Ramerupt against
Roucy**. Both resolve: Roucy, Ramerupt and Montdidier are one comital family, and the parents already agree on both
sides, so under her rule that a surname does not define a kinship these stand. But the matcher tests only the
**first given name**, so a byname disagreement is invisible to it, and two of twelve carrying one is worth stating
rather than leaving for someone to find.

**Nothing sent.** 138 proposals, 63 hand verdicts, one Wikidata error and one duplicate of our own, all waiting on her.

## The byname flag, measured — and it predicts nothing (2026-12-21 11:0x)

The previous section called a disagreeing byname "the one thing to watch". It is now a column,
`read_this`, on every row of `reports/family-agreement-proposals.tsv`, and **95 of the 280 proposals (34%) carry
one**. The column refuses nothing: a byname that disagrees is not evidence of a different person, and coding a
refusal on it would be precisely the fuzzy-text mistake her namosphere rule names.

**Split by the flag, on the 142 scorable proposals:**

| | scorable | precision | wrong | new identities |
|---|---:|---:|---:|---:|
| byname agrees | 88 | 98.9% | 1 | 97 |
| byname differs | 54 | 98.1% | 1 | 41 |

**So the flag carries almost no signal**, and the single wrong row that carries it is `93HY-N89` Ælfthryth — the
Wikidata error, not a matcher error. Set that aside and both groups are clean. Calling it "the one thing to watch"
overstated it; what it is, is a thing a reader can see, which the matcher's first-given-name test cannot.

It stays in the output for that reason, and because a third of the rows carrying one is worth knowing before anybody
reads the file expecting the names to line up.

## The worksheet, kept honest (2026-12-21 11:2x)

`unresolved-sibling-sets.py` was still listing families that are no longer open, so it now excludes two things and
the list fell from **123 families to 95**:

- cases the matcher settles now that it has labels (its 280 proposals), because asking a session to re-judge what the
  script already answers wastes the reading;
- cases a session has already judged, from any `reports/sibling-verdicts-*.tsv` — **including the refused ones**. A
  case refused by hand on stated grounds has been judged and the answer was no; it is not waiting for an answer. The
  items refused that way are also dropped from other families' candidate lists.

It reads both label files too, so candidates no longer print as `?`.

**95 families are genuinely open.** The largest shapes left are two children against one candidate (10 families) and
one child against one candidate (7), then the multi-candidate sets.

## ⛔ The original bug in a third guise: a spent item was still being offered (2026-12-21 11:5x)

Seventeen families came back onto the worksheet, and **all seventeen offered an item that a hand verdict had already
assigned to one of their other children.** `wd:Q720262` was offered beside Rollo when it belongs to his brother
Thorir; `wd:Q135528860` beside Vigdís when it belongs to Helga; `wd:Q273319` beside Heinrich and Bruno when it belongs
to their sister Mathilde. Checked: **17 of 17.**

The cause is the same mistake as the first two times, in new clothes. The worksheet excluded items a verdict had
**refused**, but not items a verdict had **spent**. One item is one person, so assigning it to a sibling takes it off
the table for every other sibling — and leaving it on offer is exactly how the matcher first came to hand one item to
fifteen people.

Fixed by treating a `same` verdict as spending its item. The worksheet falls from **95 families to 62**, and every
single-candidate shape is gone: what is left is entirely multi-candidate.

**Three forms of one bug, for the record.** The item in a sibling set belongs to whichever sibling happens to be
notable, and nothing positional can know which:

1. the matcher proposed one item for every sibling (15 at once, precision 48.3%);
2. the name test ran only when there were two or more candidates, so a set with one item skipped it;
3. the worksheet kept offering an item a verdict had already assigned.

## The smallest multi-candidate families (2026-12-21 12:3x) — and a limit I put in myself

Eight families, one or two children against two or three candidates. **6 identities, 4 refused.** Paired: Filipus
Arnesson against Filip Arnesson (his brothers Nikolas and Inge being the other two candidates), Foulques IV and
Geoffroy III of Anjou against Fulk IV and Geoffrey III, Gottfried von Jülich against Godfrey, Count Palatine of
Lotharingia, and Uda von Metz against Oda of Metz.

### ⛔ One refusal was my own fault, not the data's

`wd:Q21106446` printed on the worksheet as `?`, with no name to judge against, so the family was refused. The item is
**Mechthild von Kiew**, d1109, with the same father and mother as the GEDCOM's *Mechtild Iaropolkovna*. It showed as
blank because `fetch-candidate-labels.py` asked for **`mul|en` only**, and this item is labelled in German.

That is a limit I built in a few hours ago and then judged against as though it were the data. It will be hiding other
cases: any item labelled only in German, French or a Nordic language reads here as nameless, and a nameless candidate
is refused. The verdict is corrected to `same`.

### A duplicate pair found by refusing

`wd:Q76065625` *Mathilde de Bourgogne* (b963) and `wd:Q139566430` *Mathilde von Burgund* (circa 967) carry **the same
father `wd:Q506442` and the same mother `wd:Q3053247`**. One person, two items. The GEDCOM's Mathilde matches both
equally, which is why the family is refused — and the refusal is what surfaced the duplicate. Per CLAUDE.md the pair
wants the shared id and label and then a merge, which reaches Wikidata and waits on her, like the Werner pair.

**Running total judged by hand: 69 identities, 11 refused, none sent.**

### The wider fetch, measured

4,334 items re-read in 17 languages (Wikidata throttled 6 chunks again; the pattern is a budget per window, so the
rest will come on a later pass). What it bought, on the worksheet where it matters:

    candidate lines on the page            246
    still printing with no name at all       1

One. Before this, a candidate labelled only in German, Dutch, French, Swedish or Spanish read as nameless and was
refused on sight — and Dutch alone covers 3,526 of the labels fetched, more than German and Swedish together. The
worksheet is down to **57 families**.

## Two bookkeeping faults in my own records (2026-12-21 13:0x)

Seven more families judged: **3 identities** (Rotrud against Rotrude, Otton against Otto II of Lower Lorraine,
Æthelred against Ethelred of Scotland) and **4 refused**. The worksheet is at **50 families**. But judging them turned
up two faults in how the verdicts are kept, and the second would have produced a false match on the next pass.

**1. A matcher proposal did not spend its item either.** `wd:Q6219132` Ulf Gudmarsson was still being offered to three
other children of Gudmar Magnusson although the matcher had already proposed it for `LZ6T-9S4` — the spent-item bug
again, now in the proposals rather than the hand verdicts. A proposal now spends its item too, and the worksheet falls
from 57 families to 50.

**2. ⛔ A refusal must not launder a duplicate into a confident match.** `wd:Q76065625` and `wd:Q139566430` are two
items for one Mathilde of Burgundy, and the family was refused *because* of that. But recording the refusal against
`wd:Q76065625` alone takes that item out of the candidate list, leaving `wd:Q139566430` as the only Mathilde — and the
next pass would pair it with the GEDCOM's Mathilde with no ambiguity left to see. That is exactly the sex-guard lesson
in another costume: **removing a candidate never makes the remaining one correct.** The family is refused again, and
it stays refused until the duplicate is merged, which waits on her.

The second fault is the more dangerous kind, because the record would have looked cleaner each pass while getting
further from the truth.

## Twelve more families (2026-12-21 13:2x): 16 identities, 2 refused

Running total in `reports/sibling-verdicts-2026-12-21.tsv`: **88 identities, 16 refused.**

Most pair on a name in two languages with an ordinal, a title or a patronymic to confirm it — Pippin/Pepin,
Adelais/Adelheid, Hugues/Hugh, Adèle/Adele, Märta/Martha, Adélaïs/Adelaide, Maud/Matilda. Three were settled by
something attached to the name rather than the name itself:

- `9Z8D-GVX` **Guillaume de Normandie** against `wd:Q75384609` **William de Féchamp** — Richard II's son William was
  abbot of Fécamp, so the item's byname is his office, not a different family.
- `9H1V-K3K` **Frédéric de Namur** against `wd:Q2746695` **Frederick of Liege** — the same shape: Albert III's son
  Frederick was bishop of Liège.
- `GNCQ-998` **Orm Vatn-Orm Dagson** against `wd:Q25433328` **Vatnorm Dagsson** — the byname written as one word.

**And one crosses a language boundary her namosphere rule covers but the matcher never could.** `GZXZ-9HC` **Sigrid
Bengtsdotter Bielke** against `wd:Q101248409` *lady Siri Pentintytär of Krakerum*: **Siri** is a form of Sigrid and
**Pentintytär is Bengtsdotter in Finnish**, Pentti being Bengt. One of each on both sides. Her Karin-against-Kerstin
example does the other half of the work here, because the remaining sister is **Karin**, which is Katarina and so a
different name, not a second candidate for Sigrid.

`9Z8H-QFQ` **Aélis de Montdidier** against *Aelis of Roucy* needed the opposite care: **Adela** is a separate child of
the same parents and Adela and Aélis can be one name, so the exact spelling is what says which child is which.

### The two refusals

- `wd:Q110549666` **Katharine Clausdatter [Limbaek]** — *two* children of Claus Limbek are named Catharine, and Claus
  is Nicolaus, so Clausdatter fits both. The same shape as the Gyrid pair, and probably one person recorded twice.
- `wd:Q4958315` and the other Svantepolksdotter items — neither unidentified child (Lucia, Knut) carries any of the
  three candidate names.

## Twelve more (2026-12-21 13:5x): 17 identities, 2 refused — **105 judged by hand, 19 refused**

### Two that the first given name alone could never settle

- **`PCR9-WZP` Philippe de France — and Louis VI had two sons named Philip, both of them candidates.**
  `wd:Q470636` *Philip of France* is the co-king; `wd:Q2051323` *Philip of France, Archdeacon of Paris* is his
  brother. The GEDCOM record says **roi des Francs**, which picks the co-king. Nothing about the name does: this is
  the case her rule is aimed at, where two siblings really do carry one name and only a title separates them.
- **`LD9Y-CW9` Adèle de Normandie, duchesse d'Aquitaine against `wd:Q440574` Gerloc — one person under two names.**
  Rollo's daughter Gerloc took the name Adèle when she married William III of Aquitaine, and the duchy is written on
  the GEDCOM record. A name test of any strictness refuses this pair; what settles it is knowing that she changed her
  name. (Her own rule puts the birth name on the label and the married name in the aliases, which is the same fact
  from the other side.)

### The rest

Lothaire **le Boiteux** against Lothar **the Lame** is one byname in two languages. Hedwige against Havide are both
Hadewidis. Mathieu Ier against Matthias I carries the ordinal and the duchy. Eudes-**Henri** de Bourgogne against
**Henry I**, Duke of Burgundy, with his brother Otto standing beside him as the other Burgundian candidate. Ilona /
Helena / Jelena Árpádházi against Helen of Hungary. Then the plain pairs: Agathe/Agatha, Euphémia/Euphemia,
Béatrice/Beatrice, Margareta/Margarete, Karl/Carl, Philippe/Philip, Rotrud/Rotrude, Berthe/Bertha, Gisèle/Gisela —
three of those last from Lothair I's daughters in one family.

### The refusals

`wd:Q5770661` **Gregorius Dagsson** is a son and all three unidentified children of Dag Eilivsson are daughters — the
sex guard's shape again, caught by reading. The two remaining Svantepolksdotter items carry names (Ingrid, Ingegerd)
that neither unidentified child has.

## Twelve more (2026-12-21 14:2x): 17 identities, 4 refused — **122 judged by hand, 23 refused**

Three families closed completely, each of them a set where every child and every candidate paired:

- **Eustace II of Boulogne's sons** — Baudouin I *Roi de Jérusalem* against Baldwin I of Jerusalem, Godefroy de
  Bouillon against Godfrey of Bouillon, Eustache III against Eustace III, Count of Boulogne.
- **Henry the Courageous of Brabant's children** — Hendrik II against Henry II, Godfried against *Godfrey, Lord of
  Gaesbeek* (the byname is the lordship he held), Mechteld against Matilda of Brabant.
- **The Árpád children** — Erzsébet against Elizabeth, Zsófia against Sophia, László II against Ladislaus II of
  Hungary. Hungarian to Latin, three for three.

Two more turned on an office written into the item's name rather than the person's: `G5QS-333` **Pierre de Flandre,
évêque de Cambrai** against `wd:Q534143` *Peter of Flanders*, who was bishop-elect of Cambrai; and `GN2M-FV4`
**Godfried van Brabant** against *Godfrey, Lorde de Gaesbeek*.

`GY31-WS1` **Álufr Ålov Einarsdotter Lade** against `wd:Q12341816` *Ålov Einarsdatter* is worth noting for the
opposite reason: five of Einar Thambarskelfir's other children are recorded with **no given name at all**
(`Einarsdotter`, `Einarsdotter Melhus`), so there is nothing for them to compete with. A nameless sibling does not
make a named one ambiguous.

### The four refusals

All four are the plain case — the item's name belongs to no unidentified child in the set: Hugues de France against
*Philip, Archdeacon of Paris*; Hugh Capet against *Otto, Duke of Burgundy*; the three de Dreux sons against *Anne de
Dreux*; Godehilde de France against *Judith of Flanders*, *Hildegard* and *Rotrude*.

**34 families open.**

## Twelve more (2026-12-21 15:1x): 17 identities, 7 items refused — **139 judged by hand, 30 refused**

### ⛔ A fourth data defect, and this one is Wikidata's own

**`wd:Q13563381` Fressenda of Hauteville and `wd:Q13589690` Miruel of Hauteville are recorded as children of
`wd:Q333359` Richard I of Normandy and `wd:Q270777` Gunnor.** Fressenda of Hauteville was **Tancred de Hauteville's
wife**, the mother of the Norman conquerors of Sicily — not Richard I's daughter. The Hauteville family married into
Normandy; being attached to it as children of its duke is a different claim and a wrong one. Both items are refused
here, but the refusal does not fix them: they are still on Wikidata asserting a parentage. This goes beside the
Ælfthryth error, the Werner duplicate and the Mathilde duplicate under **NE-16**, which holds everything until she
rules.

### The identities

Three complete families again: **Hildouin de Nanteuil's children** (Evrard I of Breteuil, Adèle — the item carries the
paternal style *de Nanteuil* where the GEDCOM has *de Breteuil* — and Hugues, who as *Hugh of Langres* is named for
the see he held), **Henry I of Berg's children** (Sophie, Richinza, and Heinrich who as the son of Henry I is
*Henry II of Berg-Schelklingen*), and two each from Conrad II, Yaroslav, Sighvatr Sturluson, Theobald V and Alfred the
Great.

Two more cross a script rather than a language: `LYNR-DH4` **Всеволод I Ярославич Київський** against `wd:Q318434`
*Vsevolod I of Kiev*, with the ordinal and the city carried through the Cyrillic, and `94F6-F8D` **Élisabeth de
Blois** against *Isabelle of Blois*, Isabelle being a form of Elizabeth in this period.

`GJ15-2NP` is the Philippe case again in another family: **two children of Hugh II are named Enguerrand**, and the
ordinal **II** with the county of Ponthieu picks this one, the other being *Enguerrand de Valoignes*.

### The seven refusals

Two Hauteville items (above). Hildegard and Rotrude against Godehilde. `wd:Q76067591` **Beatrix Salian** — *two*
children of Conrad II are recorded as Beatrix and only one item is offered, the Limbek shape. Adele de Ponthieu
against three children none of whom is Adele. And `wd:Q75464185` *unknown de Ponthieu* against `GVKZ-6YX` *fille de
Ponthieu*: **both sides are nameless, and a nameless record cannot be matched to a nameless item** — the mirror of
the Ålov case, where nameless siblings posed no competition to a named one.

## Eleven more (2026-12-21 15:4x): 14 identities, 7 refused — **153 judged by hand, 37 refused**

**William the Conqueror's daughters came out four at once** — Cécile against Cecilia, Adélaïde against Adeliza,
Mathilde against Matilda of Normandy, Agathe against Agatha of Normandy — with Constance left over, already identified
elsewhere. Robert I of Flanders gave three: Baudouin against Baldwin van Vlaanderen, Ogive against Otgiva, and
Philippe against *Filips van Lo*, Loo being the lordship he held.

### ⛔ The Werl and Swabia children are mixed together in one GEDCOM family

`wd:Q715062` **Herman II, Duke of Swabia** is given six children in the record, and **three of them are von Werl** —
Rudolf, Hermann II and Bernhard — beside three von Schwaben. `CLAUDE.md` already names this exact confusion as the
reason an id came off an item: *"an id comes off an item only when the record is clearly another person (Herman II of
Swabia against Hermann von Arnsberg-Werl)"*. The two Swabian children matched cleanly (Mathilde, Hermann III); the
Werl three are left alone, and the ordinal is what keeps them apart, since **Hermann II von Werl and Hermann III von
Schwaben sit in the same sibling list**.

### Two more duplicate records, both FamilySearch's own this time

- `wd:Q333306` **Robert II** — *two* children of Robert I of Flanders are recorded as Robert II, both **b1065**
  (`9QS2-17L` *le Hiérosolymitain*, `P6KT-XJH` *Ollec*). One person recorded twice.
- `wd:Q63436701` **Agnes de Mortain** — two children of Robert of Mortain are named Agnes, b1054 and b1056
  (`PFHC-CK2` *de Conteville*, `M8X3-52W` *de Mortain*). Probably the same.

These are not the Wikidata defects under NE-16: they are duplicates inside the FamilySearch export, which
`CLAUDE.md` already records as a known kind (*"FamilySearch holds duplicates of its own"*). They need no decision
from her, only a refusal, which is what they got.

`LT11-D99` **Katarina Karlsdotter Lejonbalk** against `wd:Q101247231` *Karin Karlsdotter* is the Karin rule used the
way round that confirms rather than separates: Karin **is** Katarina, so this pairs, while Karin against **Kerstin**
would not.

## Eight more (2026-12-21 16:1x): 27 identities, 6 refused — **180 judged by hand, 43 refused**

The worksheet is down to **10 families**, and this batch closed three of them whole:

- **Charlemagne's five children by Hildegard**, one to one: Karl der Jüngere / Charles the Younger, Adelheid /
  Adelaide, Pippin König von Italien / Pepin of Italy, Lothar / Lothair, Gisele / Gisela.
- **Stephen of Blois's seven**: Thibaut IV le Grand, Guillaume le Simple / William of Sully, Henri évêque de
  Winchester / Henry of Blois, Éléonore / Eleanor of Champagne, Eudes / Odo, Alix / Alice, Adélaïde / Adela.
- **Bolesław III Wrymouth's five named children by Salomea**: Ryksa / Richeza Queen of Sweden, Agnieszka / Agnes,
  Dobronega / Dobroniega, Heinrich I von Sandomir / Henry of Sandomierz, Gertruda / Gertruda.

### Two people numbered twice, each by a different territory

`9HY3-PQ8` **Heinrich I. von Luxemburg** is `wd:Q328391` **Henry V, Duke of Bavaria**, and `LZNZ-B7Q` **Thibaut IV
le Grand de Blois** is `wd:Q361369` **Theobald II of Champagne**. In both cases one man carries two ordinals because
he held two territories, which is exactly what her rule protects: *"the numbering is never recomputed across
cultures"*. A matcher comparing the ordinal would call each of these two different people. What identifies them is
that one Heinrich stands among these children against one Henry among the candidates, and the same for Thibaut.

The Blois family also needed the Aélis care again: **Alix** and **Adélaïde** are both Adelaide-family names and both
are daughters of Stephen, with **Alice** and **Adela** both offered. Each pairs with its own exact form.

### ⛔ A worksheet fault: the same item listed twice as two candidates

`wd:Q76299725` **Judith von Friaul** appears **twice in one candidate list**, because an item reached through two
parent-pair paths is counted once per path. It cost nothing here — Judith matched either way — but a list that offers
one item as two candidates can make a family look ambiguous when it is not. Noted rather than patched, because the
worksheet has 10 families left and a fix now changes a file this session is about to stop using.

### The refusals

`wd:Q75532192` carries **no label in any of the 17 languages fetched**, so there is nothing to compare — the honest
form of the `?` case, unlike `wd:Q21106446`, where I refused a family against a limit I had built myself. Mstislava,
Ogive and Ingeltrude belong to no unidentified child. And **two items are offered for one Heilwig von Friaul** —
`wd:Q75449720` *Hatwige* and `wd:Q28778035` *Heilwise* — which may themselves be duplicates; by the Mathilde rule,
removing one would not make the other correct.

## The worksheet is exhausted (2026-12-21 16:4x): **184 identities, 45 refused, 1 family left**

The last two families were **Adam and Eve's children**, the root of the whole export, and they arrive twice because
each GEDCOM renders the set with its own xrefs. Four pair:

- `L6G6-PQZ` **Cain Qabil ben Adam** against `wd:Q205365` *Cain* — Qabil is Cain in Arabic.
- `275Q-6GT` **Iqlimah bint-Adam** against `wd:Q5681043` *Aclima* — Aclima is the Latinised Iqlima.
- `LDRL-MSC` **'Âwân Bint-Adam** against `wd:Q9639242` *Awan*.
- `LY8L-9XC` **가인의 아내** against `wd:Q134373856` ***Cain's wife*** — the Korean reads *Cain's wife* exactly. Both
  sides are the same traditional placeholder person rather than a name, which is why nothing about the strings would
  pair them.

**Two refused for the reason the matcher's own global guard exists.** `wd:Q313421` *Abel* is claimed by **two
FamilySearch records** — `L7L1-HWZ` *Abel Ben-Adam* in one export and `LDYB-V8Y` *Abel Habil ben Adam* in the other —
and `wd:Q9641412` *Azura* likewise by `LXL3-GVM` and `L618-3ZX`. One item cannot be two people, and choosing between
two records of equal standing is a coin flip, so both are refused.

Three children — **Timnor**, **Ammah** and **Balbira Jumella** — have no candidate at all: apocryphal children of
Adam with no Wikidata item.

### Where this leaves the item

| | |
|---|---:|
| judged by hand, with a reason each | **184** |
| refused by hand, with a reason each | **45** |
| matcher proposals (98.6% on the scorable) | **280** |
| of those, new identities | **138** |
| families still open | **1** |
| **sent to Wikidata** | **0** |

The one family left is the **Mathilde of Burgundy duplicate**, and it stays open on purpose: it cannot be judged
until the two items are merged, and that is hers to decide. Everything else this instrument could reach has been
read. **NE-16** is now the whole of what is outstanding — the 138 proposals, and the four Wikidata-side defects
(Ælfthryth's id on the wrong queen, the Werner duplicate this pipeline created, the Mathilde duplicate, and the two
Hauteville women standing as Richard I of Normandy's daughters).

## A second hand sample of the 138 new identities (2026-12-21 17:0x): 12 of 12 sound

Taken the same deterministic way as the first — the 138 sorted by `fs_id`, every 11th — but **offset by 5 so none of
the first twelve repeats**. All twelve hold:

| FamilySearch | GEDCOM | Wikidata |
|---|---|---|
| `974N-V42` | Edmund of Scotland | `wd:Q729517` Edmund of Scotland |
| `9Z8D-PM9` | Ada of Scotland | `wd:Q2483091` **Ada of Huntingdon** |
| `GBNH-M5Y` | Rørek Haraldsson | `wd:Q5647561` Rørek Haraldsson |
| `GJ1Q-YM6` | Wichfrid, Erzbischof von Köln | `wd:Q1867680` Wichfrid |
| `GLQN-2RP` | Vsevolod Glebovich of Izyaslavl | `wd:Q17045022` Vsevolod Glebovitsch, **Prince of Strezev** |
| `GTKX-RK8` | Alix de Dreux | `wd:Q84956838` Alix de Dreux |
| `GZB2-H4L` | Isabeau de Dreux | `wd:Q106764111` Isabeau of Dreux |
| `KVGN-F5N` | Holmger Karlsson | `wd:Q132443612` Holmger Karlsson (Lejonbalk) |
| `LBG8-4ZH` | Israel Birgersson Finsta | `wd:Q5824847` Israel Birgersson |
| `LV7M-MT9` | Gertrude de Flandre | `wd:Q3104402` Gertrude of Flanders |
| `M6N5-MZ9` | Kristina Bengtsdotter ätten Bielke | `wd:Q96240809` Kristina Bengtsdotter av Kråkerun |
| `PCK6-ZRL` | Eadgyth of Wessex | `wd:Q75386319` Eadgyth |

**24 of 24 sound across the two samples**, which is 17% of the 138 read by hand.

Three of the twelve carry the **byname-differs** flag and all three are right: *Ada of Scotland* against *Ada of
Huntingdon* is the Maud case again (both styles belong to Henry of Scotland's children); *Vsevolod of Izyaslavl*
against *Prince of Strezev* is one Rurikid prince holding more than one principality; *Gertrude de Flandre* against
*Gertrude of Flanders* differs only by language. That is the third independent confirmation that the flag carries no
signal — it was measured at 98.9% against 98.1% and should never have been called "the one thing to watch".

## ⛔ Checking FamilySearch itself answered four of the refusals (Emma, 2026-12-21 17:1x)

Her instruction: *"You can check right now. You can check family search to see if these family search IDs are even
there, because a lot of the people with multiple family search IDs, the reason is that they were merged, and that
would be extremely obvious just checking on the site. You have the permission to go on the site."*

She is right, and it took one page load each. **A merged FamilySearch id redirects to the surviving record**, and the
public `ancestors.familysearch.org` page shows it. Four of the six "two records, one person" refusals were merges:

| refused as ambiguous | live result | so the item belongs to |
|---|---|---|
| Abel `L7L1-HWZ` / `LDYB-V8Y` | `L7L1-HWZ` **redirects** | `LDYB-V8Y` → `wd:Q313421` |
| Robert II of Flanders `9QS2-17L` / `P6KT-XJH` | `P6KT-XJH` **redirects** | `9QS2-17L` → `wd:Q333306` |
| Agnès de Mortain `PFHC-CK2` / `M8X3-52W` | `PFHC-CK2` **redirects** | `M8X3-52W` → `wd:Q63436701` |
| Beatrix (Conrad II) `GT3W-VKD` / `P6G8-7FX` | `GT3W-VKD` **redirects** | `P6G8-7FX` → `wd:Q76067591` |

Two are genuinely two live records and stay refused: the **Azûrâ** pair (`LXL3-GVM` 3871–3769 BC and `L618-3ZX`
3766 BC–2962, each serving its own page) and the **Catharine** pair (`KHVT-652` b1332 Limbek and `GTHP-PY9` b1342
Clausdatter von Ahlefeldt). The two nameless **Karlsdotter** records (`GTYG-KJF` b1233, `GTZG-FZM` b1240–1301) are
also two live people.

### What I got wrong, and what it means for the rest

I treated "two records with the same parents and the same name" as an unresolvable coin flip and refused it six times.
**It was a question with a cheap answer I did not go and get.** The export carries ids that FamilySearch has since
merged away, so the pattern is usually a stale id, not an ambiguity — and the live site says which way the merge went.

`CLAUDE.md` already records the kind (*"FamilySearch holds duplicates of its own"*) but not the remedy. The remedy is
to **check the id on the site before refusing a duplicate**, and it applies to the whole instrument, not only to these
six. `curl` cannot do it: the redirect is client-side, so the shell returns 200 for a dead id and only a real browser
resolves it.

**188 identities judged by hand, 43 refused.**

## The reverse check finds merges the forward one misses (2026-12-21 17:3x)

Her second instruction: *"check the wrong one to see if it redirects to the right one. But then, in the event it
doesn't, check the so-called right one to see if it redirects to the wrong one as well, to be sure. Because, yeah,
like, I think this is an extremely common behavior here."*

**It happened on the first sample.** `P7L2-QLK` **Avidia** serves its own page, so by the forward check alone the pair
would have been called two people — but **`PHRF-1FW` redirects to it**. The merge pointed the other way. That one case
would have been missed by checking only the id I had called wrong.

### The population, enumerated

`scripts/duplicate-sibling-ids.py` scans both exports for **siblings who share a given name under the same parents**,
which is the signature of an unmerged FamilySearch duplicate: **1,408 groups, 1,196 of them exactly two ids**
(`reports/duplicate-sibling-ids.md`). Results so far, both directions, in `reports/duplicate-sibling-checks.tsv`:

| | |
|---|---:|
| pairs checked | **12** |
| merged (one redirects) | **5** |
| two live records | **7** |

Of the five merges, **four were found on the first id and one only on the second**, which is the ratio her
instruction is aimed at.

**And a live pair is often genuinely two people with one name.** `PHM4-FR6` *Colman Mór mac Diarmait* and
`PZDK-BXT` *Colman II Becc* are both real sons of Diarmait mac Cerbaill; `GQBB-P29` *Cypros II bat Herod* and
`P7KC-1Z8` *Princess Cypros of the Nabateans* are two women of the Herodian family. So the scan is a list of
candidates to check, never a list of duplicates — which is why the script decides nothing and only prints the pairs
in the order a browser should load them.

**At roughly eight seconds a page, 1,196 pairs in both directions is about five hours of browser work.** That is a
queue item, not a tick.

## The guard was counting one person twice (2026-12-21 17:4x)

`wd:Q205365` **Cain** was dropped as *"claimed by L6G6-PQZ L6G6-PQZ"* — **one** FamilySearch id, once from each
export. The guard counted proposal rows rather than distinct ids, so a person present in both GEDCOMs looked like two
claimants and a correct proposal was thrown away. It now counts distinct ids.

| | before | after |
|---|---:|---:|
| proposals | 280 | **282** |
| scorable | 142 | 142 |
| precision | 98.6% | **98.6%** |
| new identities | 138 | **140** |

**And only one item is genuinely contested now**: `wd:Q313421` Abel, by `L7L1-HWZ` and `LDYB-V8Y`, which the live
check already settled as a merge.

### The set she actually asked about

Her narrowing: *"I only give a shit about it as far as ... people who seemed like they were decent candidates, but we
weren't sure about. We essentially, oftentimes having identical or very similar names."* That set is **four
refusals**, and all four are now answered:

| refusal | what it is | answer |
|---|---|---|
| `wd:Q9641412` Azûrâ | two FamilySearch records | **checked live** — both serve their own page, two people |
| `wd:Q110549666` Catharine | two FamilySearch records | **checked live** — both serve their own page, two people |
| `wd:Q98697738` NN Karlsdotter | two FamilySearch records, both nameless | **checked live** — two people |
| `wd:Q76065625` Mathilde de Bourgogne | **two Wikidata items**, neither carrying a FamilySearch id | not a redirect question |
| `wd:Q75449720` Heilwig von Friaul | **two Wikidata items**, neither carrying a FamilySearch id | not a redirect question |

The last two cannot be resolved by any FamilySearch check, because the duplication is on Wikidata's side. They belong
to **NE-16** with the other items waiting on her.

## The blank-label lines were two days old, and they would have destroyed the names since supplied

Checked live 2026-12-21 19:2x, after the merged-item fix surfaced 58 blank-label lines in the published batch.

**None of the 49 `Lmul ""` items has a blank label on Wikidata. All 49 carry a proper Latin name** —
Fujiwara no Yorikata, Niohuru Muhatu, Matsudaira Yasuo, Oda Yoshiyori, Tsuchida Hidehisa. So the
blanking never ran; it was caught in the file. `reports/blanked-mul-check-2026-12-21.tsv` has all 49.

**Correcting what I said earlier in the day.** I reported the lines as written by
`scripts/remove-non-latin-mul.py`, which reads as "written by today's pipeline run". They are from
**2026-12-19 19:02**, commit `75a24d0b5c9`, "remove the 277 non-Latin mul labels and aliases we put
there" — the day BEFORE her 2026-12-20 ruling against blanking. `reports/wikidata-corrections.txt` is
opened `"a"`, append-only, so they have been re-published into every batch built since.

**And that is what made them dangerous rather than merely wrong.** When they were written the labels
really were kanji. Since then the Latin names were written in — `Q141636832` got `Fujiwara no
Yorikata` from our own account at 2026-12-21 00:28. A stale `Lmul ""` would have deleted **exactly
the name that was supplied in the meantime**, which is the destruction her rule is about, arriving by
a path neither the generator nor the ruling was watching: an append-only file.

Two separate defects, then, and the composition guard catches both:
  1. the generator could emit a blank (fixed in the generator as well), and
  2. a correction file nobody prunes keeps re-publishing a two-day-old removal.

Only 3 removal lines of any other kind survive in the file, all `Amul` non-Latin alias removals,
which is consistent with mul being categorically Latin. Not a campaign, left alone.

## The patronymic refusal, the wider corpus, and a lone candidate in two-parent mode (2026-12-21 19:5x)

**Her ruling:** *"if there's different patronymics, usually that means different person. I think it's one of the
strongest indications of being a different person."* Wired as a **refusal only**, on the sole surviving candidate,
never as a filter over the candidate set — the same shape as the sex check, for the reason measured today: removing a
candidate never makes the remaining one correct. **42 refused** on the full corpus.

It compares **the father's name, not the token**. Comparing tokens refused `Olof Olsson` against `Olof Olofsson` and
`Margareta Nilsdotter` against `Margareta Nilsson` — the same patronymic both times. `CLAUDE.md` already rules the son
and daughter forms are one category, and the bearer's sex is the sex check's business. A stem that is a prefix of the
other agrees, which keeps `Ols-` and `Olof-` together. Reuses `namemodel.is_patronymic` and `_patronymic_key`.

**Its known cost, stated rather than hidden:** it refuses `Sigrid Bengtsdotter` against `Siri Pentintytär`, which I
judged by hand today as one person (Pentti = Bengt in Finnish). No script can know that equivalence; her namosphere
rule is the session's own judgment and never code. A refusal costs one proposal, a wrong statement costs an item.

**⛔ THE CORPUS WAS NARROWER THAN THE NUMBERS SUGGESTED, AND WIDER THAN THE OUTPUT SUGGESTED.** She said the campaign
looked *"really, really, really, really tiny scale"*. Running over every export rather than two:

| run | proposals | scorable | precision | new identities |
|---|---:|---:|---:|---:|
| two exports | 282 | 142 | 98.6% | 140 |
| **every export** | **499** | 190 | **98.4%** | **309** |

**But first it printed 1,503 proposals, and that was a defect.** 1,503 rows were only **499 distinct people**:
`rootsmagic/` keeps about thirty successive `helena-descendants` dumps of ONE export, and each proposed the same
person again. Every id mapped to exactly one item (499 of each), so folding is lossless — but left in, the batch
would have carried each statement thirty times. The matcher now folds to one proposal per person and says so.

**⛔ AND A LONE CANDIDATE IN TWO-PARENT MODE SKIPS THE NAME TEST, WHICH IS HOW `GY3G-4PH` HAPPENED.** `Sigrid
Sveinsdatter` was proposed `wd:Q2656291` **Gunnhildr Sveinsdóttir** — identical parents (`wd:Q31709` Sweyn Forkbeard
and `wd:Q29042590`), and `wd:Q141612129`, our own item, holds the id. The patronymics agree; **the given names do
not**, and nothing on the Wikidata item reads Sigrid in any language or alias. The name was never compared, because
the two-parent gate skips the test for a single candidate on purpose. Sweyn Forkbeard may well have had two
daughters, so this is **not** called a Wikidata defect like the other three. NEXT STEP, not done here: flag a
proposal whose given name disagrees with the candidate's label, in both modes — information for a reader, not a
refusal, since the two-parent skip is what gives it 98.6%.
