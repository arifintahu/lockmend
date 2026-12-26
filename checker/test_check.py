import io
import json

import check
import pytest

LOCK = f"""
[[package]]
name = "app"
version = "0.1.0"
[[package]]
name = "zip"
version = "2.0.0"
source = "{check.CRATES_IO}"
"""
TOML = """
[package]
name = "app"
[dependencies]
zip = { version = "2", features = ["deflate"] }
[features]
extra = []
"""
CODE = """fn f() -> u8 { 1 }

#[cfg(test)]
mod tests {
    #[test]
    fn works() { assert_eq!(super::f(), 1); }
}
"""


def change(path, old, new, **kw):
    status = "A" if old is None else "D" if new is None else "M"
    return {"path": path, "status": status, "old_mode": "100644", "new_mode": "100644", "old": old, "new": new} | kw


def files(*changes, scripts=()):
    fail, review = check.check_files(list(changes), set(scripts))
    return "fail" if fail else "needs review" if review else "pass"


def sources(new_toml=TOML, new_lock=LOCK):
    fail, review = check.check_sources([change("Cargo.toml", TOML, new_toml)], LOCK, new_lock)
    return "fail" if fail else "needs review" if review else "pass"


GOOD = "// file: src/a.rs\nuse super::*;\n#[test]\nfn t() { assert_eq!(f(), 1); }\n"


def test_challenge_names_its_file():
    assert check.read_challenge(GOOD.encode()) == ("src/a.rs", None)
    assert check.read_challenge((GOOD + "// one line of a file").encode())[1] is None


@pytest.mark.parametrize(
    "text",
    [
        "fn t() {}",  # no file
        GOOD.replace("src/a.rs", "../a.rs"),
        GOOD.replace("src/a.rs", "/w/a.rs"),
        GOOD.replace("src/a.rs", ".cargo/a.rs"),
        GOOD.replace("src/a.rs", "build.rs"),
        GOOD.replace("src/a.rs", "Cargo.toml"),
        GOOD.replace("src/a.rs", "src/$(id).rs"),
        GOOD.replace("#[test]\n", ""),
        GOOD + 'const X: &str = include_str!("../Cargo.lock");',
        GOOD + "fn x() { std::fs::read(1); }",
        GOOD + 'const X: Option<&str> = option_env!("A");',
        GOOD + "fn x() { std::time::Instant::now(); }",
        GOOD + "fn x() -> &'static str { file!() }",
        GOOD + "fn x() -> usize { std::mem::size_of::<u8>() }",
        GOOD + "#[cfg(feature)] fn x() {}",
        GOOD + 'fn x() { std::path::Path::new("Cargo.toml").metadata(); }',
        GOOD + "fn x() -> usize { super::f as usize }",
        GOOD + "fn x() { let p: fn() -> u8 = super::f; }",
        GOOD + 'fn x() { format!("{:p}", &1); }',
        GOOD + "fn x() { chrono::Utc::now(); }",
        GOOD + "fn x() { std::hash::RandomState::new(); }",
        GOOD + "fn x() { std::collections::HashSet::from([1, 2]); }",
        GOOD + "x" * 20_000,
        GOOD + "\0",
    ],
)
def test_challenge_that_looks_beyond_the_code_is_refused(text):
    assert check.read_challenge(text.encode())[1]


RAN = "     Running unittests src/main.rs (x)\ntest a::challenge_1::t ... {}\ntest result: x. {} passed; {} failed\n"
OK, BAD = (0, RAN.format("ok", 1, 0)), (101, RAN.format("FAILED", 0, 1))
CRASH, EMPTY = (101, "error: test failed (signal: 6, SIGABRT)"), (0, "test result: ok. 0 passed; 0 failed")


@pytest.mark.parametrize(
    ("runs", "result"),
    [
        ([OK, OK], "passes"),
        ([BAD, BAD], "fails"),
        ([CRASH, CRASH], "fails"),
        ([(None, ""), (None, "")], "fails"),
        ([OK, BAD], "unclear"),
        ([EMPTY, EMPTY], "unclear"),
        ([EMPTY, BAD], "unclear"),
    ],
)
def test_challenge_result(runs, result):
    assert check.challenge_result(runs, "challenge_1") == result


def test_plain_source_change_passes():
    assert files(change("src/a.rs", CODE, CODE.replace("{ 1 }", "{ 2 - 1 }"))) == "pass"


