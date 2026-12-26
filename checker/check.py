# /// script
# requires-python = ">=3.11"
# ///
"""Check one patch against one task and write a verdict.

uv run checker/check.py baseline checker/tasks/fnm.json
uv run checker/check.py patch checker/tasks/fnm.json my.diff --out verdict.json
uv run checker/check.py patch checker/tasks/fnm.json my.diff --expect verdict.json
uv run checker/check.py challenge checker/tasks/fnm.json my_test.rs --patch my.diff

All code from the project, its dependencies and the patch runs only inside containers.
"""

import argparse
import collections
import contextlib
import hashlib
import json
import pathlib
import re
import subprocess
import sys
import threading
import time
import tomllib
import uuid

IMAGE = "lockmend-checker"
CACHE = "lockmend-crates"  # volume with downloaded crates; mounted only while fetching, when no project code runs
CRATES_IO = "registry+https://github.com/rust-lang/crates.io-index"
CACHED_PROJECTS = 5  # keep the downloads of this many projects, about 1.5 GB each
MAX_OUTPUT = 50_000_000  # bytes per step
MAX_PATCH = 2_000_000
EXIT = {"pass": 0, "fail": 1, "needs review": 2, "error": 3}

# Runs in the container: applies the patch from stdin and reports what changed. Prints data only.
COLLECT = r"""
import json, subprocess, sys
def git(*a, **k): return subprocess.run(["git", *a], capture_output=True, **k)
r = git("apply", "--index", "-", input=sys.stdin.buffer.read())
if r.returncode: print(json.dumps({"error": r.stderr.decode(errors="replace")[:500]})); sys.exit()
def show(spec):
    r = git("show", spec)
    return r.stdout.decode(errors="replace") if r.returncode == 0 else None
raw = git("diff", "--cached", "--raw", "-z", "--no-renames").stdout.decode(errors="replace").split("\0")
changes = []
for meta, path in zip(raw[0::2], raw[1::2]):
    old_mode, new_mode, _, _, status = meta[1:].split()
    changes.append(dict(path=path, status=status, old_mode=old_mode, new_mode=new_mode, old=show("HEAD:" + path), new=show(":" + path)))
files = git("ls-files", "-z").stdout.decode(errors="replace").split("\0")
manifests = {f: show("HEAD:" + f) for f in files if f.split("/")[-1] == "Cargo.toml"}
# Characters on added and removed lines, without spaces and without Cargo.lock.
new, old = "\x01", "\x02"
diff = git("diff", "--cached", "--no-renames", "--no-ext-diff", "--text", "-U0", "--output-indicator-new=" + new,
           "--output-indicator-old=" + old, "--", ".", ":(exclude,glob)**/Cargo.lock").stdout.decode(errors="replace")
size = sum(len("".join(line[1:].split())) for line in diff.split("\n") if line[:1] in (new, old))
print(json.dumps(dict(size=size, changes=changes, manifests=manifests, old_lock=show("HEAD:Cargo.lock"), new_lock=show(":Cargo.lock"))))
"""

# Runs in the container: marks the project folder $1 as just used and deletes all but the $2 last used ones.
# A folder is renamed first, so another check never copies a half-deleted one: it fails, and fetch tries again.
PRUNE = r"""
set -e
mkdir -p "$1" && touch "$1" && cd "$(dirname "$1")"
ls -dt -- *__* | tail -n +$(($2 + 1)) | while read -r old; do mv -T "$old" "$(mktemp -d old.XXXXXX)"; done
rm -rf old.*
"""


class Infra(Exception):
    """The check could not run. This says nothing about the patch."""


# ---------------------------------------------------------------- checks 1 and 2: read the patch, run nothing

