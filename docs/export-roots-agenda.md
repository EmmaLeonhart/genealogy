# The export agenda: which root reaches whom

Written 2026-12-21 at Emma's ask — *"Put it in the claude.md and some kind of agenda thing so we can understand"* —
after she corrected this session twice in one night about what the Adam descendants export is and is not.

The point of the page is that **a root is not a preference, it is a reachability claim**. An export reaches the people
in one cone and nobody else, however long it runs, so the agenda is a list of cones and what each one covers.

## The two rules this rests on

**The source rule** (Emma, 2026-12-21, recorded in `INTENT.md`): Geni has heavily limited traversal but arbitrary
access — any person can be exported without first naming a root they connect to. FamilySearch is unbounded in size
but reaches only the ancestor or descendant cone of a chosen root; outside that cone, nothing. Inside it the content
is not lossy, since spouses and siblings come with every person.

**The worth rule**: Wikidata holds 545,334 `P2600` (Geni) statements against 42,520 `P2889` (FamilySearch), thirteen
to one. Geni is saturated and each new Geni id is marginal. A FamilySearch id resolved is worth far more, which is why
exports that take days are still a good trade: they cost wall-clock time, not attention.

## The cones

| root | direction | reaches | state |
|---|---|---|---|
| **Adam** | descendants | the people FamilySearch has threaded into the Biblical, Egyptian and Near Eastern descent | running since 2026-12-17 23:10; 12,368 people |
| **a modern critical individual** (Queen Elizabeth the named candidate) | ancestors | everyone with living descendants, including the Norse, Welsh and other legendary traditions | queued, not started |
| **Geni** | arbitrary | people who connect to neither cone | the existing corpus |

### What Adam's cone is NOT

⛔ **It is not antiquity in general, and this page exists because that was claimed here twice.** Emma, 2026-12-21
~03:1x: *"Fornjot is not connected to Atom, so it would not likely be something like the entity resolution."*

Fornjot `wd:Q389673` is an entry point, made one on 2026-10-02 with Ægir `wd:Q204927`, Kári `wd:Q688566`, Logi
`wd:Q978617`, Glöð `wd:Q3501613`, Eisa `wd:Q20653293` and Eimyrja `wd:Q20653294`. He is the person on Geni with the
most descendants we found. **None of his line's FamilySearch ids are in the Adam export** — Kári `PX5G-PDV`, Frosti
Kari `PXPY-MM4`, and the two the verdicts settled, `LZVP-MWM` and `P8SF-Q99`, all absent. That is not a frontier yet
to arrive at. The Norse legendary tradition was never attached to Adam, so he is outside the cone permanently.

He is, however, inside the ancestor cone of practically any modern Scandinavian root, which is the export that reaches
him. The cones cover different **genealogical traditions**, not different eras.

### What the Adam export has actually produced

As of 2026-12-21, 12,368 people, and the thing worth watching is not the count:

- **12** have a Wikidata item stating their FamilySearch id; **2** of those items also carry a Geni id. So the
  resolution surface is 12,356 people wide and untouched. `scripts/rootsmagic-monitor/resolution-surface.py` measures
  this and is the instrument for judging any export.
- All 12,368 carry a FamilySearch id. 48% have a recorded spouse, 55% a recorded sibling — the non-lossy half of the
  source rule, confirmed.
- Its people per century shows a medieval near-vacuum: 402 born in the 200s, 188 in the 500s, 40 in the 900s, 17 in
  the 1300s, then 130 in the 1600s and 244 in the 1700s. A few narrow lines thread the gap and widen again where
  parish records begin.
- The deep layer is spent: people born before −1000 fell from 67% of arrivals in the first quarter of the run to 8% in
  the fourth. What still arrives there is Egyptian Old Kingdom — pharaohs and their households.
- **The pharaohs are not an objective being delivered.** Emma, 2026-12-21: *"the pharaohs are also something that's we
  already have. We don't necessarily have all of them on family search."* The people are not new; their FamilySearch
  identifiers are.

## Known data defects in these exports

- **Lost B.C. signs.** `gedcom_diff.year()` reads a sign only from a literal "B.C." or "BC", so a record missing the
  marker reads as A.D. 103 of 2,277 positive-dated people in the Adam export have a parent who is B.C. by more than
  500 years. `scripts/rootsmagic-monitor/sign-check.py` lists them. Emma's proxy for the effect: the median of
  |year| per window has sd 598 against the signed median's 947.
- **Merge crud in the mythical layer.** The same place written three ways on three people ("République Démocratique du
  Congo", "REPUBLIQUE DEMOCRATIQUE DU CONGO", "republique DEmocratique du CONGO"), doubled surnames
  ("Netikereti D'EGYPTE-D'EGYPTE"). Emma's reading: mythical people are created and merged in large numbers, and the
  crud is the residue. Historical people carry cited documents and usually one family.

## What this is for

Emma, 2026-12-21: *"we want the Gaiad to have as much entity resolution as possible between all these different
databases, and family search happens to be in particular a thing that's both underrepresented on Wikidata, but it's
really easy to export out of."* Overlap with what we already hold is the **yield**, never a warning, and a slow export
is not a failing one.
