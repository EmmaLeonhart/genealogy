"""Counts for reports/bure-matching.md: how many people in the two Bure exports are matched to Geni, and who is left.

Run from the inochi-no-michikyo root; needs the index files from gedcom-people-index.py in scratch/bure/.
"""
import csv,random,collections,re
rd=lambda f:list(csv.DictReader(open(f,encoding='utf-8'),delimiter='\t'))
ex={n:{l.split('\t')[0]:l.rstrip('\n').split('\t') for l in open(f'scratch/bure/{n}.tsv',encoding='utf-8')} for n in('fartegn','olof')}
F={**ex['olof'],**ex['fartegn']}
gq=collections.defaultdict(set); fq=collections.defaultdict(set)
for f in('p2600-all.tsv','p2889-all.tsv'):
    for l in open('genealogy/out/wikidata/'+f,encoding='utf-8'):
        c=l.rstrip('\n').split('\t'); (gq[c[0]].add(c[1]) if '2600' in f else fq[c[1]].add(c[0]))
M={}
for r in rd('genealogy/reports/familysearch-parent-step-geni.tsv'): M.setdefault(r['fs_id'],('step',r['geni_id']))
D={r['fs_id']:('dates',r['geni_id']) for r in rd('genealogy/reports/familysearch-geni-by-dates.tsv')}
W={x:('Wikidata',sorted(g)[0]) for x in F for q in fq.get(x,()) for g in [gq.get(q,set())] if g}
A={**M,**D,**W}; A={k:v for k,v in A.items() if k in F}
print('matched',len(A),'of',len(F),collections.Counter(v[0] for v in A.values()))
for n,e in ex.items(): print('  ',n,sum(k in A for k in e),'of',len(e))
g=collections.Counter(v[1] for v in A.values()); print('Geni profiles',len(g),'taken by more than one FamilySearch record',sum(n>1 for n in g.values()))
B={r['geni_id'] for r in rd('genealogy/reports/bure-roster.tsv')}; print('Bure roster',len(B&set(g)),'of',len(B))
yr=lambda s:(lambda m:int(m[1]) if m else None)(re.search(r'\b(\d{3,4})\b',s))
K=collections.Counter(); 
for k,p in F.items():
    if k in A: continue
    rel=[x for c in p[6:10] for x in c.split(';') if x]; near=any(x in A for x in rel); y=yr(p[3])
    K[('a relative is matched, this one not found on Geni' if near else 'no relative matched',('no birth year' if y is None else 'born before 1700' if y<1700 else '1700s' if y<1800 else '1800 to 1849' if y<1850 else '1850 or later'))]+=1
for k,v in sorted(K.items()): print('  ',v,*k)
S=[r for r in rd('genealogy/reports/familysearch-parent-step-geni.tsv') if r['fs_id'] in F and r['fs_id'] not in D and r['fs_id'] not in W]
print('step only',len(S)); random.seed(11)
for r in random.sample([r for r in S if r['slot']=='child'],18)+random.sample([r for r in S if r['slot']!='child'],14): print(r['round'],r['slot'],r['fs_name'][:34],'|',r['fs_birth'],'>>',r['geni_name'][:38],'|',r['geni_birth'],r['names'][5:])
new=[k for k,v in A.items() if k not in fq]; qg=collections.defaultdict(set); [qg[x].add(q) for q,s in gq.items() for x in s]; have={q for s in fq.values() for q in s}
print('Wikidata items that would gain a FamilySearch id:',len({q for k in new for q in qg.get(A[k][1],()) if q not in have}))