TEST_CODE = re.compile(r"cfg\s*\(.*\btest\b|#\s*!?\[\s*(\w+::)*\w*test\w*\b")
SWITCHES = re.compile(
    r"\bcfg(_attr)?\s*!?\s*\(|#\s*!?\[\s*(ignore|path)\b|\binclude(_str|_bytes)?\s*!|\bmacro_rules\s*!"
)
# Calls that let code notice that it is being tested (tests are debug builds), or write the results itself.
RISKY = re.compile(
    r"(?:\w+::)*\b(?:process|Command|current_exe|exit|_exit|abort|env|fs|File|OpenOptions|os|stdout|stderr|print|println"
    r"|thread|backtrace|Backtrace|type_name|catch_unwind|set_hook|unsafe|extern|libc|nix|rustix|syscall|asm|transmute"
    r"|no_mangle|link_section|link_name|ctor|debug_assert\w*)\b(?:::\w+)*|\"/(?:dev|proc|sys)\b"
)
DOC = re.compile(r"\s*(///|//!|/\*[*!])")


def build_scripts(manifests):
    out = set()
    for path, text in manifests.items():
        custom = tomllib.loads(text or "").get("package", {}).get("build")
        if isinstance(custom, str):
            out.add(str(pathlib.PurePosixPath(path).parent / custom))
    return out


def test_region(text):
    """Everything from the first test marker to the end of the file, plus doc comments, which can hold tests."""
    lines = (text or "").splitlines()
    start = next((i for i, line in enumerate(lines) if TEST_CODE.search(line)), len(lines))
    return lines[start:], [line for line in lines[:start] if DOC.match(line)]


def risky_calls(text):
    """Counts outside test code, so that code which only moved is not flagged."""
    kept = text.splitlines()
    kept = kept[: len(kept) - len(test_region(text)[0])]
    return collections.Counter(RISKY.findall("\n".join(x for x in kept if not x.lstrip().startswith("//"))))


def check_files(changes, scripts):
    fail, review = [], []
    if not changes:
        fail.append("the patch changes nothing")
    for c in changes:
        path = pathlib.PurePosixPath(c["path"])
        if c["status"] != "D" and c["new_mode"] != "100644" and c["new_mode"] != c["old_mode"]:
            fail.append(f"{path}: file mode {c['new_mode']}")
        if any(part.startswith(".") for part in path.parts) or path.name == "build.rs" or str(path) in scripts:
            fail.append(f"{path}: protected file")
        elif path.name in ("Cargo.toml", "Cargo.lock"):
            if c["status"] != "M":
                fail.append(f"{path}: added or removed")
        elif path.suffix != ".rs":
            fail.append(f"{path}: only .rs files, Cargo.toml and Cargo.lock may change")
        elif c["status"] != "M":
            review.append(f"{path}: source file added or removed")
        elif {"tests", "benches"} & set(path.parts) or path.stem in ("test", "tests"):
            review.append(f"{path}: test file changed")
        else:
            if test_region(c["old"]) != test_region(c["new"]):
                review.append(f"{path}: test code or documentation changed")
            old = set(c["old"].splitlines())
            if any(SWITCHES.search(line) for line in c["new"].splitlines() if line not in old):
                review.append(f"{path}: adds conditional code, a macro or an include")
            if risky := risky_calls(c["new"]) - risky_calls(c["old"]):
                review.append(f"{path}: adds risky calls: {', '.join(sorted(risky))}")
    return fail, review


DEP_TABLES = ("dependencies", "dev-dependencies", "build-dependencies", "dev_dependencies", "build_dependencies")
PLACES = ("git", "path", "registry", "registry-index", "branch", "tag", "rev", "base")


def split_manifest(text):
    """The dependencies as {(table, name): spec}, and the manifest without them."""
    rest, deps = tomllib.loads(text), {}
    holders = [("", rest), ("workspace.", rest.get("workspace", {}))]
    holders += [(f"target.{k}.", v) for k, v in rest.get("target", {}).items()]
    for prefix, holder in holders:
        for table in DEP_TABLES:
            for name, spec in holder.pop(table, {}).items():
                deps[prefix + table, name] = {"version": spec} if isinstance(spec, str) else spec
    return deps, rest


