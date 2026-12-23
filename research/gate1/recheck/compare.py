"""Split Gate 1 leftovers into findings that were already there and ones `cargo update` added."""

import collections
import csv
import pathlib

HERE = pathlib.Path(__file__).parent
G1 = HERE.parent

before = collections.defaultdict(set)
versions = collections.defaultdict(set)
informational = 0
for repo, _, pkg, ver, adv, info in csv.reader(open(HERE / "original-findings.csv")):
    before[repo]
    if pkg:
        before[repo].add((pkg, ver, adv))
        versions[repo, pkg, adv].add(ver)
        informational += bool(info)

gate1 = {r["repo"]: r for r in csv.DictReader(open(G1 / "before-after.csv"))}
left = list(csv.DictReader(open(G1 / "leftovers.csv")))
drift = [r for r in gate1 if int(gate1[r]["findings_before"]) != len(before[r])]
print("projects", len(gate1), "findings before", sum(map(len, before.values())))
print(
    "informational",
    informational,
    "projects whose before-count differs from Gate 1",
    drift,
)

old, added = [], []
for x in left:
    (old if versions[x["repo"], x["package"], x["advisory"]] else added).append(x)
repos = {x["repo"] for x in left}
still = {x["repo"] for x in old}
print("leftovers", len(left), "already there", len(old), "added by update", len(added))
print("projects with leftovers", len(repos), "still vulnerable", len(still))
print("only added findings:", sorted(repos - still))
fix = [x for x in old if x["fixed_in"] != "none"]
print(
    "already there with a fix",
    len(fix),
    collections.Counter(x["dependency"] for x in fix),
)
print("projects with a fixable leftover", len({x["repo"] for x in fix}))
for (repo, pkg, ver), advs in sorted(
    collections.Counter((x["repo"], x["package"], x["version"]) for x in added).items()
):
    print("  added:", repo, pkg, ver, advs)
