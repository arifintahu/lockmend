import json
import subprocess
import urllib.error

import collect


def test_direct_deps_separates_project_from_upstream():
    lock = {
        "package": [
            {"name": "app", "version": "0.1.0", "dependencies": ["zip 9.0.5", "serde"]},
            {"name": "zip", "version": "9.0.5", "source": "registry", "dependencies": ["time"]},
            {"name": "zip", "version": "2.0.0", "source": "registry"},
            {"name": "serde", "version": "1.0.0", "source": "registry"},
            {"name": "time", "version": "0.3.0", "source": "registry"},
        ]
    }
    assert collect.direct_deps(lock) == {("zip", "9.0.5"), ("serde", "1.0.0")}


def test_failed_download_is_an_error_not_a_missing_lockfile(monkeypatch):
    monkeypatch.setattr(collect, "git", lambda *a, **k: "abc\trefs/heads/main\n")

    def fail(code):
        def urlopen(url, timeout):
            raise urllib.error.HTTPError(url, code, "x", {}, None)

        return urlopen

    monkeypatch.setattr(collect.urllib.request, "urlopen", fail(404))
    assert collect.fetch_lock("a/b", "main") == ("abc", "nolock", None)
    monkeypatch.setattr(collect.urllib.request, "urlopen", fail(503))
    assert collect.fetch_lock("a/b", "main") == ("abc", "error: HTTP 503", None)


def test_new_advisories_lists_only_added_files(tmp_path):
    def run(*a):
        cmd = ["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *a]
        return subprocess.run(cmd, cwd=tmp_path, check=True, capture_output=True, text=True).stdout.strip()

    def add(n):
        d = tmp_path / "crates" / "foo"
        d.mkdir(parents=True, exist_ok=True)
        text = f'```toml\n[advisory]\nid = "RUSTSEC-2026-000{n}"\npackage = "foo"\ndate = "2026-12-2{n}"\n```\n# T\n'
        (d / f"RUSTSEC-2026-000{n}.md").write_text(text)
        run("add", ".")
        run("commit", "-qm", "x")
        return run("rev-parse", "HEAD")

    run("init", "-q")
    old, new = add(1), add(2)
    assert collect.new_advisories(tmp_path, old, new) == [("RUSTSEC-2026-0002", "foo", "2026-12-22")]
    assert collect.new_advisories(tmp_path, new, new) == []

    # RustSec merges some advisories under a placeholder and assigns the real ID later.
    placeholder = tmp_path / "crates" / "foo" / "RUSTSEC-0000-0000.md"
    text = '```toml\n[advisory]\nid = "RUSTSEC-0000-0000"\npackage = "foo"\ndate = "2026-12-23"\n```\n'
    placeholder.write_text(text)
    run("add", ".")
    run("commit", "-qm", "x")
    pending = run("rev-parse", "HEAD")
    assert collect.new_advisories(tmp_path, new, pending) == []
    placeholder.unlink()
    assert collect.new_advisories(tmp_path, pending, add(3)) == [("RUSTSEC-2026-0003", "foo", "2026-12-23")]


def test_previous_commit_comes_from_the_latest_day(tmp_path):
    assert collect.previous_db_commit(tmp_path) == collect.GATE1_DB
    for day in ("2026-12-24", "2026-12-23"):
        (tmp_path / day).mkdir()
        (tmp_path / day / "run.json").write_text(json.dumps({"advisory_db": day}))
    assert collect.previous_db_commit(tmp_path) == "2026-12-24"
