# Transliterating modern names into Gothic script

The rules follow how Gothic Wikipedia writes names in its article titles. The
evidence is the 220 Gothic Wikipedia articles about people, family names and
given names, saved in
`data_lake/downloads/gotwiki_people_and_names_titles.csv` (fetched
2026-11-11 via QLever). Where Gothic Wikipedia is inconsistent, the majority
form is used and the split is noted.

## Principle: write the sound, using Wulfila's spelling

Gothic Wikipedia renders names by pronunciation, not letter for letter, and
spells the sounds the way Wulfila spelled Greek and Latin names. For English
names the pronunciation comes from CMUdict; other names fall back to spelling
rules (below).

## Vowels (by sound)

| Sound | Gothic | Precedent |
|---|---|---|
| /ɑ/, /ɒ/, /ɔ/ (Bob, Costner, Borland) | 𐌰𐌿 au | 𐌱𐌰𐌿𐌱 Bob, 𐌺𐌰𐌿𐍃𐍄𐌽𐌰𐌹𐍂 Costner, 𐌲𐍂𐌰𐌿𐌻 Grohl |
| /ɑ/ before r (Mark, Barack) | 𐌰 a | 𐌼𐌰𐍂𐌺 Mark, 𐌱𐌰𐍂𐌰𐌺 Barack |
| /ɛ/ (Fred, Wes, Rebecca) | 𐌰𐌹 ai | 𐍆𐍂𐌰𐌹𐌳 Fred, 𐍅𐌰𐌹𐍃 Wes, 𐍂𐌰𐌹𐌱𐌰𐌹𐌺𐌺𐌰 Rebecca |
| /ɝ/, /ər/ (Bert, -er) | 𐌰𐌹 + 𐍂 | 𐌱𐌰𐌹𐍂𐍄 Bert, 𐌺𐌰𐍂𐍄𐌰𐌹𐍂 Carter, 𐍃𐌴𐌹𐌲𐌰𐌹𐍂 Seeger |
| /i/, final -y (Pete, Lee, Jimmy) | 𐌴𐌹 ei | 𐍀𐌴𐌹𐍄 Pete, 𐌻𐌴𐌹 Lee, 𐌳𐌾𐌹𐌼𐌴𐌹 Jimmy |
| /ɪ/ (Will, Smith) | 𐌹 i | 𐍅𐌹𐌻𐌻 Will, 𐍃𐌼𐌹𐌸 Smith |
| /eɪ/ (Dave, Wales, James) | 𐌴 e | 𐌳𐌴𐌱 Dave, 𐍅𐌴𐌻𐍃 Wales, 𐌳𐌾𐌴𐌼𐍃 James |
| /oʊ/ (Joe, Rowling) | 𐍉 o | 𐌳𐌾𐍉 Joe, 𐍂𐍉𐍅𐌻𐌹𐌲𐌲𐍃 Rowling |
| /æ/ (Hal, Chad) | 𐌰 a | 𐌷𐌰𐌻𐍃 Hal, 𐍄𐍃𐌰𐌳 Chad (split: 𐌺𐌰𐌹𐍃𐌾 Cash) |
| /ʌ/ (Dunn, Russell) | 𐌿 u | 𐌳𐌿𐌽𐌽 Dunn, 𐍂𐌿𐍃𐍃𐌴𐌻 Russell |
| /u/, /ʊ/ (Lewis, Holbrook) | 𐌿 u | 𐌻𐌿𐍅𐌹𐍃 Lewis, -𐌱𐍂𐌿𐌺𐍃 -brook |
| /aɪ/ (Biden, Wright) | 𐌰𐌾 aj | 𐌱𐌰𐌾𐌳𐌰𐌹𐌽 Biden, 𐍅𐍂𐌰𐌾𐍄 Wright (split: 𐌺𐌻𐌰𐌹𐌱 Clive) |
| /aʊ/ (Winehouse) | 𐌰𐍅 aw | -𐌷𐌰𐍅𐍃 -house |
| /ɔɪ/ (Lloyd) | 𐌰𐌿𐌾 auj | 𐌻𐌰𐌿𐌾𐌳 Lloyd |
| unstressed /ə/ | 𐌰 a | 𐍂𐌰𐌹𐌱𐌰𐌹𐌺𐌺𐌰 Rebecca |

