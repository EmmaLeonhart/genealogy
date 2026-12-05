"""The stored form of an edit-plan object: every stored Q carries its namespace (Emma, 2026-11-29).

`stored(edits)` puts `wd:` on every string that is exactly a Wikidata item id (`Q5` -> `wd:Q5`), as a value or a
key, and leaves label and description text alone, so a label that happens to read `Q12` stays a label. The builders
call it on what they write to `reports/wikidata-*.json`; in memory every id stays bare.

Readers strip with `text.replace('"wd:Q', '"Q')` on the file's text before parsing: in these files an id is always a
whole JSON string, so that replacement is exact.
"""
import re

_Q = re.compile(r"Q\d+")
_TEXT = {"label", "labels", "name", "names", "desc", "description", "descriptions", "aliases", "comment", "text",
         "title", "source", "why", "note"}


def stored(x, _key=None):
    if isinstance(x, dict):
        return {("wd:" + k if _Q.fullmatch(k) else k): (v if k in _TEXT else stored(v, k)) for k, v in x.items()}
    if isinstance(x, list):
        return [stored(v, _key) for v in x]
    if isinstance(x, str) and _Q.fullmatch(x):
        return "wd:" + x
    return x
