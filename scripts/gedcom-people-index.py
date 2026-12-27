# compact table of a GEDCOM: id, name, sex, birth, death, father, mother, spouses, children (ids are Geni ids or FamilySearch ids)
import sys,collections
src,out,kind=sys.argv[1:4]; P={}; F={}; cur=None; tag=''; alias={}
for l in open(src,encoding='utf-8-sig',errors='replace'):
    if l[0]=='0':
        p=l.split(); cur=None; tag=''
        if len(p)>2 and p[2]=='INDI': cur=P[p[1]]={'n':'','s':'','b':'','d':'','bp':'','c':[],'f':[]}; k='I'
        elif len(p)>2 and p[2]=='FAM': cur=F[p[1]]={'H':[],'W':[],'C':[]}; k='F'
        continue
    if cur is None: continue
    if k=='F':
        t=l[2:6]
        if t=='HUSB': cur['H'].append(l.split()[2])
        elif t=='WIFE': cur['W'].append(l.split()[2])
        elif t=='CHIL': cur['C'].append(l.split()[2])
        continue
    if l[0]=='1':
        tag=l[2:6].strip()
        if tag=='NAME' and not cur['n']: cur['n']=l[7:].replace('/','').strip()
        elif tag=='SEX': cur['s']=l[6:].strip()
        elif tag=='FAMC': cur['c'].append(l.split()[2])
        elif tag=='FAMS': cur['f'].append(l.split()[2])
        elif l.startswith('1 _FSFTID'): cur['id']=l.split()[-1]
    elif l[0]=='2' and tag in('BIRT','DEAT'):
        if l.startswith('2 DATE'):
            q='b' if tag=='BIRT' else 'd'
            if not cur[q]: cur[q]=l[7:].strip()
        elif l.startswith('2 PLAC') and tag=='BIRT' and not cur['bp']: cur['bp']=l[7:].strip()[:60]
idd=lambda x:(P[x].get('id') or x) if kind=='fs' and x in P else x.strip('@').lstrip('I') if kind=='geni' else x
with open(out,'w',encoding='utf-8',newline='\n') as o:
    for x,p in P.items():
        fa=[h for c in p['c'] if c in F for h in F[c]['H']]; mo=[h for c in p['c'] if c in F for h in F[c]['W']]
        sp=[h for c in p['f'] if c in F for h in F[c]['H']+F[c]['W'] if h!=x]; ch=[h for c in p['f'] if c in F for h in F[c]['C']]
        o.write('\t'.join([idd(x),p['n'],p['s'],p['b'],p['d'],p['bp']]+[';'.join(dict.fromkeys(idd(h) for h in L)) for L in(fa,mo,sp,ch)]).replace('\r','')+'\n')
print(len(P),'people',len(F),'families')
