"""Registry: Wikidata language code -> function(name, person_language) -> label."""
from names.cyrillic import to_cyrillic

WRITERS = {
    "tt": lambda name, lang="en": to_cyrillic(name, lang, "tt"),
    "cu": lambda name, lang="en": to_cyrillic(name, lang, "cu"),
}
