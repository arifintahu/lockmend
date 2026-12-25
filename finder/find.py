# /// script
# requires-python = ">=3.11"
# ///
"""Find new tasks: projects where a vulnerable direct dependency needs a real patch, and that we can build and test.

uv run finder/find.py list                   candidates in the newest daily snapshot
uv run finder/find.py screen                 no builds: try the automatic upgrade on each candidate
uv run finder/find.py prove [--limit 5]      build and test the rest, and save the ones that work in checker/tasks/

Results go to finder/results.csv. A project that is already there is skipped, so a stopped run can continue.
All project code runs only inside the checker's containers.
"""

import argparse
import collections
import concurrent.futures
import csv
import io
import json
import pathlib
import re
import sys
import tomllib

HERE = pathlib.Path(__file__).parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "checker"))
import check

ADVISORY_DB = "29d9e4e844651b31bd6068413007e75158cdb6e4"  # the one in the checker's image
TOOLCHAINS = ("1.99.1", "1.100.1")  # the ones in the checker's image; the last one is the default
RESULTS, WORK = HERE / "results.csv", HERE / "work"
FIELDS = ["repo", "commit", "packages", "advisories", "automatic_upgrade", "kept_by", "tests", "result", "why"]


# ---------------------------------------------------------------- choosing candidates: reads data, runs nothing


def numbers(version):
    parts = re.split(r"[-+]", version)[0].split(".")
    return tuple(int(p) for p in [*parts, "0", "0"][:3])


def series(version):
    """Versions of one series are compatible for Cargo: 1.x, 0.4.x or 0.0.3."""
    a, b, c = numbers(version)
    return (a,) if a else (0, b) if b else (0, 0, c)


def needs_new_series(version, fixed_in):
    """True if there is a fix, but `cargo update` cannot reach it. fixed_in is like '>=1.2.3, <2.0.0 or >=2.1.0'."""
    fixes = re.findall(r"(?:>=|>|\^|=|~)\s*(\d[^\s,]*)", fixed_in)
    return bool(fixes) and not any(series(f) == series(version) and numbers(f) >= numbers(version) for f in fixes)


def candidates(findings, projects, skip):
    """{repo: (commit, packages)} where every advisory of a direct package needs a new series."""
    commits, found = {p["repo"]: p["commit"] for p in projects}, collections.defaultdict(set)
    for f in findings:
        if f["dependency"] == "direct" and f["repo"] not in skip and needs_new_series(f["version"], f["fixed_in"]):
            found[f["repo"]].add(f["package"])
    return {repo: (commits[repo], sorted(packages)) for repo, packages in sorted(found.items())}


def holders(lock_text, packages):
    """The project's own packages that depend directly on one of these packages."""
    out = set()
    for p in tomllib.loads(lock_text).get("package", []):
        if "source" not in p and packages & {d.split()[0] for d in p.get("dependencies", [])}:
            out.add(p["name"])
    return sorted(out)


def keepers(lock_text, vulnerable, source=""):
    """Other people's packages (name@version) that still depend on one of these (name, version) pairs."""
    lock = tomllib.loads(lock_text).get("package", [])
    versions = collections.defaultdict(list)
    for p in lock:
        versions[p["name"]].append(p["version"])
    out = set()
    for p in lock:
        for dep in p.get("dependencies", []) if p.get("source", "").startswith(source or ("registry", "git")) else []:
            name, *rest = dep.split()
            if any((name, v) in vulnerable for v in (rest[:1] or versions[name])):
                out.add(f"{p['name']}@{p['version']}")
    return sorted(out)


def toolchain(text):
    m = re.search(r"\d+\.\d+(\.\d+)?", text)
    wanted = m[0] if m else ""
    return next((t for t in TOOLCHAINS if t == wanted or t.startswith(wanted + ".")), TOOLCHAINS[-1])


def read_csv(path):
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def tried_before():
    """Projects from our research, whose fixes or failures are public, and those that already are tasks."""
    lists = [ROOT / "research/gate2/projects.txt", ROOT / "research/full-run/projects.txt"]
    out = {line.split("|")[0] for path in lists for line in path.read_text(encoding="utf-8").splitlines()}
    tasks = (ROOT / "checker/tasks").glob("*.json")
    return out | {t["repo"] for p in tasks if "repo" in (t := json.loads(p.read_text(encoding="utf-8")))}