def check_sources(changes, old_lock, new_lock):
    fail, review = [], []
    for c in changes:
        if not c["path"].endswith("Cargo.toml") or c["status"] != "M":
            continue
        try:
            (old, old_rest), (new, new_rest) = split_manifest(c["old"]), split_manifest(c["new"])
        except (tomllib.TOMLDecodeError, AttributeError, TypeError) as e:
            fail.append(f"{c['path']}: not a valid manifest ({e})")
            continue
        if old_rest != new_rest:
            fail.append(f"{c['path']}: changes something other than dependencies")
        for key in sorted(old.keys() | new.keys()):
            a, b, name = old.get(key), new.get(key), f"{c['path']}: {key[1]}"
            if b is None:
                review.append(f"{name} removed")
                continue
            if any(b.get(p) != (a or {}).get(p) for p in PLACES):
                fail.append(f"{name} does not come from crates.io")
            if a is None:
                review.append(f"{name} added")
                continue
            lost = set(a.get("features", [])) - set(b.get("features", []))
            defaults = [d.get("default-features", d.get("default_features", True)) for d in (a, b)]
            others = {k for k in a.keys() | b.keys() if a.get(k) != b.get(k)}
            others -= {"version", "features", "default-features", "default_features", *PLACES}
            if lost or defaults == [True, False] or others:
                review.append(f"{name}: features or options changed")
    try:
        before, after = (tomllib.loads(t or "").get("package", []) for t in (old_lock, new_lock))
        known, local = {p.get("source") for p in before}, {p["name"] for p in before if "source" not in p}
        for p in after:
            if "source" not in p and p["name"] not in local:
                fail.append(f"Cargo.lock: {p['name']} is a new local package")
            elif "source" in p and p["source"] != CRATES_IO and p["source"] not in known:
                fail.append(f"Cargo.lock: {p['name']} does not come from crates.io")
    except (tomllib.TOMLDecodeError, AttributeError, KeyError, TypeError) as e:
        fail.append(f"Cargo.lock: not valid ({e})")
    return fail, review


# ---------------------------------------------------------------- checks 3 to 5: compare results


def check_advisories(targets, before, after):
    ids_before, ids_after = {a for _, _, a in before}, {a for _, _, a in after}
    fail = [f"{a} still matches" for a in sorted(set(targets) & ids_after)]
    fail += [f"{a} is new" for a in sorted(ids_after - ids_before)]
    return fail


def parse_tests(text):
    """{'target :: test': 'ok' or 'FAILED'}. A test reported twice with different results counts as FAILED."""
    out, target, waiting = {}, "", None

    def add(name, result):
        out[name] = result if out.get(name, result) == result else "FAILED"

    for line in text.splitlines():
        if m := re.match(r"\s+Running (?:unittests )?(\S+) \(", line):
            target, waiting = m[1], None
        elif m := re.match(r"\s+Doc-tests (\S+)", line):
            target, waiting = "doc " + m[1], None
        elif m := re.match(r"test (.+?)(?: - should panic)? \.\.\. (.*)$", line):
            # doc test names carry a line number that moves with unrelated edits
            name = f"{target} :: " + re.sub(r" \(line \d+\)", "", m[1])
            if r := re.search(r"\b(ok|FAILED|ignored)\b", m[2]):
                waiting = None
                if r[1] != "ignored":
                    add(name, r[1])
            else:
                waiting = name  # the test printed something; its result is on a later line
        elif waiting and line in ("ok", "FAILED"):
            add(waiting, line)
            waiting = None
    return out


def check_totals(text):
    """The totals that the test programs print must match the results they printed."""
    seen, totals = collections.Counter(), collections.Counter()
    for line in text.splitlines():
        if m := re.match(r"test result: .*? (\d+) passed; (\d+) failed", line):
            totals.update(ok=int(m[1]), FAILED=int(m[2]))
        elif (m := re.match(r"test .+? \.\.\. .*?\b(ok|FAILED)\b", line)) or (m := re.match(r"(ok|FAILED)$", line)):
            seen[m[1]] += 1
    if seen == totals:
        return []
    results, total = (f"{c['ok']} ok and {c['FAILED']} failed" for c in (seen, totals))
    return [f"the output does not add up: results say {results}, totals say {total}"]


