"""List every package that brings a target package into each eligible project, and the versions its latest releases accept.

Run in the container with network: python3 parents.py /research /f/patch
"""

import csv
import json
import pathlib
import sys
import tomllib
import urllib.request

RESEARCH, SRC = map(pathlib.Path, sys.argv[1:3])


def index(name):
    n = name.lower()
    path = f"{len(n)}/{n}" if len(n) < 3 else f"3/{n[0]}/{n}" if len(n) == 3 else f"{n[:2]}/{n[2:4]}/{n}"
    with urllib.request.urlopen(f"https://index.crates.io/{path}") as r:
        rows = [json.loads(line) for line in r.read().splitlines()]
    return [r for r in rows if not r["yanked"]]


goal = {}
with open(RESEARCH / "gate1/leftovers.csv") as f:
    for r in csv.DictReader(f):
        if r["dependency"] == "direct" and r["fixed_in"] != "none":
            goal.setdefault(r["repo"], {}).setdefault(r["package"], set()).add(r["fixed_in"])
with open(RESEARCH / "full-run/eligible.csv") as f:
    repos = [r["repo"] for r in csv.DictReader(f) if r["eligible"] == "yes"]
for repo in repos:
    print(f"\n## {repo}")
    lock = tomllib.loads((SRC / repo.replace("/", "__") / "Cargo.lock").read_text())["package"]
    for name, fixed in goal[repo].items():
        copies = [p["version"] for p in lock if p["name"] == name]
        print(f"{name} {copies} fixed in {sorted(fixed)}")
        for p in lock:
            uses = [d for d in p.get("dependencies", []) if d.split()[0] == name]
            if not uses or "source" not in p:
                continue
            have = uses[0].split()[1] if " " in uses[0] else copies[0]
            row = {}
            for v in index(p["name"]):
                reqs = {
                    d["req"] + ("?" if d["optional"] else "")
                    for d in v["deps"]
                    if name in (d["name"], d.get("package")) and d["kind"] != "dev"
                }
                row[v["vers"]] = "/".join(sorted(reqs)) or "none"
            print(f"  {p['name']} {p['version']} uses {have} | latest: {dict(list(row.items())[-4:])}")