## Consonants

Direct: b 𐌱, d 𐌳, f 𐍆, g 𐌲, h 𐌷, k 𐌺, l 𐌻, m 𐌼, n 𐌽, p 𐍀, r 𐍂, s 𐍃,
t 𐍄, w 𐍅, y-sound 𐌾, z 𐌶, th (both sounds) 𐌸.

| Sound | Gothic | Precedent |
|---|---|---|
| /v/ | 𐌱 | 𐌳𐌴𐌱 Dave, 𐌱𐌴𐌱𐌰𐌹𐍂𐍃 Bevers (split: 𐌺𐌰𐌹𐌸𐌹𐌽 Kevin uses 𐌸) |
| /tʃ/ ch | 𐍄𐍃 | 𐍄𐍃𐌰𐍂𐌻𐍃 Charles, 𐍂𐌹𐍄𐍃𐌾𐌰𐍂𐌳 Richard |
| /ʃ/ sh, /ʒ/ | 𐍃𐌾 | 𐌺𐌰𐌹𐍃𐌾 Cash, 𐍃𐌾𐌹𐍆 Schiff |
| /dʒ/ j | 𐌳𐌾 | 𐌳𐌾𐌴𐌼𐍃 James, 𐌳𐌾𐍉 Joe (split: 𐌳𐌶𐌰𐌿𐍂𐌳𐌶 George) |
| /ŋ/ ng | 𐌲𐌲 | 𐌺𐌹𐌲𐌲𐌰 King, 𐍂𐍉𐍅𐌻𐌹𐌲𐌲𐍃 Rowling |
| /ks/ x | 𐌺𐍃 | 𐌳𐌹𐌺𐍃𐌴𐌹 Dixie |
| /hw/ | 𐍈 | (Wulfila) |

Doubled consonant letters in the spelling are kept double: 𐌷𐌰𐍂𐍂𐌴𐌹 Harry,
𐍂𐌿𐍃𐍃𐌴𐌻 Russell, 𐌷𐌰𐌿𐍆𐍆𐌼𐌰𐌽 Hoffman.

## Spelling fallback (names not in CMUdict)

Strip diacritics (á → a, š → s), then: ch → 𐍄𐍃 (𐌺 in German/Dutch names is
not distinguished), sch/sh → 𐍃𐌾, th → 𐌸, ph → 𐍆, ng → 𐌲𐌲, c → 𐍃 before
e/i/y else 𐌺, q(u) → 𐌵, x → 𐌺𐍃, v → 𐌱, w → 𐍅, j → 𐌾, y → 𐌴𐌹 at word end
else 𐌹. Vowels: e and o are 𐌰𐌹 and 𐌰𐌿 in closed syllables (followed by
two consonants or a final consonant), else 𐌴 and 𐍉; ee/ie → 𐌴𐌹; a, i, u
→ 𐌰, 𐌹, 𐌿.

## Grammar

- **Nominative -s: off by default.** Gothic Wikipedia adds it mostly to
  historical and Germanic names (𐌸𐌹𐌿𐌳𐌰𐍂𐌴𐌹𐌺𐍃 Theodoric); of 182 English
  consonant-final name words in its titles, 62 got -s and 120 did not.
  NEEDS-DECISION (user): keep off, or add for given names.
- **Rebuilding names as Gothic forms** (𐍂𐌰𐌲𐌹𐌽𐌰𐍅𐌰𐌻𐌳𐍃 for Ronald) is not
  automated. Known equivalents from Gothic Wikipedia can be used as an
  override list.
- **Initials** keep their dots: 𐌾.𐌺. 𐍂𐍉𐍅𐌻𐌹𐌲𐌲𐍃 J. K. Rowling.

## Known splits in the precedent

j as 𐌳𐌾 or 𐌳𐌶; v as 𐌱 or 𐌸; /æ/ as 𐌰 or 𐌰𐌹; /aɪ/ as 𐌰𐌾 or 𐌰𐌹; -s on
or off. The majority form is the default for each.
