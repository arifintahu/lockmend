#!/bin/bash
# Which direct leftovers from Gate 1 are absent from the project's own Cargo.lock, i.e. added by `cargo update` itself?
export MSYS_NO_PATHCONV=1; here="$(cd "$(dirname "$0")" && (pwd -W 2>/dev/null || pwd))"
docker run --rm --network none --user b -v lockmend-src:/src:ro -v "$here/../gate1:/in:ro" lockmend-gate2 python3 -I -c '
import csv,os,tomllib,collections
seen=collections.defaultdict(set)
for r in csv.DictReader(open("/in/leftovers.csv")): seen[r["repo"]].add((r["package"],r["version"]))
for repo,ps in sorted(seen.items()):
    f="/src/"+repo.replace("/","__")+"/Cargo.lock"
    if not os.path.exists(f): continue
    lock=collections.defaultdict(set)
    for p in tomllib.load(open(f,"rb"))["package"]: lock[p["name"]].add(p["version"])
    for n,v in sorted(ps):
        if v not in lock[n]: print(repo,n,"after update",v,"| in original lock",sorted(lock[n]) or "absent")
'