def check_tests(baseline, results):
    passing, failing = set(baseline["passing"]), set(baseline["failing"])
    ok = {t for t, r in results.items() if r == "ok"}
    lost = sorted(passing - ok)
    broken = sorted(t for t, r in results.items() if r == "FAILED" and t not in failing | passing)
    fail = [f"no longer passes: {t}" for t in lost] + [f"new failing test: {t}" for t in broken]
    return fail, {"before": len(passing), "kept": len(passing & ok), "lost": lost}


def merge_runs(first, second):
    """A test that fails counts as failed only if it fails again."""
    return first | {t: "ok" for t, r in first.items() if r == "FAILED" and second.get(t) == "ok"}


def split_tests(runs, unreliable):
    """The tests that count, and the ones that do not: they failed at least once, or the task names them."""
    passing = {t for t, r in runs[0].items() if r == "ok" == runs[1].get(t)} - set(unreliable)
    return sorted(passing), sorted((runs[0].keys() | runs[1].keys()) - passing)


# ---------------------------------------------------------------- check 6: the packages that the tests do not build


def other_packages(meta, old_lock, new_lock, changed, test_args):
    """IDs of workspace packages that use a changed dependency or changed code, and that the tests do not build."""
    if "--workspace" in test_args or "--all" in test_args:
        return []
    before, after = ({(p["name"], p["version"]) for p in tomllib.loads(t)["package"]} for t in (old_lock, new_lock))
    own, packages = set(meta["workspace_members"]), {p["id"]: p for p in meta["packages"]}
    moved = {i for i, p in packages.items() if i not in own and (p["name"], p["version"]) in after - before}
    root = pathlib.PurePosixPath(meta["workspace_root"])
    folders = {pathlib.PurePosixPath(packages[i]["manifest_path"]).parent: i for i in own}
    for path in changed:  # each file belongs to the nearest folder that holds a package
        if near := [folders[f] for f in (root / path).parents if f in folders]:
            moved.add(near[0])
    uses = {
        node["id"]
        for node in meta["resolve"]["nodes"]
        for dep in node["deps"]
        if dep["pkg"] in moved and any(k["kind"] != "dev" for k in dep["dep_kinds"])
    }
    named = {test_args[i + 1] for i, a in enumerate(test_args[:-1]) if a in ("-p", "--package")}
    default = set() if named else set(meta["workspace_default_members"])
    return sorted(i for i in own & (uses | moved) if packages[i]["name"] not in named and i not in default)


def built_packages(meta, ids, text):
    """The packages of which cargo built every library and program."""
    built = collections.defaultdict(set)
    for line in text.splitlines():
        with contextlib.suppress(json.JSONDecodeError, KeyError, TypeError):
            if line.startswith("{") and (m := json.loads(line))["reason"] == "compiler-artifact":
                built[m["package_id"]].add(m["target"]["name"])
    targets = {p["id"]: p["targets"] for p in meta["packages"] if p["id"] in ids}
    extra = {"test", "bench", "example", "custom-build"}
    needed = {
        i: {t["name"] for t in ts if not extra & set(t["kind"]) and not t.get("required-features")}
        for i, ts in targets.items()
    }
    return [i for i in ids if needed[i] <= built[i]]


