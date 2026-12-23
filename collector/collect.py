"""Daily snapshot: new RustSec advisories, and which tracked projects match any advisory.

Reads lockfiles only; nothing is built. Needs git and cargo-audit 0.23.0 on PATH.
Writes <out>/<UTC date>/ once per day and never changes an existing day.
"""

import argparse
import collections
import concurrent.futures
import csv
import datetime
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import tomllib
import urllib.error
import urllib.request

DB_URL = "https://github.com/RustSec/advisory-db"
GATE1_DB = "29d9e4e844651b31bd6068413007e75158cdb6e4"  # new advisories count from here
MAX_ERRORS = 0.1  # above this share of failed projects, the day is not written


def git(*args, cwd=None):
    env = os.environ | {"GIT_TERMINAL_PROMPT": "0"}
    r = subprocess.run(["git", *args], cwd=cwd, env=env, capture_output=True, text=True, timeout=600, check=False)
    if r.returncode:
        raise RuntimeError(f"git {args[0]}: {r.stderr.strip()[-200:]}")
    return r.stdout


def fetch_lock(repo, branch):
    """(commit, status, lockfile bytes). Status is ok, nolock or error: <reason>."""
    commit = ""
    try:
        refs = git("ls-remote", f"https://github.com/{repo}", f"refs/heads/{branch}")
        if not refs:
            return "", "error: branch not found", None
        commit = refs.split()[0]
        url = f"https://raw.githubusercontent.com/{repo}/{commit}/Cargo.lock"
        with urllib.request.urlopen(url, timeout=60) as r:
            return commit, "ok", r.read()
    except urllib.error.HTTPError as e:
        return commit, "nolock" if e.code == 404 else f"error: HTTP {e.code}", None
    except (OSError, RuntimeError, subprocess.TimeoutExpired) as e:
        return commit, f"error: {str(e)[:120]}", None


def direct_deps(lock):
    """{(name, version)} that packages of the project itself depend on."""
    versions = collections.defaultdict(list)
    for p in lock.get("package", []):
        versions[p["name"]].append(p["version"])
    out = set()
    for p in lock.get("package", []):
        if "source" in p:
            continue
        for dep in p.get("dependencies", []):
            name, *rest = dep.split()
            out.update((name, v) for v in (rest[:1] or versions[name]))
    return out


def audit(lock_bytes, db):
    """Rows of (package, version, advisory, fixed_in, dependency) for one lockfile."""
    with tempfile.TemporaryDirectory() as tmp:
        path = pathlib.Path(tmp, "Cargo.lock")
        path.write_bytes(lock_bytes)
        cmd = ["cargo-audit", "audit", "--no-yanked", "--no-fetch", "--stale", "--json"]
        r = subprocess.run([*cmd, "--db", db, "--file", path], capture_output=True, text=True, timeout=120, check=False)
    try:
        found = json.loads(r.stdout)["vulnerabilities"]["list"]
    except (json.JSONDecodeError, KeyError) as e:
        raise RuntimeError(f"cargo-audit: {r.stderr.strip()[-120:]}") from e
    direct = direct_deps(tomllib.loads(lock_bytes.decode()))
    rows = set()
    for v in found:
        key = v["package"]["name"], v["package"]["version"]
        fixed = " or ".join(v["versions"]["patched"]) or "none"
        rows.add((*key, v["advisory"]["id"], fixed, "direct" if key in direct else "upstream"))
    return sorted(rows)


def parse_advisory(text):
    """(id, package, date) from an advisory's TOML header."""
    a = tomllib.loads(re.search(r"```toml\n(.*?)```", text, re.DOTALL)[1])["advisory"]
    return a["id"], a["package"], str(a["date"])


def new_advisories(db, old, new):
    names = git("diff", "--name-only", "--no-renames", "--diff-filter=A", old, new, "--", "crates", cwd=db)
    # RUSTSEC-0000-0000 is a placeholder; the file is added again once it gets a real ID.
    paths = [n for n in names.splitlines() if n.endswith(".md") and "RUSTSEC-0000-" not in n]
    return sorted(parse_advisory(git("show", f"{new}:{n}", cwd=db)) for n in paths)


def previous_db_commit(out):
    runs = sorted(out.glob("*/run.json"))
    return json.loads(runs[-1].read_text())["advisory_db"] if runs else GATE1_DB


def write_csv(path, header, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(header)
        w.writerows(rows)


def main():
    here = pathlib.Path(__file__).parent
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--projects", type=pathlib.Path, default=here / "projects.txt")
    ap.add_argument("--out", type=pathlib.Path, default=here / "data")
    ap.add_argument("--db", type=pathlib.Path, required=True, help="where to keep the advisory-db clone")
    args = ap.parse_args()

    now = datetime.datetime.now(datetime.UTC)
    day = args.out / now.date().isoformat()
    if day.exists():
        print(f"{day.name} is already collected")
        return 0

    if (args.db / ".git").exists():
        git("fetch", "-q", "origin", "main", cwd=args.db)
        git("checkout", "-q", "--detach", "FETCH_HEAD", cwd=args.db)
    else:
        git("clone", "-q", DB_URL, str(args.db))
    old, new = previous_db_commit(args.out), git("rev-parse", "HEAD", cwd=args.db).strip()
    advisories = new_advisories(args.db, old, new)

    tracked = [line.split()[:2] for line in args.projects.read_text().splitlines() if line.strip()]
    with concurrent.futures.ThreadPoolExecutor(8) as pool:
        locks = list(pool.map(lambda t: fetch_lock(*t), tracked))
    projects, findings = [], []
    for (repo, _), (commit, status, lock) in zip(tracked, locks, strict=True):
        if status == "ok":
            try:
                findings += [(repo, *row) for row in audit(lock, args.db)]
            except (RuntimeError, ValueError, subprocess.TimeoutExpired) as e:
                status = f"error: {str(e)[:120]}"
        projects.append((repo, commit, status))

    count = collections.Counter(s.split(":")[0] for _, _, s in projects)
    ids = {a[0] for a in advisories}
    hit = {f[0] for f in findings if f[3] in ids}
    print(f"{day.name}: {len(advisories)} new advisories, matching {len(hit)} projects")
    print(f"projects {dict(count)}, vulnerable {len({f[0] for f in findings})}, findings {len(findings)}")
    if count["error"] > MAX_ERRORS * len(tracked):
        print("too many failed projects, nothing written", file=sys.stderr)
        return 1

    # Write aside, then rename, so a crash never leaves half a day behind.
    part = args.out / f".{day.name}.part"
    part.mkdir(parents=True, exist_ok=True)
    write_csv(part / "new-advisories.csv", ["advisory", "package", "date"], advisories)
    write_csv(part / "projects.csv", ["repo", "commit", "status"], projects)
    header = ["repo", "package", "version", "advisory", "fixed_in", "dependency"]
    write_csv(part / "findings.csv", header, findings)
    run = {"collected_at": now.isoformat(timespec="seconds"), "advisory_db": new, "previous_advisory_db": old}
    (part / "run.json").write_text(json.dumps(run, indent=2) + "\n")
    part.rename(day)
    return 0


if __name__ == "__main__":
    sys.exit(main())
