# Identifier holders not connected to the World Tree

Built by `scripts/build-identifier-connectivity.py` from `merged.ged`.

## The synoptic tree

- people in the tree: **2,073,996**
- the big connected component (the World Tree): **2,066,683** (99.6%)
- components in all: **2,969**
- people outside the big component: **7,313**

## Geni identifiers (`P2600`)

- holders on the roster: **545,538**
- in the World Tree: **119,256**
- **isolated** - in our tree, outside the big component: **181**
- **absent** - no record in our tree at all: **426,101**

The Geni profile id is the GEDCOM xref here, so this join is exact and never a name match.

## FamilySearch identifiers (`P2889`)

- holders on the roster: **63,627**
- in the World Tree, through a Geni id on the same item: **12,304**
- **isolated** - bridged to our tree but outside the big component: **3**
- **absent** - bridged by a Geni id we hold no record for: **11,250**
- **no-geni-id** - the item carries no Geni id, so it cannot be joined at all: **40,070**

A FamilySearch id cannot be joined to the tree directly: the tree is keyed on the Geni profile id. Those holders are reported as `no-geni-id` rather than as disconnected, because their connectivity is unknown from here, not absent.

Per-person verdicts: `identifier-not-world-tree.tsv`.
