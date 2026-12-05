# Writing people's names in Toki Pona

Evidence: the 1,189 `tok` labels on people, family names and given names on
Wikidata (`data_lake/downloads/tok_people_names_precedent_2026-11-11.csv`,
QLever, 2026-11-11).

## What the precedent does

- **People (Q5): `jan` + the name adapted to Toki Pona sounds.** 800 of 819
  people's labels have this form: jan Sali Teron (Charlize Theron), jan Sasin
  Pipa (Justin Bieber), jan Pite Kaso (Fidel Castro), jan Siwen Apa (Stephen
  Harper). The adaptation follows how the name is said, not spelled.
- **Mononyms are the exception.** Of the 800 `jan` labels, 671 (84%) adapt
  the full name, 67 (8%) are a single name (jan Kansi for Gandhi, jan Tante
  for Dante, jan Misali for Mitch Halley), and 62 keep part of the name or
  describe the person (jan lon lupa, "person in the hole"). Mononyms go to
  very famous people and Toki Pona community figures, some self-chosen, so
  they cannot be generated; everyone else gets the regular full form, which is
  what the converter produces.
- A few people use another head noun the community chose (soweli Maja, mama
  Sonja, wan Tansin). These are personal choices and are not automated.
- **Family-name and given-name items are mostly copies** of the Latin name
  (238 of 244 family names). These are the same kind of copy as the Gothic
  ones; whether to adapt them is NEEDS-DECISION (user). The converter can
  produce the adapted form without `jan`.

## Sound rules (Toki Pona's standard name adaptation)

Toki Pona has p t k s m n l j w and a e i o u. Syllables are (C)V, and n may
close a syllable.

| Source sound | Toki Pona | Example |
|---|---|---|
| b, p | p | Bieber → Pipa |
| d, t, th | t | Theron → Teron |
| g, k, c, q | k | Castro → Kaso |
| f, v | p / w (v → w) | Fidel → Pite, Stephen → Siwen |
| s, z, sh, ch, j (as in James), zh | s | Charlize → Sali, Justin → Sasin |
| y (as in yes) | j | Yegor → Jeko |
| w | w | |
| h | dropped | Harper → Apa |
| r | l between vowels or at a syllable start; dropped after a vowel | Theron → Teron, Harper → Apa |
| ng | n (+ k before a vowel) | |
| vowels | nearest of a e i o u; unstressed schwa and -er → a | Melanie → Melani |

Clusters keep one consonant: an n/m before another consonant becomes the
syllable-closing n; otherwise the first consonant that survives the table
stays and the rest go (Castro → Kaso). A final consonant other than n is
dropped (Fidel → Pite). The forbidden syllables are repaired: ti → si,
ji → i, wo → o, wu → u (Martinez → Masine). n before m or n is dropped. Each
name word is capitalized.

English names use CMUdict pronunciations; other names go through the same
table from their spelling.
