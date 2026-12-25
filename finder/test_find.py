import find
import pytest


@pytest.mark.parametrize(
    ("version", "fixed_in", "expected"),
    [
        ("2.4.2", ">=9.0.0", True),
        ("9.0.0", ">=9.0.5", False),
        ("0.4.8", ">=0.5.0", True),
        ("0.4.8", ">=0.4.9", False),
        ("0.4.8", ">=0.4.9, <0.5.0 or >=0.5.2", False),
        ("0.0.3", ">=0.0.4", True),
        ("1.3.0", "none", False),
        ("2.0.0-rc.1", ">=2.0.1", False),
        ("3.1.0", ">=2.9.9, <3.0.0 or >=4.0.0", True),
        ("1.2.3", "^1.2.4", False),
    ],
)
def test_needs_new_series(version, fixed_in, expected):
    assert find.needs_new_series(version, fixed_in) is expected


def finding(repo, package="zip", dependency="direct", fixed_in=">=9.0.0"):
    return {"repo": repo, "package": package, "version": "2.0.0", "fixed_in": fixed_in, "dependency": dependency}


def test_candidates():
    findings = [
        finding("a/a"),
        finding("a/a", "rsa"),
        finding("a/a", "easy", fixed_in=">=2.0.1"),
        finding("b/b", dependency="upstream"),
        finding("c/c"),
    ]
    projects = [{"repo": r, "commit": r[0] * 40} for r in ("a/a", "b/b", "c/c")]
    assert find.candidates(findings, projects, {"c/c"}) == {"a/a": ("a" * 40, ["rsa", "zip"])}


def test_holders():
    lock = """
[[package]]
name = "app"
version = "0.1.0"
dependencies = ["zip 2.0.0", "serde"]
[[package]]
name = "helper"
version = "0.1.0"
dependencies = ["serde", "zipper"]
[[package]]
name = "other"
version = "1.0.0"
source = "registry+https://github.com/rust-lang/crates.io-index"
dependencies = ["zip 2.0.0"]
"""
    assert find.holders(lock, {"zip"}) == ["app"]


def test_keepers():
    lock = """
[[package]]
name = "app"
version = "0.1.0"
dependencies = ["zip 2.0.0"]
[[package]]
name = "old"
version = "1.0.0"
source = "registry+x"
dependencies = ["zip 2.0.0"]
[[package]]
name = "new"
version = "1.0.0"
source = "registry+x"
dependencies = ["zip 9.0.5"]
[[package]]
name = "zip"
version = "2.0.0"
source = "registry+x"
[[package]]
name = "zip"
version = "9.0.5"
source = "registry+x"
"""
    assert find.keepers(lock, {("zip", "2.0.0")}) == ["old@1.0.0"]
    assert find.keepers(lock, set()) == []
    assert find.keepers(lock, {("zip", "2.0.0")}, "git") == []
    assert find.keepers(lock.replace("registry+x", "git+x"), {("zip", "2.0.0")}, "git") == ["old@1.0.0"]


def test_toolchain():
    assert find.toolchain('[toolchain]\nchannel = "1.99"') == "1.99.1"
    for other in ("", "nightly-2026-10-08", 'channel = "stable"', "1.90.0"):
        assert find.toolchain(other) == "1.100.1"


def test_tried_before_includes_tasks_and_research():
    assert {"Schniz/fnm", "storytold/wordcraft", "denoland/deno"} <= find.tried_before()
