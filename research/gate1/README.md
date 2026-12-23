# Gate 1 test, 23 Dec 2026

Question: how many known vulnerabilities remain after `cargo update`?

| File | What it holds |
|---|---|
| `before-after.csv` | Findings per project before and after `cargo update` (108 projects) |
| `leftovers.csv` | The 410 findings left, with the fixed version. `direct` means the project depends on the package itself, `upstream` means it sits behind another package |
| `repos.txt` | The 300 repositories considered: name, branch, size in KB, stars |
| `history-repos.txt` | The 48 projects in the history sample |
| `direct-leftovers.txt` | The 27 projects used for the stronger baseline |
| `up.sh`, `shard.sh` | Update each project, then audit the result |
| `hist.sh`, `hshard.sh` | Collect and audit monthly lockfiles |
| `res.sh` | Stronger baseline: `cargo upgrade --incompatible`, resolve only |
| `an.py`, `par.py` | Produce the summary numbers |

The scripts are a record of what ran. They have fixed `/tmp` paths and need the RustSec database, `cargo-audit` 0.23.0 and `cargo-edit` 0.13.14, so adapt them before reuse.

RustSec database commit: `29d9e4e844651b31bd6068413007e75158cdb6e4` (22 Dec 2026).

## Correction, 23 Dec 2026
`recheck/` compares the leftovers with each project's original lockfile. One of the 410 was not there before: `cargo update` downgraded PyO3's `time` to a vulnerable version. Without it, 66 of 108 projects and 409 findings remain, 367 with a fix (155 direct, 212 upstream). The CSV files here are unchanged.

## Limits
- A finding is a version match in `Cargo.lock`, not proof that the project can be attacked.
- The 108 are the projects where the update finished, not a random sample.
- No project was compiled or tested.
