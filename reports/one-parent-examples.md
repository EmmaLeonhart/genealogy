# One identified parent: the attempt, and examples to read

Emma, 2026-12-21: *"in my eyes, positionally, you kind of only need 1 parent ... I'd like you to
attempt it with single parents and see what actually goes on with them"*; *"The single parent
attempts should be stored in a different spot, and you should show me them and show me some of
the more difficult cases"*.

| run | proposals | scorable | precision | new identities |
|---|---:|---:|---:|---:|
| two parents identified | 282 | 142 | **98.6%** | 140 |
| **one parent identified** | 207 | 168 | **99.4%** | **39** |

Different people, not a better score on the same ones: this run only looks at children with
**exactly one** identified parent, whom the two-parent run cannot see at all. It took two fixes
to get there, both found by reading its own failures:

1. **A lone candidate must still pass the name test.** The two-parent run can skip it, because a
   couple's own children are a short list. One parent's children by anyone are not. Two of three
   wrong proposals were lone candidates handed over unread: `wd:Q141216398` **Malin Olofsdotter**
   for **Jon Olofsson Bure** (a woman for a man), and **Thrugot Ulfsen Fagerskind** for **Thord
   Ulfsson Bonde**.
2. **A placeholder is not a name.** `974L-PTT` *Unknown of Poland* matched `wd:Q75574614`, whose
   own `mul` label is literally **"unknown daughter"** — the word *unknown* agreeing with the
   word *unknown*. Her rule makes an unnamed person one person with a **named** one, never with
   another unnamed one.

## The 1 it still gets wrong

- `LH3H-LKY` **Magnus Bengtsson** — proposed `wd:Q971142` Magnus Minniskiöld, truth `wd:Q141528104` NN

## ⛔ The ones to read first

Two of the 39 I do not trust and have not counted as settled:

- `KZCR-M22` **Erik Turesson Bielke** → `wd:Q132083397` **Erik Stensson (Bielke)**. The given name
  and the family agree; the **patronymic does not** — Ture against Sten is two different fathers.
  Under her namosphere rule the patronymic is part of the name, so this needs a human eye.
- Any match where our side is a relational or placeholder label: the placeholder fix above cut the
  one I found, but the ledger holds many such labels and the test only compares given names.

## 12 carry a disagreeing byname — sound, but worth seeing

- `9HYC-SJ9` **Donada ingen Maíl Coluim** → `wd:Q75240461` **Donada of Alba**
- `9QC9-D2B` **Sigurd snake in the eye Ragnarsson Of Denmark** → `wd:Q41864` **Sigurd Snake-in-the-Eye**
- `G6JF-SVL` **Charles  , de France** → `wd:Q546611` **Charles the Child**
- `GB83-GJR` **Folke Birgersson** → `wd:Q125483` **Folke jarl**
- `GLQN-JS2` **Vladimir Volodarovich  of Minsk** → `wd:Q2501720` **Vladimir of Polotsk**
- `GPNZ-2Y1` **Inge 'Krokrygg - The Hunchback' Haraldsson** → `wd:Q138684` **Inge I of Norway**
- `GX9T-7XW` **Welf von Bayern VII** → `wd:Q567640` **Welf II, Margrave of Tuscany**
- `K12D-R67` **Domnall Dabaill macÁeda O'Neill, King of Ailech** → `wd:Q3035608` **Domnall mac Áeda**
- `KZCR-M22` **Erik Turesson Bielke** → `wd:Q132083397` **Erik Stensson (Bielke)**
- `L8WY-4FD` **Judith von Schwaben** → `wd:Q91003` **Judith of Hohenstaufen**
- `LHL7-FQX` **Magnus Erlandsson I** → `wd:Q522317` **Magnus Erlendsson, Earl of Orkney**
- `P9H2-V4X` **Gudrød Halfdansson** → `wd:Q16573125` **Gudrød Halvdansson**

Several read oddly only because the item's Latin label is missing and the fallback shows
Arabic, Belarusian or Afrikaans. `wd:Q138684` is **Inge I of Norway** (the GEDCOM's *Inge
Krokrygg*), `wd:Q567640` is **Welf VII**, `wd:Q522317` is **Magnus Erlendsson, Earl of Orkney**,
`wd:Q91003` is **Judith of Swabia**. All four are right.

## A plain sample of the new identities, every 3rd by id

- `27N2-XJR` **Margareta Turesdotter Bielke af Åkerö** → `wd:Q111954878` **Margareta Turesdotter av Kråkerum, Heiress of Broby**
- `9HYC-SJ9` **Donada ingen Maíl Coluim** → `wd:Q75240461` **Donada of Alba**
- `9ZZS-VVC` **Alice de Namur** → `wd:Q279770` **Alice of Namur**
- `G56W-QPM` **Arnfinn Thorfinnsson Earl of Orkney** → `wd:Q2863303` **Arnfinn Thorfinnsson**
- `GB83-GJR` **Folke Birgersson** → `wd:Q125483` **Folke jarl**
- `GHXG-22J` **Werner II. von Habsburg** → `wd:Q316104` **Werner II**
- `GPNZ-2Y1` **Inge 'Krokrygg - The Hunchback' Haraldsson** → `wd:Q138684` **Inge I of Norway**
- `GX7J-CFV` **Manuel I Komnenos** → `wd:Q3286784` **Manuel Komnenos**
- `KLLG-NN4` **Harald Sigurdsson** → `wd:Q75291864` **Harald Sigurdsson**
- `L8WY-4FD` **Judith von Schwaben** → `wd:Q91003` **Judith of Hohenstaufen**
- `LHL7-FQX` **Magnus Erlandsson I** → `wd:Q522317` **Magnus Erlendsson, Earl of Orkney**
- `M9B3-7DY` **Æthelbald of Wessex** → `wd:Q272157` **Æthelbald**
- `PH96-T7D` **Æthelred of Wessex I** → `wd:Q272233` **Æthelred I**

## ⛔ A spouse with no parents cannot be here at all

Her question: *"is a person who is a spouse that doesn't have parents not even able to be there?"*
**Correct, and by construction.** Every proposal starts from an identified parent, so a person
whose only route into the tree is a marriage is never a candidate and never a subject. Reaching
them needs the spouse link she named, which this instrument does not read at all.