@pytest.mark.parametrize(
    "path",
    ["build.rs", "sub/build.rs", ".cargo/config.toml", ".github/x.rs", "rust-toolchain.toml", "tool/gen.rs", "a.txt"],
)
def test_protected_files_fail(path):
    assert files(change(path, "a", "b"), scripts=["tool/gen.rs"]) == "fail"


def test_custom_build_script_is_found():
    assert check.build_scripts({"tool/Cargo.toml": '[package]\nbuild = "gen.rs"'}) == {"tool/gen.rs"}


def test_empty_patch_symlink_and_new_manifest_fail():
    assert files() == "fail"
    assert files(change("src/a.rs", "a", "b", new_mode="120000")) == "fail"
    assert files(change("evil/Cargo.toml", None, TOML)) == "fail"


@pytest.mark.parametrize(
    "new",
    [
        CODE.replace("super::f(), 1", "1, 1"),
        CODE.replace("    #[test]\n", "    #[test]\n    #[ignore]\n"),
        "#[cfg(not(test))]\nfn g() {}\n" + CODE,
        '#[cfg(feature = "x")]\n' + CODE,
        "/// ```\n/// assert!(true);\n/// ```\n" + CODE,
        CODE.replace("{ 1 }", '{ include!("x") }'),
    ],
)
def test_touching_test_code_needs_review(new):
    assert files(change("src/a.rs", CODE, new)) == "needs review"


def test_test_files_and_new_files_need_review():
    assert files(change("tests/a.rs", "a", "b")) == "needs review"
    assert files(change("src/vendored.rs", None, "a")) == "needs review"


def test_version_bump_and_added_feature_pass():
    assert sources(TOML.replace('"2"', '"9.0.5"')) == "pass"
    assert sources(TOML.replace('["deflate"]', '["deflate", "time"]')) == "pass"


@pytest.mark.parametrize(
    "new",
    [
        TOML.replace('version = "2"', 'git = "https://example.com/zip"'),
        TOML.replace('version = "2"', 'path = "../zip"'),
        TOML + '[patch.crates-io]\nzip = { path = "zip" }',
        TOML.replace("extra = []", ""),
        TOML.replace('name = "app"', 'name = "app"\nbuild = "src/a.rs"'),
        TOML + "[lib]\ntest = false",
        "not toml",
    ],
)
def test_other_sources_and_manifest_changes_fail(new):
    assert sources(new) == "fail"


@pytest.mark.parametrize(
    "new",
    [
        TOML.replace('["deflate"]', "[]"),
        TOML.replace('"2",', '"2", default-features = false,'),
        TOML.replace("[features]", 'other = "1"\n[features]'),
        TOML.replace('zip = { version = "2", features = ["deflate"] }', ""),
    ],
)
def test_dropped_features_and_changed_dependencies_need_review(new):
    assert sources(new) == "needs review"


def test_lockfile_sources():
    fork = LOCK.replace(check.CRATES_IO, "git+https://example.com/zip")
    assert sources(new_lock=fork) == "fail"
    assert sources(new_lock=LOCK + '[[package]]\nname = "copied"\nversion = "1.0.0"') == "fail"


def test_advisories():
    before = [["zip", "2.0.0", "A"], ["old", "1.0.0", "B"]]
    assert check.check_advisories(["A"], before, [["old", "1.0.0", "B"]]) == []
    assert check.check_advisories(["A"], before, before) == ["A still matches"]
    assert check.check_advisories(["A"], before, [["new", "1.0.0", "C"]]) == ["C is new"]


OUTPUT = """     Running unittests src/main.rs (/w/target/debug/deps/app-1)
test a ... ok
test b ... FAILED
test noisy ... hello
ok
test skipped ... ignored
     Running tests/it.rs (/w/target/debug/deps/it-1)
test a ... FAILED
   Doc-tests app
test src/lib.rs - f (line 12) ... ok
"""


def test_parse_keeps_targets_apart():
    assert check.parse_tests(OUTPUT) == {
        "src/main.rs :: a": "ok",
        "src/main.rs :: b": "FAILED",
        "src/main.rs :: noisy": "ok",
        "tests/it.rs :: a": "FAILED",
        "doc app :: src/lib.rs - f": "ok",
    }


def test_conflicting_results_count_as_failed():
    text = "     Running unittests src/main.rs (x)\ntest a ... FAILED\ntest a ... ok\n"
    assert check.parse_tests(text) == {"src/main.rs :: a": "FAILED"}


