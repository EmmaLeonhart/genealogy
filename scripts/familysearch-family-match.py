"""Family agreement: a FamilySearch id for an item whose spouse and child already carry theirs.

Run from the repo root; reads the rosters, the relationship tables and gedcom/familysearch/. It only proposes:
the verdicts in reports/familysearch-family-match.tsv are a session's own reading, never this script's.
Measured 2026-12-22: 2,739 agree, 37 disagree on items carrying both ids, but only 105 of 170 new proposals
survived the reading, because a child listing two items for one parent looks like a couple."""
import csv,glob,re,collections as C,sys
D=C.defaultdict
def rd(f):
    d=D(set)
    for l in open(f,encoding='utf8'):
        a=l.rstrip('\n').split('\t');d[a[0].removeprefix('wd:')].add(a[1])
    return d
G=rd('out/wikidata/p2600-all.tsv');F=rd('out/wikidata/p2889-all.tsv')
par,sp=D(set),D(set);touched=set()
def edge(q,p,v):
    if p in('P22','P25'):par[q].add(v)
    elif p=='P40':par[v].add(q)
    elif p=='P26':sp[q].add(v);sp[v].add(q)
for l in open('reports/account-edited-links.tsv',encoding='utf8'):
    a=l.rstrip('\n').split('\t')
    if a[0]=='qid':continue
    a=[x.removeprefix('wd:') for x in a];touched.add(a[0]);edge(*a[:3])
touched|={r['qid'].removeprefix('wd:') for r in csv.DictReader(open('reports/garborg-qids.tsv',encoding='utf8'),delimiter='\t')}
for r in csv.DictReader(open('out/wikidata/relations.tsv',encoding='utf8'),delimiter='\t'):
    q=r['qid'].removeprefix('wd:')
    for c,p in(('p22','P22'),('p25','P25'),('p40','P40'),('p26','P26')):
        for v in re.findall(r'Q\d+',r[c] or ''):edge(q,p,v)
kids=D(set)
for c,ps in par.items():
    for p in ps:kids[p].add(c)
fam=set();name={};yr={}
for f in glob.glob('gedcom/familysearch/*.ged'):
    fs={};fams=D(lambda:[set(),set()]);cur=None;ev=None
    for l in open(f,encoding='utf-8-sig',errors='replace'):
        m=re.match(r'(\d+) (@[^@]+@ )?(\S+) ?(.*)',l.rstrip())
        if not m:continue
        n,x,t,v=m.groups()
        if n=='0':cur=(t,(x or '').strip());ev=None
        elif not cur:continue
        elif cur[0]=='INDI':
            if t=='_FSFTID':fs[cur[1]]=v.strip()
            elif n=='1' and t=='NAME':name.setdefault((f,cur[1]),v.replace('/',''))
            elif n=='1':ev=t
            elif t=='DATE' and ev in('BIRT','DEAT'):yr.setdefault((f,cur[1],ev),v)
        elif cur[0]=='FAM' and n=='1':
            if t in('HUSB','WIFE'):fams[cur[1]][0].add(v)
            elif t=='CHIL':fams[cur[1]][1].add(v)
    for k,i in list(fs.items()):
        if(f,k)in name:name[i]=name[f,k]
        for e in('BIRT','DEAT'):
            if(f,k,e)in yr:yr[i,e]=yr[f,k,e]
    for a,b in fams.values():fam.add((frozenset(fs[x] for x in a if x in fs),frozenset(fs[x] for x in b if x in fs)))
other=D(set)
for a,b in fam:
    if len(a)==2:
        x,y=a
        for c in b:other[c,x].add(y);other[c,y].add(x)
def match(q):
    v=C.Counter()
    for c in kids.get(q,()):
        for s in par[c]-{q}:
            for cf in F.get(c,()):
                for sf in F.get(s,()):
                    for o in other.get((cf,sf),()):v[o]+=1
    return v
if __name__=='__main__':
    print('FS families',len(fam),'touched',len(touched))
    ok=bad=amb=0;B=[]
    for q in F:
        if not G.get(q):continue
        v=match(q)
        if not v:continue
        if len(v)>1:amb+=1;continue
        o=next(iter(v))
        if o in F[q]:ok+=1
        else:bad+=1;B.append((q,sorted(F[q]),o,v[o]))
    print('truth (both ids): agree',ok,'disagree',bad,'ambiguous',amb,'precision %.4f'%(ok/max(1,ok+bad)))
    owner={x for s in F.values() for x in s}
    new=[(q,m) for q in sorted(touched) if G.get(q) and not F.get(q) and (m:=match(q))]
    one=[(q,next(iter(m))) for q,m in new if len(m)==1]
    print('Geni-only touched items with a match',len(new),'single',len(one),'whose FS id is already on another item',sum(o in owner for _,o in one))
    for b in B[:60]:print(b[0],'has',b[1],name.get(b[1][0]),yr.get((b[1][0],'BIRT')),yr.get((b[1][0],'DEAT')),'| FS family says',b[2],name.get(b[2]),yr.get((b[2],'BIRT')),yr.get((b[2],'DEAT')),'votes',b[3])