def newest():
    day = max(p for p in (ROOT / "collector/data").iterdir() if p.is_dir())
    return candidates(read_csv(day / "findings.csv"), read_csv(day / "projects.csv"), tried_before())


# ---------------------------------------------------------------- trying them: only in containers

# Raises the vulnerable packages to their newest version, and moves only what that forces in Cargo.lock.
# Like Dependabot, it does not hold a version back because the project names an older Rust version.
UPGRADE = r"""
command -v cargo-upgrade >/dev/null || exit 5
export CARGO_HOME=/tmp/ch CARGO_RESOLVER_INCOMPATIBLE_RUST_VERSIONS=allow; args=""; for p in "$@"; do args="$args -p $p"; done
cargo metadata --format-version 1 --locked 2>/tmp/log >/dev/null || { grep -v "Updating\|Download" /tmp/log | head -c 600; exit 6; }
# It can fail in a last offline step after it changed the manifests. What counts is whether the result resolves.
cargo upgrade --incompatible allow --pinned allow $args >/tmp/log 2>&1
git diff --quiet -- "*.toml" && { tail -n 3 /tmp/log; exit 3; }
git checkout -q -- Cargo.lock; cargo metadata --format-version 1 2>/tmp/log >/dev/null || { tail -c 900 /tmp/log; exit 4; }
"""

# Then updates the packages that still hold a vulnerable version, as far as their own version range allows.
# Without arguments it updates everything: a fixed version can need a newer copy of an unrelated package.
UPDATE = r"""
export CARGO_HOME=/tmp/ch CARGO_RESOLVER_INCOMPATIBLE_RUST_VERSIONS=allow
[ $# = 0 ] && cargo update 2>&1 | tail -n 3
for p in "$@"; do cargo update "$p" 2>&1 | tail -n 3; done
"""

HELD_BACK = {"result": "held back", "why": "the packages in kept_by still need a vulnerable version"}


def screen(repo, commit, packages):
    """Everything that needs no build. Returns a dict to continue with, or with a final result."""
    out = {"repo": repo, "commit": commit, "packages": " ".join(packages)}
    task = {"repo": repo, "commit": commit, "advisory_db": ADVISORY_DB, "toolchain": TOOLCHAINS[-1]}
    box = check.Box(task)
    try:
        check.clone(box)
        lock = box.run(["cat", "Cargo.lock"])[1]
        wanted = box.run(["sh", "-c", "cat rust-toolchain rust-toolchain.toml 2>/dev/null; true"])[1]
        task["toolchain"] = toolchain(wanted)
        if not (own := holders(lock, set(packages))):
            return out | {"result": "unusable", "why": "no package of the project depends on it directly"}
        task["advisories"] = sorted({a for name, _, a in check.audit(box) if name in packages})
        if not task["advisories"]:
            return out | {
                "result": "unusable",
                "why": "the checker's advisory database does not have the advisories yet",
            }
        task |= {"test_args": [x for p in own for x in ("-p", p)], "limit_seconds": 1200}
        out |= {"advisories": len(task["advisories"]), "task": task}
        code, log = box.run(["bash", "-c", UPGRADE, "_", *packages], network=True, seconds=900)
        if code == 6:
            return out | {"result": "unusable", "why": f"the original does not resolve here: {short(log)}"}
        if code not in (0, 3, 4):  # says nothing about the project, so do not record it
            raise SystemExit(f"{repo}: the upgrade could not run (exit {code}): {log[-300:]}")
        if code != 0:
            # The checker refuses a patch that moves a git dependency, so a vulnerable version it needs stays.
            matching = {(n, v) for n, v, a in check.audit(box) if a in task["advisories"]}
            if kept := keepers(lock, matching, "git"):
                return out | {"automatic_upgrade": "does not resolve", "kept_by": " ".join(kept)} | HELD_BACK
            how = "changes nothing" if code == 3 else "does not resolve"
            return out | {"automatic_upgrade": how, "log": log[-900:]}
        everything = False
        for _ in range(6):  # an updated package can bring in another one that has to move
            left = {(n, v) for n, v, a in check.audit(box) if a in task["advisories"]}
            before = box.run(["cat", "Cargo.lock"])[1]
            kept = keepers(before, left)
            if not left or everything:
                break
            names = [*kept, *(f"{n}@{v}" for n, v in left)]
            box.run(["bash", "-c", UPDATE, "_", *names], network=True, seconds=600)
            if box.run(["cat", "Cargo.lock"])[1] == before:
                everything = True
                box.run(["bash", "-c", UPDATE], network=True, seconds=600)
        out["kept_by"] = " ".join(kept)
        if left and kept:
            return out | {"automatic_upgrade": "still vulnerable"} | HELD_BACK
        diff = box.run(["git", "diff", "--no-ext-diff"])[1]
        return out | {"automatic_upgrade": "still vulnerable" if left else "resolves", "diff": diff}
    except (check.Infra, tomllib.TOMLDecodeError) as e:
        return out | {"result": "unusable", "why": str(e)}
    finally:
        box.close()


