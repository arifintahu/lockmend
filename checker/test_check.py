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


def test_sandbox_has_no_network_or_root(box):
    assert box.run(["getent", "hosts", "github.com"], cwd="/w")[0] != 0
    assert box.run(["id", "-u"], cwd="/w")[1].strip() == "1000"