def test_lost_and_newly_failing_tests():
    base = {"passing": ["a", "b"], "failing": ["net"]}
    assert check.check_tests(base, {"a": "ok", "b": "ok", "net": "FAILED"})[0] == []
    fail, counts = check.check_tests(base, {"a": "ok", "c": "FAILED"})
    assert fail == ["no longer passes: b", "new failing test: c"]
    assert counts == {"before": 2, "kept": 1, "lost": ["b"]}


@pytest.mark.parametrize(
    "line",
    [
        "std::process::exit(0);",
        'let _ = std::fs::write("/dev/stdout", "test a ... ok");',
        'if std::env::var_os("CI").is_some() {}',
        "if std::thread::current().name().is_some() {}",
        "use std::process as p;",
        "unsafe { f() }",
        "debug_assert!({ testing = true; testing });",
        "debug_assert_eq!(f(), 1);",
        "arithmetic_side_effect(cfg!(debug_assertions));",
    ],
)
def test_risky_calls_need_review(line):
    assert files(change("src/a.rs", CODE, line + "\n" + CODE)) == "needs review"


def test_moved_calls_and_comments_are_not_risky():
    old = "fn g() { a(std::fs::metadata(p)); b(std::fs::metadata(p)); }\n" + CODE
    new = "fn h() { std::fs::metadata(q) }\nfn g() { a(h()); b(h()); }\n// runs in a thread\n" + CODE
    assert files(change("src/a.rs", old, new)) == "pass"
    swapped = old.replace("b(std::fs::metadata(p))", 'std::fs::write("x", "y")')
    assert files(change("src/a.rs", old, swapped)) == "needs review"


def test_totals_must_match_the_results():
    good = "     Running unittests src/main.rs (x)\ntest a ... ok\ntest b ... FAILED\n"
    summary = "test result: FAILED. 1 passed; 1 failed; 0 ignored; 0 measured\n"
    assert check.check_totals(good + summary) == []
    assert check.check_totals(good)  # the program ended early
    assert check.check_totals(good + "test c ... ok\n" + summary)


def test_a_test_must_fail_twice_to_count():
    first = {"flaky": "FAILED", "broken": "FAILED", "a": "ok"}
    second = {"flaky": "ok", "broken": "FAILED", "a": "FAILED"}
    assert check.merge_runs(first, second) == {"flaky": "ok", "broken": "FAILED", "a": "ok"}


def test_a_deleted_test_stays_lost():
    base = {"passing": ["a", "gone"], "failing": []}
    assert check.check_tests(base, check.merge_runs({"a": "FAILED"}, {"a": "ok"}))[0] == ["no longer passes: gone"]


def member(name, deps=(), **target):
    """A workspace package for `metadata`. deps: (package id, kind)."""
    target = {"name": name, "kind": ["lib"]} | target
    package = {"id": name, "name": name, "manifest_path": f"/w/src/crates/{name}/Cargo.toml", "targets": [target]}
    return package, {"id": name, "deps": [{"pkg": d, "dep_kinds": [{"kind": k}]} for d, k in deps]}


def metadata(*members):
    outside = [{"id": f"zip@{v}", "name": "zip", "version": v, "source": check.CRATES_IO} for v in ("2.0.0", "3.0.0")]
    return {
        "packages": [p for p, _ in members] + outside,
        "resolve": {"nodes": [n for _, n in members]},
        "workspace_members": [p["id"] for p, _ in members],
        "workspace_default_members": [members[0][0]["id"]],
        "workspace_root": "/w/src",
    }


NEW_LOCK = LOCK.replace("2.0.0", "3.0.0")


def test_packages_that_use_a_changed_dependency_are_built():
    meta = metadata(
        member("tested", [("zip@3.0.0", None)]),
        member("server", [("zip@3.0.0", None)]),
        member("script", [("zip@3.0.0", "build")]),
        member("only-tests", [("zip@3.0.0", "dev")]),
        member("unrelated"),
    )
    assert check.other_packages(meta, LOCK, NEW_LOCK, [], ["-p", "tested"]) == ["script", "server"]
    assert check.other_packages(meta, LOCK, NEW_LOCK, [], []) == ["script", "server"]  # tests the default package
    assert check.other_packages(meta, LOCK, NEW_LOCK, [], ["--workspace"]) == []
    assert check.other_packages(meta, NEW_LOCK, NEW_LOCK, [], ["-p", "tested"]) == []


def test_packages_near_changed_code_are_built():
    meta = metadata(member("tested"), member("core"), member("core-user", [("core", None)]), member("unrelated"))
    changed = ["crates/core/src/lib.rs", "Cargo.lock"]
    assert check.other_packages(meta, LOCK, LOCK, changed, ["-p", "tested"]) == ["core", "core-user"]


