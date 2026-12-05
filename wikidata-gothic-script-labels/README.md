# wikidata-gothic-script-labels

Tools and findings for Wikidata labels in small-script and constructed
languages, starting with Gothic (`got`), then Toki Pona (`tok`), then scripts
such as Tibetan, Georgian, Armenian and Ethiopic.

## What we found (2026-11-10)

| | Gothic (`got`) | Toki Pona (`tok`) |
|---|---|---|
| Labels | 306,974 | 9,761 |
| Descriptions | 246,821 | 2,382 |
| Aliases | 419,350 | 2,093 |
| Labels identical to English | 63.6% | 14.0% |

Most Gothic labels are not Gothic. About 195k copy the English label verbatim
(Unicode characters, people, family and given names). About 108k are Gothic
Wikipedia taxonomy-template titles where only the namespace word
(𐍆𐌰𐌿𐍂𐌰𐌼𐌴𐌻𐌴𐌹𐌽𐍃, "template") is Gothic. Around 1.4k are real Gothic text,
mostly on lexemes. 246,468 of the Gothic descriptions are the same boilerplate,
"𐍅𐌹𐌺𐌹𐍀𐌰𐌹𐌳𐌾𐌰 𐍆𐌰𐌿𐍂𐌰𐌼𐌴𐌻𐌴𐌹𐌽𐍃".

Toki Pona labels are mostly real translations ("kiwen jan pi ken ale" for the
Statue of Liberty).

### Across other scripts

- Gothic, Old Church Slavonic, Cherokee, Inuktitut, Santali, Brahui, Southern
  Luri, Burmese, Tatar and Cree all received one bulk copy of ~30k people's
  English names. In the non-Latin-script languages that is about 260k
  wrong-script labels (`research/masscopy-damage.md`).
- Nearly every small-script language has ~150k copied labels on
  Unicode-character items. Ancient scripts (Egyptian, Akkadian) are small and
  clean (`research/scripts-survey.md`).

## The plan

Give people, family names and given names real Gothic-script labels,
transliterated by the conventions Gothic Wikipedia uses for names, and make
sure each has a `mul` label carrying the plain Latin-script name. Output is
QuickStatements batches, which the owner submits gradually; nothing is written
to Wikidata from this repository. Toki Pona labels (`jan` + adapted name) are
produced the same way for people without one.

## Layout

- `data_lake/downloads/`: label snapshots fetched from QLever, and Gothic
  Wikipedia's titles for people and names (the transliteration precedent).
- `INTENT.md`: goal, constraints and open decisions.
- `queue.md`, `todo.md`, `devlog.md`: work in progress, long-term goals, done.
- `sessions/`: session transcripts.

## Data access

Bulk reads go through [QLever](https://qlever.dev/wikidata), not the Wikidata
API. Wikidata API calls, when needed, are sequential and stop at the first
HTTP 429.
