import json,glob,os,tomllib,datetime as D,statistics as S,collections
def L(p):
    try:return json.load(open(p))['vulnerabilities']['list']
    except Exception:return None
# --- before/after
T=lambda x:(x['package']['name'],x['package']['version'],x['advisory']['id'])
b=a=rb=ra=np_=dirn=tr=0;fixrepos=0;only=collections.Counter()
for f in sorted(glob.glob('/tmp/t/s2/*.lock.json')):
    k=os.path.basename(f);A=L(f);B=L('/tmp/t/a0/'+k)
    if A is None or B is None:continue
    B={T(x) for x in B};Am={T(x):x for x in A if x['advisory'].get('informational') is None}
    b+=len(B);a+=len(Am);rb+=1;ra+=bool(Am)
    lk=tomllib.load(open('/tmp/t/a1/'+k[:-5],'rb'))
    loc=[p for p in lk['package'] if 'source' not in p]
    deps=set()
    for p in loc:
        for d in p.get('dependencies',[]):deps.add(tuple(d.split()[:2]) if ' ' in d else (d,))
    dd=0
    for t,x in Am.items():
        if not x['versions']['patched']:np_+=1;continue
        if (t[0],) in deps or (t[0],t[1]) in deps:dirn+=1;dd=1
        else:tr+=1
    fixrepos+=dd
print(f'repos vulnerable before {rb}, after {ra} ({ra/rb:.0%}); findings {b}->{a} ({1-a/b:.0%} cleared); no patch {np_}; direct dep {dirn}; transitive {tr}; repos with a direct leftover {fixrepos}')
# --- history
P=lambda s:D.date.fromisoformat(s)
ex=0;H={30:[0,0],90:[0,0],180:[0,0],365:[0,0]};R=set();life=[]
now=P('2026-12-22');n=0;first=[];curr=0
for d in glob.glob('/tmp/t/h/*/'):
    sn=[]
    for j in sorted(glob.glob(d+'*.json')):
        v=L(j)
        if v is not None:sn.append((P(os.path.basename(j)[:-5]),v))
    if not sn:continue
    n+=1;first.append(sn[0][0])
    adv={x['advisory']['id']:P(x['advisory']['date']) for _,v in sn for x in v}
    for i,p in adv.items():
        S0=[(t,any(x['advisory']['id']==i for x in v)) for t,v in sn if t>=p]
        if sn[0][0]>p or not S0 or not S0[0][1]:continue
        ex+=1;R.add(d)
        for h in H:
            Z=[q for t,q in S0 if t>=p+D.timedelta(h)]
            if Z:H[h][1]+=1;H[h][0]+=Z[0]
print('history repos',n,'earliest',min(first),'median start',S.median_low(first),'exposures',ex,'in repos',len(R))
for h,(x,y) in H.items():print(f'still present at first monthly snapshot >= {h}d after advisory: {x}/{y} = {x/y:.0%}')
