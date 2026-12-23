import json,glob,os,tomllib,collections
par=collections.defaultdict(set);tot=0;bl=collections.Counter();vul=collections.defaultdict(set);sev=collections.Counter()
for f in glob.glob('/tmp/t/s2/*.lock.json'):
    k=os.path.basename(f)[:-10]
    try:A=json.load(open(f))['vulnerabilities']['list']
    except Exception:continue
    P=tomllib.load(open(f'/tmp/t/a1/{k}.lock','rb'))['package']
    rev=collections.defaultdict(set);cnt=collections.Counter(p['name'] for p in P)
    for p in P:
        for d in p.get('dependencies',[]):rev[tuple(d.split()[:2]) if ' ' in d else (d,)].add((p['name'],'source' in p))
    for t in {(x['package']['name'],x['package']['version'],x['advisory']['id']) for x in A if x['versions']['patched']}:
        ps=rev[(t[0],t[1])]|(rev[(t[0],)] if cnt[t[0]]==1 else set())
        tot+=1;vul[t[0]].add(k)
        if ps and all(s for _,s in ps):
            bl['transitive']+=1
            for n,_ in ps:par[n].add(k)
print(tot,bl);print('vulnerable crates by projects',[(a,len(b)) for a,b in sorted(vul.items(),key=lambda z:-len(z[1]))[:10]])
print('blocking parents by projects',[(a,len(b)) for a,b in sorted(par.items(),key=lambda z:-len(z[1]))[:15]],len(par))
