"""Compare results by test name. usage: tests.py  -> table; tests.py owner/repo -> regressions"""

import pathlib
import re
import sys

LOGS = pathlib.Path(__file__).parent / "logs"


def parse(path):
    """{(target, test): ok|FAILED|ignored}, plus the totals cargo reports."""
    out, target, passed, failed, split = {}, "", 0, 0, None
    if not path.exists():
        return out, 0, 0
    for line in path.read_text("utf-8", "replace").splitlines():
        if m := re.match(r"\s+Running (?:unittests )?(\S+) \(", line):
            target = m[1]
        elif m := re.match(r"\s+Doc-tests (\S+)", line):
            target = "doc " + m[1]
        elif m := re.match(r"test (.+?) \.\.\. .*?(ok|FAILED|ignored)\b", line):
            # doc test names carry a line number that moves with unrelated edits
            out[target, re.sub(r" \(line \d+\)", "", m[1])] = m[2]
        elif m := re.match(r"test (\S+)(?: - should panic)? \.\.\. ", line):
            split = (
                target,
                m[1],
            )  # the test printed something; its verdict is on a later line
        elif split and (m := re.match(r"(ok|FAILED)$", line)):
            out[split], split = m[1], None
        elif m := re.match(r"test result: .*? (\d+) passed; (\d+) failed", line):
            passed, failed = passed + int(m[1]), failed + int(m[2])
    return out, passed, failed


def report(repo):
    k = repo.replace("/", "__")
    a, ap, af = parse(LOGS / f"{k}.base.test1.log")
    b, bp, bf = parse(LOGS / f"{k}.base.test2.log")
    stable = {t for t in a if a[t] == b.get(t) == "ok"}
    row = {"base": (ap, af), "base2": (bp, bf), "stable": len(stable)}
    for s in ("up", "patch"):
        c, cp, cf = parse(LOGS / f"{k}.{s}.test1.log")
        row[s] = (cp, cf, sorted(t for t in stable if c.get(t) != "ok"))
    return row


if __name__ == "__main__":
    if len(sys.argv) > 1:
        r = report(sys.argv[1])
        for s in ("up", "patch"):
            print(s, len(r[s][2]), "stable tests not passing", r[s][2][:40])
    else:
        for line in (LOGS.parent / "projects.txt").read_text().split("\n"):
            if line:
                n = line.split("|")[0]
                r = report(n)
                print(
                    n,
                    r["base"],
                    r["base2"],
                    "stable",
                    r["stable"],
                    "up",
                    r["up"][:2],
                    "lost",
                    len(r["up"][2]),
                    "patch",
                    r["patch"][:2],
                    "lost",
                    len(r["patch"][2]),
                )