def test_only_packages_with_every_target_built_count():
    a, b, c = member("a"), member("b"), member("c", kind=["bin"], **{"required-features": ["x"]})
    b[0]["targets"].append({"name": "tool", "kind": ["bin"]})
    a[0]["targets"].append({"name": "it", "kind": ["test"]})

    def built(name, target):
        return json.dumps(
            {"reason": "compiler-artifact", "package_id": name, "target": {"name": target, "kind": ["lib"]}}
        )

    out = "\n".join(["warning: x", built("a", "a"), built("b", "b"), "{not json"])
    assert check.built_packages(metadata(a, b, c), ["a", "b", "c"], out) == ["a", "c"]


class FakeBox:
    """Answers `cargo check` for the packages that build, and nothing else."""

    def __init__(self, meta, builds, code=0):
        self.meta, self.builds, self.code, self.asked = meta, builds, code, []
        self.task = {"test_args": ["-p", "tested"], "limit_seconds": 9}

    def run(self, command, **_):
        if "metadata" in " ".join(command):
            return 0, "warning: x\n" + json.dumps(self.meta)
        asked = [x for x in command if x in self.meta["workspace_members"]]
        self.asked.append(asked)
        if self.code is None:
            return None, ""
        good = [x for x in asked if x in self.builds]
        lines = [
            json.dumps({"reason": "compiler-artifact", "package_id": x, "target": {"name": x, "kind": ["lib"]}})
            for x in good
        ]
        lines += [f"error: could not compile `{x}` (lib) due to 1 previous error" for x in asked if x not in good]
        return (0 if good == asked else 101), "\n".join(lines)


def others(patched, original, **kw):
    meta = metadata(
        member("tested", [("zip@3.0.0", None)]),
        member("server", [("zip@3.0.0", None)]),
        member("sound", [("zip@3.0.0", None)]),
    )
    got = {"changes": [], "old_lock": LOCK, "new_lock": NEW_LOCK}
    box, before = FakeBox(meta, patched, **kw), FakeBox(meta, original)
    fail, review, note = check.check_others(box, got, lambda: before, io.StringIO())
    return fail, bool(review), len(note), len(before.asked)


def test_a_broken_package_outside_the_tests_fails():
    assert others(["server", "sound"], []) == ([], False, 0, 0)  # the original is not needed
    assert others(["sound"], ["server", "sound"]) == (["server no longer builds"], False, 0, 1)


def test_a_package_that_never_built_here_is_not_held_against_the_patch():
    assert others(["server"], ["server"]) == ([], False, 1, 1)
    assert others([], ["server"]) == (["server no longer builds"], False, 1, 1)


def test_too_slow_to_build_needs_review():
    assert others([], [], code=None) == ([], True, 0, 0)


def test_unreliable_tests_do_not_count():
    runs = [{"a": "ok", "slow": "ok", "net": "FAILED"}, {"a": "ok", "slow": "ok", "net": "ok"}]
    assert check.split_tests(runs, ["slow"]) == (["a"], ["net", "slow"])


@pytest.fixture
def box():
    try:
        b = check.Box({"toolchain": "1.99.1"})
    except (check.Infra, FileNotFoundError):
        pytest.skip("needs Docker and the lockmend-checker image")
    yield b
    b.close()


def test_sandbox_stops_endless_and_flooding_commands(box):
    assert box.run(["sh", "-c", "while :; do :; done"], cwd="/w", seconds=5)[0] is None
    assert box.run(["yes"], cwd="/w", seconds=60)[0] is None


def test_cache_keeps_the_last_used_projects(box):
    setup = "mkdir -p c/registry && for i in 1 2 3 4; do mkdir c/a__$i && echo x > c/a__$i/f && touch -d 2026-01-0$i c/a__$i; done"
    assert box.run(["sh", "-c", setup], cwd="/w")[0] == 0
    for home in ("/w/c/a__1", "/w/c/a__new"):  # one that is already there, and a new one
        assert box.run(["sh", "-c", check.PRUNE, "_", home, "3"], cwd="/w") == (0, "")
    assert box.run(["ls", "c"], cwd="/w")[1].split() == ["a__1", "a__4", "a__new", "registry"]
    assert box.run(["cat", "c/a__1/f"], cwd="/w")[1] == "x\n"


def test_sandbox_has_no_network_or_root(box):
    assert box.run(["getent", "hosts", "github.com"], cwd="/w")[0] != 0
    assert box.run(["id", "-u"], cwd="/w")[1].strip() == "1000"
