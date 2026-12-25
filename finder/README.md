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

## Limits

- **A saved task may still be impossible, or easy for a person.** Nobody has solved the eight tasks yet. "Does not resolve" means that the newest versions conflict; a slightly older fixed version may work.
- "Held back" can be wrong when a newer major version of the other package would solve it.
- Most dropped projects need a system library or files that our container does not have. That says nothing about the project itself.
- This run was not one clean pass. We made the automatic upgrade stronger halfway and repeated it on the projects that had become tasks, not on the 18 unusable ones.

Tests: `uvx pytest finder`
