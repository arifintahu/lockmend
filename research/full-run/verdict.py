"""Compare each automatic upgrade with the original commit, in the order of the plan's checks."""

import csv
import pathlib
import re

HERE = pathlib.Path(__file__).parent
LOGS, OUT = HERE / "logs", HERE / "results"


def tests(path):
    ok, bad = set(), set()
    for m in re.finditer(r"^test (\S.*?) \.\.\. .*?\b(ok|FAILED)\b", path.read_text(errors="replace"), re.MULTILINE):
        (ok if m[2] == "ok" else bad).add(m[1])
    return ok, bad


def audit(path):
    return {tuple(line.split("\t")) for line in path.read_text().splitlines()}


def targets():
    out = {}
    for r in csv.DictReader(open(HERE.parent / "gate1" / "leftovers.csv", encoding="utf-8")):
        if r["dependency"] == "direct" and r["fixed_in"] != "none":
            out.setdefault(r["repo"], set()).add((r["package"], r["advisory"]))
    return out


def verdict(repo, how, wanted):
    key = repo.replace("/", "__")
    prep = LOGS / f"{key}.{how}.prep.log"
    if not prep.exists():
        return "not run", ""
    if not (OUT / f"{key}.{how}.audit.tsv").exists():
        failed = re.search(
            r"^(RESOLVE|FETCH|APPLY)_FAILED|^PROTECTED_FILE|^FOREIGN_SOURCE",
            prep.read_text(errors="replace"),
            re.MULTILINE,
        )
        return "fail: does not resolve" if failed else "unfinished", ""
    before, after = audit(OUT / f"{key}.original.audit.tsv"), audit(OUT / f"{key}.{how}.audit.tsv")
    left = sorted({(p, a) for p, _, a in after} & wanted)
    new = sorted({a for *_, a in after} - {a for *_, a in before})
    if left or new:
        names = ", ".join(sorted({p for p, _ in left}))
        return (
            "fail: still vulnerable",
            f"{len(left)} of {len(wanted)} target advisories left ({names}); new: {' '.join(new) or 'none'}",
        )
    build = LOGS / f"{key}.{how}.build.log"
    if not build.exists():
        return "to build", ""
    if not (LOGS / f"{key}.{how}.exit").exists():
        return "unfinished", ""
    exits = dict(re.findall(r"^(\w+)=(\d+)", (LOGS / f"{key}.{how}.exit").read_text(), re.MULTILINE))
    if exits["build"] != "0":
        return "fail: over 20 minutes" if exits["build"] == "124" else "fail: does not compile", ""
    last = "test2" if "test2" in exits else "test1"
    if exits[last] == "124":
        return "fail: tests over 20 minutes twice", ""
    (ok1, bad1), (ok2, bad2) = (tests(LOGS / f"{key}.base.test{n}.log") for n in (1, 2))
    ok, bad = tests(LOGS / f"{key}.{how}.{last}.log")
    base = ok1 & ok2
    lost = (base - ok) | (bad - bad1 - bad2)
    if lost:
        return "fail: tests", f"{len(lost)} of {len(base)} lost, e.g. {min(lost)}"
    return "PASS", f"{len(base)} tests"


if __name__ == "__main__":
    goal = targets()
    for r in csv.DictReader(open(HERE / "eligible.csv")):
        if r["eligible"] == "yes":
            for how in ("update", "upgrade", "minimal", "patch"):
                print(f"{r['repo']:26} {how:8} {' | '.join(verdict(r['repo'], how, goal[r['repo']]))}")
