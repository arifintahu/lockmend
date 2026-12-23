# Gate 2 build check, 23 Dec 2026

Question: when the automatic upgrade fails, can a source patch fix the project and keep its original tests passing?

| File | What it holds |
|---|---|
| `projects.txt` | The 10 projects, vulnerable packages and the crates tested |
| `Dockerfile` | Rust 1.100.1 (1.99.1 for fnm), cargo-edit 0.13.14, cargo-audit 0.23.0, RustSec `29d9e4e` |
| `run.sh`, `all.sh` | Fetch with network, then build and test with none, as a non-root user with limits |
| `tests.py` | Compares results by test name |
| `patches/` | The patches tried. `craft-anything` does not resolve and `wordcraft` fails 21 tests |
| `downgrades.sh` | Finds leftovers that `cargo update` itself introduced |
| `commits.csv` | The commit tested for each project |
| `logs/` | Raw output, created by a run and not published |

`run.sh` expects the projects cloned in a Docker volume named `lockmend-src`.

## Licences
Each file in `patches/` changes another project's code and follows that project's licence: GPL-3.0 for fnm and RustScan, Apache-2.0 for the others (some are also available under MIT).

## Limits
- Only the affected crates in `projects.txt` were tested, not whole workspaces.
- The 10 have the fewest dependencies among 20 scanned projects. Three share one owner.
- Patches were written by Claude in one sitting. "Unproven" does not mean impossible.
- No passing test runs the changed lines in rust-analyzer or fnm.