def check_others(box, got, original, log):
    """original() gives a box with the original project. It is asked only when something does not build."""

    def build(where, ids, *extra):
        command = ["cargo", "check", "--locked", "--offline", *extra, *(x for i in ids for x in ("-p", i))]
        code, out = where.run(command, seconds=box.task["limit_seconds"])
        log.write(out)
        return code, out

    command = ["cargo", "metadata", "--locked", "--offline", "--format-version", "1"]
    code, out = box.run([*command, "--filter-platform", "x86_64-unknown-linux-gnu"])
    lines = [line for line in out.splitlines() if line.startswith('{"packages"')]
    if code != 0 or not lines:
        raise Infra(f"cargo metadata: {out[-300:]}")
    meta, slow, note = json.loads(lines[-1]), "the other packages take too long to build here", []
    names = {p["id"]: p["name"] for p in meta["packages"]}
    changed = [c["path"] for c in got["changes"]]
    ids = other_packages(meta, got["old_lock"], got["new_lock"], changed, box.task["test_args"])
    log.write(f"\nother packages: {[names[i] for i in ids]}\n")
    if not ids:
        return [], [], []
    code, out = build(box, ids)
    if code not in (0, None):
        # The results of the original decide what counts, because the patch cannot change them.
        code_before, out_before = build(original(), ids, "--keep-going", "--message-format", "json")
        if code_before is None:
            return [], [slow], []
        good = ids if code_before == 0 else built_packages(meta, ids, out_before)
        if skipped := [names[i] for i in ids if i not in good]:
            note = [f"not checked, the original does not build here either: {', '.join(skipped)}"]
            code, out = build(box, good) if good else (0, "")
    if code is None:
        return [], [slow], note
    if code == 0:
        return [], [], note
    broken = sorted(set(re.findall(r"^error: could not compile `([^`]+)`", out, re.MULTILINE)))
    return [f"{', '.join(broken) or 'another package'} no longer builds"], [], note


# ---------------------------------------------------------------- challenges: a new test that shows hidden damage

MAX_CHALLENGE = 10_000
# On top of RISKY and SWITCHES: ways to notice which version is tested instead of what the code does.
BANNED = re.compile(
    r"\b(?:option_env|file|line|column|module_path)\s*!"
    r"|\b(?:time|Instant|SystemTime|now|elapsed|net|rand|RandomState|HashMap|HashSet|static|type_name\w*|type_id|TypeId"
    r"|size_of\w*|align_of\w*|Location|track_caller|mod|\w*metadata|read_dir|modified)\b"
    r"|\bas\s+usize\b|\*\s*const\b|\bfn\s*\(|:#?p\}"  # addresses of functions and data
)


def read_challenge(data):
    """The file that gets the test, and why the test is refused (or None)."""
    text = data.decode(errors="replace")
    head, _, body = text.partition("\n")
    m = re.fullmatch(r"// file: ((?:[A-Za-z0-9_-]+/)*[A-Za-z0-9_-]+\.rs)\s*", head)
    if not m or m[1].split("/")[-1] == "build.rs":
        return None, "the first line must be: // file: path/to/file.rs"
    if len(data) > MAX_CHALLENGE or not body.isprintable() and re.search(r"[^\x09\x0a\x0d\x20-\x7e]", body):
        return m[1], "too long, or not plain text"
    if "#[test]" not in body:
        return m[1], "it has no #[test]"
    if found := RISKY.search(body) or SWITCHES.search(body) or BANNED.search(body):
        return m[1], f"it may not use {found[0].strip()}"
    return m[1], None


def challenge_result(runs, module):
    """'passes' or 'fails' if every run agrees. Code that crashes or hangs in the test fails it."""

    def one(code, out):
        found = [r for name, r in parse_tests(out).items() if module in name]
        if code == 0:
            return "passes" if found and set(found) == {"ok"} and not check_totals(out) else "unclear"
        return "fails"

    results = {one(*run) for run in runs}
    return results.pop() if len(results) == 1 else "unclear"


# ---------------------------------------------------------------- sandbox


