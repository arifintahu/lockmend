# Full run

Follows the [analysis plan](../../docs/analysis-plan.md). Done so far: which of the 17 projects are eligible, all three baselines, and 5 proven patches. 3 projects are [blocked by another package](results/blocked.md). The other 3 are not final.

**Result, 23 Dec 2026:** 11 of 17 are eligible (`eligible.csv`). The plan needs 8.

**Baselines 1 and 2, 23 Dec 2026:** both fail on all 11.

| Project | `cargo update` | `cargo upgrade --incompatible`, then `cargo update` |
|---|---|---|
| actix-web, atuin, deno, EasyTier, hyperswitch, wealthfolio | still vulnerable | does not resolve |
| harper, surrealdb | still vulnerable | still vulnerable, through another package |
| gitbutler | still vulnerable | does not compile, in its own code |
| encore, swc | still vulnerable | does not compile, in an unrelated package that `cargo update` moved |

**Baseline 3 (upgrade without the full `cargo update`), 24 Dec 2026:** fails on all 11 too.

| Project | Result |
|---|---|
| actix-web, atuin, deno, EasyTier, hyperswitch, wealthfolio | does not resolve |
| harper, surrealdb, gitbutler | still vulnerable, through another package |
| encore | does not compile: its code generator, `connectrpc-build`, stays on the old version |
| swc | builds, but 10 of 39,328 tests fail: the new `serde_json` prints `1e+21` where the old one printed `1e21` |

**Patches, 24 Dec 2026 (in progress):** 5 of the 11 eligible projects (45%) have a proven patch. The plan's bar is 30%. None of the 5 passes without test edits, so that count is 0 of 11.

| Project | Check runs used | Original passing tests kept | Edited places in tests | Whole project compiles |
|---|---|---|---|---|
| encore | 2 of 3 | 2,602 of 2,602 | 1 | no code errors; `encore-infra-proxy` not reached, needs `bison` |
| gitbutler | 2 of 3 | 2,228 of 2,228 | 5 | no code errors; `but-gpui`, `but-tty`, `but-ui-gpui` not reached, a build script needs the network |
| EasyTier | 1 of 3 | 1,752 of 1,752 | 69 | yes |
| wealthfolio | 2 of 3 | 786 of 786 | 1 | yes |
| surrealdb | 2 of 3 | 284 of 284, MySQL package only | 27 | partly, see below |

- An AI model, `claude-opus-5-6`, wrote the patches. The project owner reviewed and approved every test edit: [test-edits.md](results/test-edits.md).
- The planned check builds and tests only the packages that use a target library directly. The last column is an extra compile of everything else, tests included, without running it. It found one broken test file in wealthfolio's first patch, which had passed the check. The second patch fixes it.
- A proven patch removes the target advisories. Others that were there before can remain: see each `.patch.audit.tsv`.
- Three patches change behaviour. gitbutler's MCP server now advertises protocol version 2025-11-25 instead of 2025-03-26. EasyTier's fallback DNS resolver now uses EDNS by default. surrealdb now returns an error for an empty signing key.
- EasyTier's main test program crashes partway, before and after the patch: a test that needs a network namespace aborts it. Only 393 of its 936 tests report a result in the planned check. An extra run without the module that holds the namespace tests, twice on each version, finished: the same 413 tests pass on both, 50 more than the planned check compared. The 489 tests in that module were not compared.
- **surrealdb's login tests were never run.** Its patch changes login code, but the planned check covers only the MySQL package. An extra compile covered the main package's code, `surrealdb-pgwire` and `surreal-db`, with the tests of the last two. The main package's own tests, login tests included, need more than 8 GB to compile. The first patch passed the check while the main package did not compile; the second fixes that.

| File | What it holds |
|---|---|
| `projects.txt` | Projects, commits and target packages from the plan |
| `crates.txt` | Rust version and test arguments per project |
| `Dockerfile` | Adds system libraries, Rust versions and a newer Git to the Gate 2 image (build that first, tagged `lockmend-gate2`) |
| `fetch.sh`, `affected.py` | Clone at the planned commit and list the affected crates |
| `fixes.sh` | Files a project's own setup would create or download |
| `base.sh` | Build and test the original commit twice |
| `passes.py` | Tests that passed in both runs, by name |
| `upgrade.sh`, `check.sh` | Apply one automatic upgrade, then build and test it |
| `verdict.py` | Compare each upgrade with the original, in the order of the plan's checks |
| `patch.sh`, `attempts.txt` | Run the full check on one patch, at most 3 times per project, and log each run |
| `blocked.py` | List what every release of the blocking packages requires |
| `sh.sh`, `parents.py` | Run a command in a patch workspace; list which packages bring in a target |
| `results/*.attempt<n>.diff` | The patch as checked in run n. `.patch.diff` is the latest one |
| `results/` | Lockfile, manifest diff and audit after each upgrade. The files belong to the projects and follow their licences. gitbutler's and surrealdb's terms are in `gitbutlerapp__gitbutler.LICENSE.md` and `surrealdb__surrealdb.LICENSE.txt` |
| `logs/` | Raw output, created by a run and not published |

## Choices the plan did not cover
- Each project uses the Rust version it pins; no pin, or `stable`, means 1.100.1.
- Optional features that pull in a target package are switched on. actix-web uses all features, as its own CI does.
- `easytier-ohrs` is left out because it targets HarmonyOS.

## Reruns
The first pass found 6 eligible projects. Faults in our container were then fixed and those projects rerun: missing protobuf files, an old Git, files that builds download, linked test data, and wrong features for actix-web. Limits, source code, dependency versions and tests were never changed.

warp and cockpit-tools were retried with fewer parallel jobs. Their main crate was still killed at 8 GB. meetily failed on setup, not size: more work might make it build.

## Limits
- Some failing tests come from the container, such as swc tests that need `mocha` and deno tests that need a helper program. They are not counted, so those projects are tested less than in their own CI.
- wealthfolio's first test run and swc's second hit the 20-minute limit, so tests that had not finished are not counted.
