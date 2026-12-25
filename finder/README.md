# Task finder

It looks for new tasks: projects where a vulnerable direct dependency needs a real patch, and that our [checker](../checker/README.md) can build and test.

```bash
uv run finder/find.py list      # candidates in the newest daily snapshot
uv run finder/find.py screen    # no builds: try the automatic upgrade on each candidate
uv run finder/find.py prove     # build and test the rest, save the ones that work in checker/tasks/
```

All project code runs only inside the checker's containers. A stopped run continues where it was. Every project that was tried is in [`results.csv`](results.csv), with the reason if it was dropped.

## How it chooses

1. From the newest [daily snapshot](../collector/README.md), it takes vulnerable direct dependencies whose fix is outside the version range that `cargo update` can reach. It skips projects from our earlier research, because their patches or failures are public.
2. It applies the strongest automatic upgrade we have: raise the vulnerable packages with `cargo upgrade`, update whatever still holds the old version, and run a full `cargo update` if that is not enough.
3. It drops a project that is **held back**: other people's packages still need the vulnerable version.
4. It builds and tests the original twice, then checks the automatic upgrade like a miner's patch. If the upgrade passes, the project is **too easy**.

## First run: 25 Dec 2026

The snapshot of 24 December has 300 projects, and 30 of them were new candidates.

| Result | Projects |
|---|---|
| Task | **8** |
| Too easy: the automatic upgrade passes every check | 1 |
| Held back by another package | 3 |
| Does not load, build or pass a test in our container | 18 |

## We solved the eight tasks

We made these fixes on 25 December. The patches are not public, because a published fix can be copied. "Exposed" is our reading of the code, not a tested attack.

| Task | What the fix changes | Verdict | Exposed? |
|---|---|---|---|
| `fff` | versions, 6 lines of code | pass | unlikely: it does not enable the HTTP clients that the advisory is about |
| `zluda` | versions only | pass | unlikely: it only writes zip files, and SQLite opens its own cache |
| `buzz` | versions, 1 file | pass | unlikely: it reads XML only from its storage and cloud services |
| `artcraft` | versions, 2 files | pass | unlikely: the attack needs a value over 4 GB |
| `check-if-email-exists` | versions, 2 files | pass | **yes**: it reads DNS replies, which an attacker can fake |
| `zed` | versions, 4 files | pass | unlikely: it opens databases on the user's own computer |
| `diem` | versions, one feature setting | needs review | unlikely: only an internal test tool uses the affected log output |
| `photocraft` | versions, 1 test file | needs review | no: only its tests use the package |

What we learned:

- **A patch can break what the tests never build.** For `zed`, a patch with only new versions passed our first checker, but its `collab` package no longer compiled. The checker now builds such packages too, and rejects that patch.
- **A verdict of `pass` is not enough.** For `check-if-email-exists`, the new library reports a server failure in a different way. A patch that only fixes the compile errors would change what the program does, and we found no test for it.
- **Our rules can block the usual fix.** For `artcraft`, it changes a saved file in a hidden folder, which the checker refuses. Our fix avoids that file, but it gives up a compile-time check of one query.

## Limits

- **A saved task may still be impossible, or easy for a person.** All eight in this run have a fix, and two of those change no code.
- **An advisory does not mean that the project is exposed.** Only one of the eight looks clearly exposed. The finder does not check this.
- **A saved task can have an unreliable test.** The finder runs the original only twice. `photocraft` has a test that sometimes fails on the original too, so we took it out by hand. A failed test now gets a second run.
- "Does not resolve" means that the newest versions conflict; a slightly older fixed version may work.
- "Held back" can be wrong when a newer major version of the other package would solve it.
- Most dropped projects need a system library or files that our container does not have. That says nothing about the project itself.
- This run was not one clean pass. We made the automatic upgrade stronger halfway and repeated it on the projects that had become tasks, not on the 18 unusable ones.

Tests: `uvx pytest finder`