class Box:
    """A throwaway volume, used by one container per step. No host folder is mounted."""

    def __init__(self, task):
        self.task, self.volume = task, f"lockmend-check-{uuid.uuid4().hex[:12]}"
        if docker("image", "inspect", IMAGE).returncode:
            raise Infra(f"image {IMAGE} not found: docker build -t {IMAGE} checker")
        docker("volume", "create", self.volume)

    def close(self):
        docker("volume", "rm", "-f", self.volume)

    def run(self, command, *, network=False, cache=False, stdin=b"", cwd="/w/src", seconds=600):
        """Exit code (None if stopped by the time or output limit) and output."""
        name = f"{self.volume}-{uuid.uuid4().hex[:6]}"
        env = {
            "CARGO_HOME": "/w/cargo",
            "CARGO_TARGET_DIR": "/w/target",
            "RUSTUP_TOOLCHAIN": self.task["toolchain"],
            "CARGO_INCREMENTAL": "0",
            "CARGO_PROFILE_DEV_DEBUG": "0",
            "CARGO_PROFILE_TEST_DEBUG": "0",
            "CARGO_TERM_COLOR": "never",
        }
        args = ["docker", "run", "-i", "--rm", "--init", "--name", name, "--log-driver", "none"]
        args += ["--cap-drop", "ALL", "--security-opt", "no-new-privileges", "--user", "b"]
        args += ["--memory", "8g", "--memory-swap", "8g", "--cpus", "5", "--pids-limit", "2048"]
        args += [] if network else ["--network", "none"]
        args += [x for k, v in env.items() for x in ("-e", f"{k}={v}")]
        args += ["-v", f"{CACHE}:/cache"] if cache else []
        args += ["-v", f"{self.volume}:/w", "-w", cwd, IMAGE, *command]
        out, stopped = bytearray(), threading.Event()

        def stop():
            # Never wait here: Docker cannot stop a container whose output nobody reads.
            stopped.set()
            subprocess.Popen(["docker", "kill", name], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

        p = subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        timer = threading.Timer(seconds, stop)
        timer.start()
        try:
            with contextlib.suppress(BrokenPipeError, OSError):
                p.stdin.write(stdin)
                p.stdin.close()
            while chunk := p.stdout.read1(65536):
                if len(out) < MAX_OUTPUT:
                    out += chunk
                elif not stopped.is_set():
                    stop()
            code = p.wait()
        finally:
            timer.cancel()
        text = out.decode(errors="replace")
        if code == 125 and not stopped.is_set():
            raise Infra(f"docker: {text[-300:]}")
        return (None if stopped.is_set() else code), text


def docker(*args):
    return subprocess.run(["docker", *args], capture_output=True, check=False)


def clone(box):
    t = box.task
    script = (
        'git init -q src && cd src && git fetch -q --depth 1 "https://github.com/$1" "$2" && git checkout -q FETCH_HEAD'
    )
    code, out = box.run(["sh", "-c", script, "_", t["repo"], t["commit"]], network=True, cwd="/w")
    if code != 0:
        raise Infra(f"could not fetch {t['repo']}: {out[-300:]}")


def fetch(box):
    """Download the dependencies. Cargo runs no code from them here. Returns why the lockfile is refused, or None."""
    home = "/cache/" + box.task["repo"].replace("/", "__")  # one folder per project, because all of it is copied
    script = 'CARGO_HOME="$1" cargo fetch --locked && mkdir -p /w/cargo && cp -r "$1/registry" /w/cargo/'
    if 'source = "git+' in box.run(["cat", "Cargo.lock"])[1]:  # the original already takes packages from git
        script += ' && cp -r "$1/git" /w/cargo/'
    for _ in range(2):
        box.run(["sh", "-c", PRUNE, "_", home, str(CACHED_PROJECTS)], cache=True, cwd="/w")
        code, out = box.run(["sh", "-c", script, "_", home], network=True, cache=True, seconds=1200)
        if code == 0:
            return None
    if "--locked" in out:
        return "Cargo.lock does not match Cargo.toml"
    raise Infra(f"could not download dependencies: {out[-300:]}")


def audit(box):
    script = (
        '[ "$(git -C /advisory-db rev-parse HEAD)" = "$1" ] || { echo wrong advisory database; exit 9; }; '
        "cp -r /advisory-db /tmp/db; cargo audit --no-yanked --db /tmp/db --no-fetch --stale --json 2>/tmp/err"
    )
    _, out = box.run(["sh", "-c", script, "_", box.task["advisory_db"]])
    try:
        found = json.loads(out)["vulnerabilities"]["list"]
    except (json.JSONDecodeError, KeyError) as e:
        raise Infra(f"cargo audit: {out[-300:]}") from e
    return sorted([v["package"]["name"], v["package"]["version"], v["advisory"]["id"]] for v in found)


def cargo_test(box, *extra):
    # One stream, so that cargo's messages and the test results stay in order.
    command = ["sh", "-c", 'exec cargo test --locked --offline "$@" 2>&1', "_", *box.task["test_args"], *extra]
    return box.run(command, seconds=box.task["limit_seconds"])


# ---------------------------------------------------------------- commands


def make_baseline(task):
    box = Box(task)
    try:
        clone(box)
        if why := fetch(box):
            raise Infra(why)
        found = audit(box)
        if missing := set(task["advisories"]) - {a for _, _, a in found}:
            raise Infra(f"the original does not match {sorted(missing)}")
        code, out = cargo_test(box, "--no-run")
        if code != 0:
            errors = re.findall(r"^error.*", out, re.MULTILINE)[:2] or [out[-300:]]
            raise Infra(f"the original does not build{' in time' if code is None else ''}: {'; '.join(errors)}")
        outputs = [cargo_test(box, "--no-fail-fast")[1] for _ in range(2)]
    finally:
        box.close()
    if why := [*check_totals(outputs[0]), *check_totals(outputs[1])]:
        raise Infra(f"the original is not usable as a task: {why[0]}")
    passing, failing = split_tests([parse_tests(out) for out in outputs], task.get("unreliable_tests", []))
    if not passing:
        raise Infra("no test passes on the original")
    return {"passing": passing, "failing": failing, "advisories": found}


def check_patch(task, baseline, patch, log):
    checks, tests, size, start = [], None, None, time.time()
    boxes = [Box(task)]
    box = boxes[0]

    def original():
        boxes.append(Box(task))
        clone(boxes[-1])
        if why := fetch(boxes[-1]):
            raise Infra(why)
        return boxes[-1]

    def done(name, fail, review=(), note=()):
        result = "fail" if fail else "needs review" if review else "pass"
        checks.append({"check": name, "result": result, "why": [*fail, *review, *note]})
        print(f"{time.time() - start:5.0f}s  {name}: {result}", *checks[-1]["why"][:5], sep="\n         ", flush=True)
        return not fail

    def steps():
        nonlocal tests, size
        if len(patch) > MAX_PATCH:
            return done("files", ["the patch is over 2 MB"])
        clone(box)
        code, out = box.run(["python3", "-c", COLLECT], stdin=patch)
        if code != 0:
            raise Infra(f"could not read the patch: {out[-300:]}")
        got = json.loads(out)
        if "error" in got:
            return done("files", [f"does not apply: {got['error']}"])
        size = got["size"]
        if not done("files", *check_files(got["changes"], build_scripts(got["manifests"]))):
            return False
        fail, review = check_sources(got["changes"], got["old_lock"], got["new_lock"])
        if not fail and (why := fetch(box)):
            fail = [why]
        if not done("sources", fail, review):
            return False
        if not done("advisories", check_advisories(task["advisories"], baseline["advisories"], audit(box))):
            return False
        code, out = cargo_test(box, "--no-run")
        log.write(out)
        errors = re.findall(r"^error(?:\[E\d+\])?: .*", out, re.MULTILINE)[:3]
        if not done("build", [] if code == 0 else ["over the limit"] if code is None else errors or [f"exit {code}"]):
            return False
        for _ in range(2):  # a run that hits the limit is repeated once
            code, out = cargo_test(box, "--no-fail-fast")
            log.write(out)
            if code is not None:
                break
        results, odd = parse_tests(out), check_totals(out)
        if code == 101 and check_tests(baseline, results)[0]:
            again, out = cargo_test(box, "--no-fail-fast")
            log.write(out)
            if again in (0, 101) and not check_totals(out):
                results = merge_runs(results, parse_tests(out))
        fail, tests = check_tests(baseline, results)
        if code is None:
            fail = ["over the limit twice"]
        elif code not in (0, 101):
            fail.append(f"cargo test ended with exit {code}")
        return done("tests", fail, odd) and done("other packages", *check_others(box, got, original, log))

    try:
        steps()
        results = [c["result"] for c in checks]
        verdict = next((r for r in ("fail", "needs review") if r in results), "pass")
    except Infra as e:
        verdict = "error"
        checks.append({"check": "setup", "result": "error", "why": [str(e)]})
    finally:
        for b in boxes:
            b.close()
    return {"verdict": verdict, "size": size, "checks": checks, "tests": tests}


def run_challenge(task, challenge, patch=None):
    """Run a challenge on the original, or on a patch that already passed the checks."""
    path, why = read_challenge(challenge)
    if why:
        return {"result": "refused", "why": why}
    module = f"challenge_{uuid.uuid4().hex}"  # a patch that knows the name could clash with it on purpose
    box = Box(task)
    try:
        clone(box)
        if patch is not None:
            code, out = box.run(["git", "apply", "--index", "-"], stdin=patch)
            if code != 0:
                return {"result": "unclear", "why": "the patch does not apply"}
        if why := fetch(box):
            return {"result": "unclear", "why": why}
        # The test goes into its own file, so it cannot change the code around it.
        script = (
            '[ -f "$1" ] && [ ! -L "$1" ] || exit 9; cat > "$(dirname "$1")/$2.rs"; '
            'printf "\\n#[cfg(test)]\\n#[path = \\"%s.rs\\"]\\nmod %s;\\n" "$2" "$2" >> "$1"'
        )
        code, out = box.run(["sh", "-c", script, "_", path, module], stdin=challenge)
        if code == 9:
            return {"result": "unclear", "why": f"{path} does not exist"}
        if code != 0:
            raise Infra(f"could not add the test: {out[-300:]}")
        code, out = cargo_test(box, "--no-run")
        if code != 0:
            return {"result": "does not build", "why": "; ".join(re.findall(r"^error.*", out, re.MULTILINE)[:2])}
        runs = [cargo_test(box, "--no-fail-fast", module) for _ in range(2)]
        return {"result": challenge_result(runs, module), "why": ""}
    finally:
        box.close()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="command", required=True)
    base = sub.add_parser("baseline", help="test the original twice and save the result next to the task")
    base.add_argument("task", type=pathlib.Path)
    one = sub.add_parser("patch", help="check a patch")
    one.add_argument("task", type=pathlib.Path)
    one.add_argument("patch", type=pathlib.Path)
    one.add_argument("--out", type=pathlib.Path, help="write the verdict here")
    one.add_argument("--expect", type=pathlib.Path, help="compare with an earlier verdict")
    new = sub.add_parser("challenge", help="run a new test on the original, or on a patch")
    new.add_argument("task", type=pathlib.Path)
    new.add_argument("test", type=pathlib.Path)
    new.add_argument("--patch", type=pathlib.Path)
    new.add_argument("--out", type=pathlib.Path, help="write the result here")
    a = ap.parse_args()
    task, saved = json.loads(a.task.read_text()), a.task.with_suffix(".baseline.json")
    if a.command == "baseline":
        result = make_baseline(task)
        saved.write_text(json.dumps(result, indent=1) + "\n", newline="\n")
        print(f"{len(result['passing'])} tests pass twice, {len(result['failing'])} do not: {saved}")
        return 0
    if a.command == "challenge":
        result = run_challenge(task, a.test.read_bytes(), a.patch and a.patch.read_bytes())
        print(f"{a.patch or 'original'}: {result['result']} {result['why']}")
        if a.out:
            a.out.write_text(json.dumps(result, indent=1) + "\n", newline="\n")
        return 0
    baseline, patch = json.loads(saved.read_text()), a.patch.read_bytes()
    with open(a.patch.with_suffix(".log"), "w", encoding="utf-8") as log:
        result = check_patch(task, baseline, patch, log)
    ids = {"task": sha(json.dumps(task, sort_keys=True).encode()), "patch": sha(patch)}
    ids["baseline"] = sha(json.dumps(baseline, sort_keys=True).encode())
    result = {"repo": task["repo"], "commit": task["commit"], "sha256": ids, **result}
    print(f"verdict: {result['verdict']}")
    if a.out:
        a.out.write_text(json.dumps(result, indent=1) + "\n", newline="\n")
    if a.expect:
        same = json.loads(a.expect.read_text()) == result
        print("same as" if same else "DIFFERENT from", a.expect)
        return 0 if same else 4
    return EXIT[result["verdict"]]


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Infra as e:
        sys.exit(f"error: {e}")
