#!/usr/bin/env python3
"""The Adam export's places written in languages other than English, linked to Wikidata.

Emma, 2026-12-19: "there were lots of countries that were written in different languages
... find all of the ones that are like this and from the Adam genealogy and link them."

The same place is entered in Russian, Arabic, Chinese and Hebrew as well as English, so
one place is several strings and nothing joins them. This table is the join. Every QID
was read off Wikidata, never guessed, and carries its English label.

    python scripts/rootsmagic-monitor/place_links.py <GED> > reports/adam-export/place-links.md
"""
from __future__ import annotations
import collections, sys

# raw string -> (English place, wd QID, English label of that item, note)
LINKS = {
 "Египет":("Egypt","wd:Q79","Egypt","Russian. The English 'Egypt' is in the same file"),
 "египет":("Egypt","wd:Q79","Egypt","Russian, lower case"),
 "Палестина":("Palestine","wd:Q23792","Palestine","Russian; the region, not the state"),
 "محافظة مكة المكرمة, Makkah, Saudi Arabia":("Mecca Province","wd:Q234167","Mecca Province","Arabic name, English tail"),
 "Mecca, محافظة مكة المكرمة, Makkah, Saudi Arabia":("Mecca","wd:Q5806","Mecca","the city inside the province"),
 "Mecca, محافظة مكة المكرمة, Makkah, Arabia Saudita":("Mecca","wd:Q5806","Mecca","same string with the country in Spanish"),
 "مكة المكرمة (Middle East)":("Mecca","wd:Q5806","Mecca",""),
 "مكَّة المُكرَّمَة (Middle East)":("Mecca","wd:Q5806","Mecca","same name, fully vowelled"),
 "مكة المكرمة شبه الجزيرة العربية (Middle East)":("Mecca","wd:Q5806","Mecca","Mecca, Arabian Peninsula"),
 "مكة، الحجاز (Middle East)":("Mecca","wd:Q5806","Mecca","Mecca, Hejaz (the region is wd:Q169977 Hejaz)"),
 "المدينة المنورة (Middle East)":("Medina","wd:Q35484","Medina",""),
 "الطائف (Middle East)":("Ta'if","wd:Q182640","Ta'if",""),
 "الجزيرة العربية (Middle East)":("Arabian Peninsula","wd:Q31945","Arabian Peninsula",""),
 "البصرة, العراق":("Basra, Iraq","wd:Q48195","Basra",""),
 "سمرقند (Middle East)":("Samarkand","wd:Q5753","Samarkand","in Uzbekistan, filed under Middle East"),
 "قليوب البلد قليوبيه مصر":("Qalyub, Qalyubia, Egypt","wd:Q336724","Qalyub","another Egypt, in Arabic"),
 "المنوفية, مصر":("Monufia, Egypt","wd:Q30786","Monufia Governorate","another Egypt, in Arabic"),
 "مملكة الأنباط":("Nabataean Kingdom","wd:Q11029653","Nabataean kingdom",""),
 "大衛城":("City of David","wd:Q1177750","City of David","the archaeological site; the bare title is a disambiguation page"),
 "耶路撒冷大衛城":("Jerusalem, City of David","wd:Q1177750","City of David",""),
 "耶路撒冷":("Jerusalem","wd:Q1218","Jerusalem",""),
 "Jerusalem , רוּשָׁלַיִם\u200e":("Jerusalem","wd:Q1218","Jerusalem","Hebrew, missing its first letter (ye-)"),
 "迦南地":("Canaan","wd:Q163329","Canaan","the land of Canaan"),
 "米吉多":("Megiddo","wd:Q208379","Tel Megiddo","the site; the bare title is a disambiguation page"),
 "別是巴":("Beersheba","wd:Q41843","Beersheba",""),
 "伊甸園之外BeyoungTheGardenOfEden":("outside the Garden of Eden","wd:Q19014","Garden of Eden","a Chinese phrase with a misspelt English gloss stuck to it"),
 "Babylonia , בבל .":("Babylonia","wd:Q47690","Babylonia",""),
 "Babylonia , בָּבֶל .":("Babylonia","wd:Q47690","Babylonia","same, fully vowelled"),
 "Babylonia , בבל":("Babylonia","wd:Q47690","Babylonia",""),
 "Babylon , בבל.":("Babylon","wd:Q5684","Babylon","Hebrew בבל is both the city and the country; the English half says which"),
 "Babylon , בבל .":("Babylon","wd:Q5684","Babylon",""),
 "Babylon , בייבילון .":("Babylon","wd:Q5684","Babylon","Hebrew spelt out phonetically from the English"),
}

def main(ged):
    uses=collections.Counter(); people=collections.defaultdict(set); cur=None
    latin=collections.Counter()
    for line in open(ged,encoding='utf-8',errors='replace'):
        if line.startswith('0 @') and ' INDI' in line: cur=line.split('@')[1]
        elif line.startswith('2 PLAC '):
            p=line[7:].strip()
            if p in LINKS:
                uses[p]+=1
                if cur: people[p].add(cur)
            else: latin[p]+=1
    print("# Places in the Adam export written in another language\n")
    print("One place, several strings, nothing joining them. Every QID below was read off")
    print("Wikidata and carries that item's English label; none is guessed.\n")
    byq=collections.defaultdict(list)
    for raw,(eng,q,lab,note) in LINKS.items(): byq[(eng,q,lab)].append(raw)
    rows=sorted(byq.items(),key=lambda kv:-sum(uses[r] for r in kv[1]))
    print(f"**{len(LINKS)} strings, {sum(uses.values())} uses, "
          f"{len({x for p in people.values() for x in p})} people, "
          f"{len(rows)} distinct places.**\n")
    for (eng,q,lab),raws in rows:
        n=sum(uses[r] for r in raws); who=len({x for r in raws for x in people[r]})
        print(f"## {eng} — {q} ({lab})\n")
        print(f"{n} uses, {who} people, {len(raws)} spelling{'s' if len(raws)>1 else ''}.\n")
        for r in sorted(raws,key=lambda r:-uses[r]):
            note=LINKS[r][3]
            print(f"- `{r}` — {uses[r]}" + (f" · {note}" if note else ""))
        samel=[(p,c) for p,c in latin.items() if eng.split(',')[0].lower() in p.lower()]
        if samel:
            tot=sum(c for _,c in samel)
            print(f"- also written in English in the same file: {tot} uses across {len(samel)} strings")
        print()

if __name__=='__main__': main(sys.argv[1])
