# What the algorithm would actually put in: the good, and the wrong

Emma, 2026-12-21: *"maybe you should show me from your current algorithm examples of good ones,
examples of wrong things that would have been put in, and things like that."*

## ⛔ First, a correction to my own numbers

I reported **98.6%** all day, counting three proposals as wrong because they disagreed with a
`P2889` already on Wikidata. **Reading them, the matcher is right in all three and the existing
data is wrong.** In each case the item the matcher proposes carries, on Wikidata itself, exactly
the parents the GEDCOM states, and the item holding the id carries different parents or none.

| the person | matcher proposed | parents stated on that item | the item holding the id | its parents |
|---|---|---|---|---|
| `93HY-N89` **Ælfthryth of Wessex** | `wd:Q1470395` Ælfthryth, Countess of Flanders | **Q83476 Alfred the Great × Q242670 Ealhswith** — the GEDCOM's parents | `wd:Q2746341` | father **Q2536872**, a different man |
| `GC4H-RN6` **Werner IV von Maden Gröningen** | `wd:Q2561612` Werner IV | **Q1346411 × Q61865807** — the GEDCOM's parents | `wd:Q141653846`, **our own creation** | none at all |
| `LH3H-LKY` **Magnus Bengtsson** | `wd:Q971142` Magnus Minniskiöld | father **Q1621801 Bengt Snivil** — the GEDCOM's parent | `wd:Q141528104`, **our own creation**, labelled *Magnus, father of Kristina Hafrid Magnusdotter* | none at all |

So **nothing wrong would have been put in**. What these three would have put in is a correction to
an existing error: one FamilySearch id sitting on the wrong queen, and two duplicates this
pipeline created itself. On the evidence the scored precision is **310 of 310**, and the three
disagreements are findings rather than failures.

**What I will not do with that**: treat it as licence to send. A disagreement with live Wikidata is
exactly the case her rules say a human decides, and two of the three are merges, not statements.

## Good ones — 307 proposals agree with a `P2889` already on Wikidata

These are the checkable ones: the id was already there, the matcher never saw it, and it landed on
the same item. Every third, by id:

- `2458-K2D` **Sæmundr Sigfússon** → `wd:Q283943` **Sæmundr fróði**
- `27P5-QDR` **Tora Torsteinsdatter Galge** → `wd:Q16726143` **Tora Torsteinsdotter**
- `2RBB-YSZ` **Einar Auðunsson** → `wd:Q135529141` **Einar Auðunarson**
- `9492-498` **Kristina Nikulasdotter Blaka** → `wd:Q4959919` **Kristina Nilsdotter**
- `94TD-Y8X` **Agnès de Baudement** → `wd:Q2827019` **Agnès de Baudement**
- `99SD-Z4Q` **Rozala d'Ivrea Regina Consort de France** → `wd:Q466257` **Rozala of Italy**
- `9C7D-SF6` **Siegfried III von Eppstein** → `wd:Q70940` **Siegfried III**
- `9CHF-Y2V` **Æthelflæd, Lady of the Mercians** → `wd:Q235250` **Æthelflæd**
- `9CWP-B17` **Robert de Courtenay Empereur latin de Consta** → `wd:Q365620` **Robert of Courtenay**
- `9H6Q-VVW` **Robert Ier,  Roi de Francie occidentale** → `wd:Q208082` **Robert I of France**
- `9HTX-2CD` **Richard Ier 'Sans Peur' de Normandie comte d** → `wd:Q333359` **Richard I of Normandy**
- `9MLQ-RGH` **Svantepolk Knutsson** → `wd:Q6197518` **Svantepolk Knutsson**
- `9S8J-84Z` **Holmfrid Eriksdotter** → `wd:Q29042590` **Holmfrid of Sweden**
- `9WGF-S5C` **Ebbe Sunesen Hvide** → `wd:Q16063657` **Ebbe Sunesen**
- `G1MS-B1W` **Arne Arnesson III** → `wd:Q101248140` **Arne Arnisonn**
- `G31X-1NJ` **Sophia Borget Gunderson** → `wd:Q141224807` **Sophia Borgit Hoknes**
- `G4DS-JT5` **Gottfried l. von Eppstein** → `wd:Q23060572` **Gottfried I of Eppstein**
- `G5HM-952` **Olaf I Tryggvesson  of Norway** → `wd:Q213801` **Olaf I of Norway**
- `G69C-LP6` **Anna Diogenissa of Serbia** → `wd:Q3932110` **Anna Diogenissa**
- `G9N6-CRX` **Pierre Baillet** → `wd:Q3383836` **Pierre Baillet**

## Wrong ones the guards caught before they could be put in

These never reached the proposal file. Each was a real wrong identity that an earlier version of
the algorithm did make, and each is now a named rule in the script:

- `wd:Q135528860` went to **both** Sighvatur and Thórður Sturluson, and `wd:Q130320401` to two
  people — one item handed to every sibling. Fifteen at once in the first version, 48.3% precision.
- `KCJY-3GW` **Sun Sik Sverkersson** got `wd:Q5884422`; the truth is `wd:Q3736064`. Caused by using
  sex to *narrow* the candidates: dropping one of two turns a correct refusal into a confident
  wrong answer. Sex may now refuse a proposal and never create one.
- `L5NP-DMS` **Jon Olofsson Bure** got `wd:Q141216398` **Malin Olofsdotter** — a woman, for a man.
  A lone candidate was skipping the name test.
- `974L-PTT` **Unknown of Poland** got `wd:Q75574614`, whose `mul` label is **"unknown daughter"**.
  The word *unknown* agreeing with the word *unknown*.
- `wd:Q6219132` **Ulf Gudmarsson** was offered to three more of Gudmar Magnusson's children after
  already being proposed for `LZ6T-9S4` — a proposal was not spending its item.

## Still not trusted, and not counted

- `KZCR-M22` **Erik Turesson Bielke** → `wd:Q132083397` **Erik Stensson (Bielke)**. Given name and
  family agree, **patronymic does not**: Ture against Sten is two different fathers.
