# Analysis plan

Written 23 Dec 2026, before the full run. It is in force from the commit that adds it. Later changes go under [Changes](#changes) with a date and reason, and the rules above them stay as they were.

Scoring, rewards and fees for the subnet are not part of this plan.

## What we already know
These results came first, so they can't count as a test of this plan:

- **Gate 1:** 66 of 108 projects still had a known vulnerability after `cargo update`. We have seen the findings for every project below, and whether the stronger upgrade resolves for some of them.
- **Gate 2:** we built 10 projects. A patch worked in 3, one of them with test edits. Those 10 are reported separately and never added to the main result.

## Question 1 (main): how often does a patch work where the automatic upgrade fails?

**Projects.** The 17 projects from Gate 1 with a fixable vulnerability in a direct dependency that we have not built. This is all of them, not a sample. One project is one task.

| Project | Commit | Vulnerable direct packages | Advisories |
|---|---|---|---|
| actix/actix-web | `1221c8e2fb9c` | cookie, h2, rustls | 5 |
| alphaXiv/OpenResearch | `8cc8f4c37f05` | zip | 6 |
| atuinsh/atuin | `26281e945c18` | libsqlite3-sys, rusty_paseto | 2 |
| Automattic/harper | `0fac90b7dd09` | zip | 8 |
| denoland/deno | `1765cc7e12d0` | curve25519-dalek, hickory-proto, hickory-resolver, rsa, zip, zstd | 15 |
| EasyTier/EasyTier | `23415424bae1` | hickory-proto, hickory-resolver, zip | 14 |
| encoredev/encore | `365bfd4268a2` | connectrpc | 1 |
| gitbutlerapp/gitbutler | `d5fe267a6470` | rmcp, zip | 8 |
| jlcodes99/cockpit-tools | `af6850b02052` | quick-xml, rsa, zip | 9 |
| juspay/hyperswitch | `b8d0e6fca1fc` | ammonia, rsa | 4 |
| rerun-io/rerun | `16d5c90ab162` | pyo3 | 2 |
| surrealdb/surrealdb | `1b73f91bc12f` | rsa | 1 |
| swc-project/swc | `65fc676f5910` | serde_json | 3 |
| vectordotdev/vector | `cc46dfec752a` | maxminddb, rkyv | 2 |
| warpdotdev/warp | `576c20c7c7a9` | libsqlite3-sys | 1 |
| wealthfolio/wealthfolio | `ac043a87af43` | libsqlite3-sys | 1 |
| Zackriya-Solutions/meetily | `82e72c283622` | ringbuf, zip | 7 |

**Target.** Every advisory counted above must stop matching anywhere in the project's `Cargo.lock`. The advisory database is fixed at RustSec commit `29d9e4e844651b31bd6068413007e75158cdb6e4`. In `Automattic/harper`, a second vulnerable copy of `zip` sits behind another package, so it may turn out to be blocked upstream. It is the only such case, and it stays in.

**Eligible.** The workspace crates that depend directly on a target package build within the limits, and at least one of their tests passes. We run the original tests twice; only tests that pass both times count. Limits: 8 GB of memory, 5 CPUs, 20 minutes per step, no network during build and test. An ineligible project stays in the results with its reason.

**Baselines.** Both run on every eligible project:

1. `cargo update`. Gate 1 chose these projects because this left a finding, so it is expected to fail here.
2. `cargo upgrade --incompatible allow --pinned allow -p <target packages>`, then `cargo update`.

Results depend on what crates.io offers that day, so we save the date and the resulting lockfile.

**Patch attempts.** Only where both baselines fail. An AI model writes the patch, with at most 3 full check runs per project. It may read the dependencies' documentation and changelogs, but not later commits, issues or pull requests of the project itself. We record the model and publish failed attempts too, where the licence allows.

**Checks.** Baselines and patches face the same ones:

1. No changes to build scripts, `.cargo`, toolchain or CI files. Test code may change only to adapt calls to a changed dependency API. Removing a test or changing what it checks is a fail. A person reviews every test edit and we publish the reason.
2. Dependencies come from crates.io only: no forks, git links, path overrides or `[patch]` sections, except those already in the original.
3. The target advisories are gone and no new advisory appears.
4. It builds with the same features and no network.
5. Every test that passed before still passes, compared by name.

**Outcomes.** Each project gets exactly one: `ineligible`, `fixed by a baseline`, `proven patch`, `blocked upstream` or `unsolved`. `Blocked upstream` needs evidence: the package on crates.io that rules out every fixed version.

**Main number.** Projects with a `proven patch`, divided by eligible projects. It is always shown with the number fixed by each baseline, the number ineligible, and the count without any test edits.

**Decision rule.**

| Result | What we do |
|---|---|
| Fewer than 8 eligible projects | Call it inconclusive, and make no claim about the rate |
| Below 30% proven | Direct dependencies alone don't support the subnet, so we rethink the task |
| 30% or more proven | Build the subnet on direct dependencies first |

30% is the bar we used in Gate 2 (3 of 10).

**Also reported.** How many proven patches have a changed line that a passing test runs, measured with `cargo llvm-cov`. A patch without one is marked `weak evidence`. This doesn't change the main number.

## Question 2: does the checker reject cheating patches?
We write one failing example for each attack: a deleted test, a weakened test, a feature switched off, vulnerable code copied in under a new name, a forked dependency, a build that never ends, and a patch that detects the sandbox.

**Pass:** all 7 are rejected, and the 3 working Gate 2 patches are accepted. We publish every miss. Rejecting one example does not prove that an attack is impossible, above all for sandbox detection.

## Question 3: how long do new vulnerabilities stay?
The [daily collector](../collector/README.md) tracks 300 projects. We use advisories added after the database commit above, and snapshots from 24 Dec 2026 to 17 Jan 2027.

For each project and new advisory that match, we report the share still matching 7 and 14 days after the first match, counting only pairs we could observe that long. A day with an `error` status, or a missing day, is unknown and never counts as fixed. If fewer than 20 pairs qualify, we give counts and no percentage. This is a description, with no pass or fail.

## Limits on what we can claim
- A finding is a version match in a lockfile. It does not show that a project can be attacked.
- Passing tests don't prove that behaviour is unchanged.
- The projects are popular ones where `cargo update` finished, not a random sample. We report counts for these projects and don't generalise to all Rust projects.
- We test the affected crates, not whole workspaces.
- Patches by one AI model show what is possible at least. `Unsolved` does not mean impossible.

## Changes
**23 Dec 2026, before any baseline or patch ran on these projects.** If a test run for a baseline or a patch hits the 20-minute limit, it is repeated once and the repeat is used. If the repeat also hits the limit, the result is a fail. Reason: at the original commit, one of the two test runs of `swc` and of `wealthfolio` hit the limit, so a slow run could look like a broken patch.

**24 Dec 2026, after both baselines ran and before any patch was written.** A third baseline is added: the same `cargo upgrade` command without the full `cargo update`, so only the versions that must change do. A patch counts only if all three baselines fail. Reason: in `encore` and `swc`, the second baseline failed because `cargo update` moved an unrelated package.

**Correction, 24 Dec 2026.** A second package also brings in a target package in 10 of the 11 eligible projects, not only in `Automattic/harper`. The first check missed copies that share the same version. The rule is unchanged: every copy must be fixed.
