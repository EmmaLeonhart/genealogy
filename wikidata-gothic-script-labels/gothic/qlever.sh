#!/bin/sh
# Run a SPARQL query (body after the PREFIX block) against QLever Wikidata; prints CSV. Reads only, no Wikimedia load.
# usage: q.sh "<sparql body>"  -> CSV from QLever Wikidata
P='PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#> PREFIX schema: <http://schema.org/> PREFIX skos: <http://www.w3.org/2004/02/skos/core#> PREFIX wdt: <http://www.wikidata.org/prop/direct/> PREFIX wd: <http://www.wikidata.org/entity/> PREFIX wikibase: <http://wikiba.se/ontology#> '
curl -sL -G https://qlever.dev/api/wikidata -H "Accept: text/csv" --data-urlencode "query=$P $1" --max-time 300
