# Gothic labels: how Wulfila wrote foreign names, and what scripts/gothic.py does

Started 2026-12-07 at Emma's word ("you kind of didn't care that much to properly do the research on the Gothic
labeling ... and you kind of just guessed at random stuff"). Her standing choices so far: transliterate, do not
transcribe by English pronunciation; letter by letter "with some variation", in the manner of Greek/Latin/Cyrillic
transliteration; respect a name's Latinness ("if you had a name that was Epsilon Mu Mu Alpha, what would it be
transliterated as?"); her name Leonhart is pronounced close to "Lionheart", and the eo is not silent.

## What is established (sources below)

- Wulfila's script follows Greek letter order and values; names in the Gothic Bible are mostly Hebrew names taken
  through Greek, and about 600 attestations of names and Greek loanwords survive (Leppänen).
- Vowels: single 𐌴 e and 𐍉 o only for the long, high vowels (Greek η, ω); the digraphs 𐌰𐌹 ai and 𐌰𐌿 au for the
  short, lower ones (Greek ε, ο). Greek ο is usually 𐌰𐌿 (Zauraubabelis), once 𐌿 (Paitrus).
- θ is 𐌸 þ: Τιμόθεος = 𐍄𐌴𐌹𐌼𐌰𐌿𐌸𐌰𐌹𐌿𐍃 teimauþaius (ι as 𐌴𐌹 ei, ο as 𐌰𐌿, ε as 𐌰𐌹).
- χ is 𐍇 x, used only in names and loanwords with Greek chi.
- Colloquial forms of names do not always follow the rules (Μακεδονία is not *Makaidaunia).

So by Wulfila's own practice, a Greek-spelled Ἔμμα (epsilon mu mu alpha) would be 𐌰𐌹𐌼𐌼𐌰: the epsilon is short.

## Not yet checked against a source (from memory; to verify in Streitberg or the Wulfila Project)

- Latin v as 𐌱 (Silvanus as Silbanus); Latin names generally (Kaisar, Pauntius Peilatus).
- Greek υ as 𐍅 (synagoga as swnagoge); ου as 𐌿; ει as 𐌴𐌹.
- φ as 𐍆 (Filippus); hw/wh as 𐍈 (Gothic hwas "who" = Old English hwā).

## What scripts/gothic.py does now (2026-12-07)

Letter by letter: e 𐌴, o 𐍉 (vowel length ignored, by Emma's choice of transliteration over transcription); th 𐌸,
ch 𐍇, ph 𐍆, wh and hw 𐍈, ck 𐌺𐌺, w 𐍅, v 𐌱, y 𐌾 before a vowel and 𐌹 otherwise, c 𐌺, x 𐌺𐍃, ae/ä 𐌰𐌹,
oe/ö/ø 𐌴, å 𐍉. Open: vowel y (Wulfila's υ = 𐍅 against the current 𐌹); e/o under the ai/au convention for names
taken as Greek/Latin.

## Sources

- Gothic alphabet, Wikipedia: https://www.wikipedia.org/wiki/%F0%90%8D%80
- Gothic language, Wikipedia: https://wikipedia.com/wiki/ISO_639:got
- Leppänen, Gothic evidence for Greek historical phonology: https://www.degruyterbrill.com/document/doi/10.1515/9783110551754-047/html
- Snædal, on Gothic names (NOWELE): https://www.jbe-platform.com/content/journals/10.1075/nowele.00012.sna
- Lehmann's Gothic etymological dictionary and Streitberg's edition: not yet consulted.