def prove(found):
    """Build and test the original, then the automatic upgrade. Returns (row, baseline or None)."""
    task = found["task"]
    try:
        baseline = check.make_baseline(task)
    except check.Infra as e:
        return found | {"result": "unusable", "why": str(e)}, None
    found = found | {"tests": len(baseline["passing"])}
    if found["automatic_upgrade"] == "resolves":
        checked = check.check_patch(task, baseline, found["diff"].encode(), io.StringIO())
        if checked["verdict"] == "error":
            return found | {"result": "unusable", "why": "the automatic upgrade could not be checked"}, None
        if checked["verdict"] != "fail":
            return found | {"automatic_upgrade": "works", "result": "too easy", "why": "no patch is needed"}, None
        found["automatic_upgrade"] = "fails: " + next(c["check"] for c in checked["checks"] if c["result"] == "fail")
    return found | {"result": "task", "why": ""}, baseline


# ---------------------------------------------------------------- commands


def short(text):
    """The first line that explains an error."""
    lines = [x.strip() for x in text.splitlines() if x.strip()]
    return next((x for x in lines if x.startswith("error")), lines[0] if lines else "")[:200]


def save_result(row):
    new = not RESULTS.exists()
    with open(RESULTS, "a", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, FIELDS, lineterminator="\n", extrasaction="ignore", restval="")
        if new:
            w.writeheader()
        w.writerow(row | {"why": short(row.get("why", ""))})
    print(f"{row['repo']}: {row['result']} {short(row.get('why', ''))}", flush=True)


def save_task(found, baseline):
    name = found["repo"].split("/")[1].lower()
    folder = ROOT / "checker/tasks"
    if (folder / f"{name}.json").exists():
        name = found["repo"].replace("/", "-").lower()
    for path, data, indent in ((f"{name}.json", found["task"], 2), (f"{name}.baseline.json", baseline, 1)):
        (folder / path).write_text(json.dumps(data, indent=indent) + "\n", encoding="utf-8", newline="\n")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["list", "screen", "prove"])
    ap.add_argument("--limit", type=int, default=1000, help="prove at most this many projects")
    a = ap.parse_args()
    done = {r["repo"] for r in read_csv(RESULTS)} if RESULTS.exists() else set()
    if a.command == "list":
        for repo, (commit, packages) in newest().items():
            print(repo, commit[:12], *packages, "(done)" if repo in done else "")
        return
    WORK.mkdir(exist_ok=True)

    def path(repo):
        return WORK / f"{repo.replace('/', '__')}.json"

    if a.command == "screen":
        todo = [(r, *c) for r, c in newest().items() if r not in done and not path(r).exists()]
        pool = concurrent.futures.ThreadPoolExecutor(3)
        try:
            for row in pool.map(lambda t: screen(*t), todo):
                if "result" in row:
                    save_result(row)
                else:
                    path(row["repo"]).write_text(json.dumps(row), encoding="utf-8")
                    print(f"{row['repo']}: the automatic upgrade {row['automatic_upgrade']}", flush=True)
        finally:
            pool.shutdown(cancel_futures=True)
        return
    todo = [json.loads(p.read_text(encoding="utf-8")) for p in WORK.glob("*.json")]
    todo = sorted((t for t in todo if t["repo"] not in done), key=lambda t: len(t["task"]["test_args"]))
    for found in todo[: a.limit]:
        row, baseline = prove(found)
        if baseline:
            save_task(row, baseline)
        save_result(row)


if __name__ == "__main__":
    main()
