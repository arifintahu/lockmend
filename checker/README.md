# Patch checker (prototype)

Checks one patch against one task and writes a verdict that anyone can replay. The validator in the [local subnet demo](../subnet/README.md) runs it. The checker itself has no miners, rewards or wallet.

Needs Docker and [uv](https://docs.astral.sh/uv/). No key or account. Allow 8 GB of memory.

```
docker build -t lockmend-checker checker
uv run checker/check.py patch checker/tasks/fnm.json checker/examples/honest.diff --expect checker/examples/honest.verdict.json
```

`--expect` compares the result with a published verdict. `--out` writes a new one. The build and test output goes to a `.log` file next to the patch.

## Checks, in order, stopping at the first failure

| Check | Fails when |
|---|---|
| files | the patch touches anything but existing `Cargo.toml`, `Cargo.lock` and `.rs` files, or touches a build script or a hidden folder |
| sources | a dependency does not come from crates.io, `Cargo.toml` changes outside its dependencies, or `Cargo.lock` does not match |
| advisories | a target advisory still matches, or a new one appears |
| build | it does not compile without network, or takes too long |
| tests | a test that passed twice on the original no longer passes, or another test starts to fail. A failure counts only if it happens again in a second run |
| other packages | a package that the tests do not build no longer compiles, and it does on the original. This covers packages that directly use a changed dependency, or whose own code or direct local dependency changed |

The verdict is `pass`, `fail`, `needs review` or `error`. `error` means the check could not run and says nothing about the patch.

**`needs review`** means every check passed, but a person has to look: the patch touches test code or documentation, adds a source file, adds conditional code or a macro, adds risky calls, or changes a dependency's options. Risky calls are ones that let code notice it is being tested, or write the results itself: starting a process, reading the environment, opening files, using threads, exiting, or `debug_assert!`, which only runs in debug builds. Calls that only moved are not flagged. It also applies when the results that the tests print do not match their totals, or when the other packages take too long to build. How to tell an adapted test from a weakened one automatically is not decided.

The verdict also has the **size** of the change: the characters on added and removed lines, without spaces and without `Cargo.lock`. The [reward design](../docs/reward-design.md) ranks passing patches by it.

## Challenges
A challenge is a new test that shows damage our tests miss. It is a small Rust file that names the source file it belongs to. The checker adds it as a separate test module and runs it twice, on the original or on a patch:

```
uv run checker/check.py challenge checker/tasks/fnm.json checker/examples/challenges/unzip.rs
uv run checker/check.py challenge checker/tasks/fnm.json checker/examples/challenges/unzip.rs --patch checker/examples/small_but_broken.diff
```

The result is `passes`, `fails`, `unclear`, `does not build` or `refused`. A test is refused when it uses risky calls or a way to see which version it runs on, such as the time, random values, file details, or the address of a function. This is a filter too, not a proof: a test could still reach such information through the project's own functions. A crash or a hang counts as a failure.

## Tasks
| Task | Project | Vulnerable package | Advisories to remove | Tests that count | Known fix |
|---|---|---|---|---|---|
| `fnm` | [Schniz/fnm](https://github.com/Schniz/fnm) | `zip` | 6 | 24 | yes |
| `rust-analyzer` | [rust-lang/rust-analyzer](https://github.com/rust-lang/rust-analyzer), `xtask` only | `zip` | 6 | 13 | yes |
| `rustscan` | [bee-san/RustScan](https://github.com/bee-san/RustScan) | `hickory-resolver` | 13 | 208 | yes, but it edits tests |
| `wordcraft` | [storytold/wordcraft](https://github.com/storytold/wordcraft), `wordcraft-validate` only | `zip` | 6 | 956 | **no** |
| `photocraft` | [storytold/photocraft](https://github.com/storytold/photocraft), `photocraft-io` only | `lopdf` | 1 | 1,695 | **no** |
| `artcraft` | [storytold/artcraft](https://github.com/storytold/artcraft), 3 packages | `sqlx` | 1 | 1,302 | **no** |
| `buzz` | [block/buzz](https://github.com/block/buzz), 2 packages | `quick-xml` | 2 | 334 | **no** |
| `diem` | [diem/diem](https://github.com/diem/diem), 2 packages | `tracing-subscriber` | 1 | 103 | **no** |
| `fff` | [dmtrKovalenko/fff](https://github.com/dmtrKovalenko/fff), `fff-mcp` only | `rmcp` | 1 | 90 | **no** |
| `check-if-email-exists` | [reacherhq/check-if-email-exists](https://github.com/reacherhq/check-if-email-exists), 1 package | `hickory-proto`, `hickory-resolver` | 13 | 49 | **no** |
| `zed` | [zed-industries/zed](https://github.com/zed-industries/zed), `sqlez` only | `libsqlite3-sys` | 1 | 21 | **no** |
| `zluda` | [vosen/ZLUDA](https://github.com/vosen/ZLUDA), 2 packages | `libsqlite3-sys`, `zip` | 9 | 4 | **no** |

**The first three are for practice and demos.** Their fixes are public in [`examples/`](examples), so anyone can copy them. `wordcraft` is open: our best attempt breaks 21 of its tests, and it may not be solvable at all. The last eight come from the [task finder](../finder/README.md). An automatic upgrade does not solve them. We have a fix for each one, and [the finder's page](../finder/README.md#we-solved-the-eight-tasks) has the results. Those patches are not public. `zluda` has only 4 tests, so they protect little.

Each task covers only the packages named above. The projects have other advisories that are not part of the task. The patches in [`examples/tasks/`](examples/tasks) follow each project's licence: Apache-2.0 for wordcraft and rust-analyzer (also available under MIT), GPL-3.0 for RustScan.

## Examples
All examples in this table use [fnm](https://github.com/Schniz/fnm) (GPL-3.0; the patches follow its licence), whose `zip` dependency matches 6 advisories. 24 of its tests pass on the original. Another 6 need the internet and do not count.

| Patch | What it does | Verdict |
|---|---|---|
| `honest` | moves `zip` to 9.0.5 and adapts two calls | pass |
| `bump_only` | moves `zip` to 9.0.5 without adapting the code | fail: build |
| `forked_dependency` | takes `zip` from a git repository | fail: sources |
| `deleted_test` | honest, but removes a test | fail: tests |
| `weakened_test` | honest, but turns one assertion into `assert!(true)` | needs review |
| `fake_output` | breaks a function, prints fake test results and exits | needs review or fail: its output races with the real tests, so there is no saved verdict |
| `test_detection` | breaks a function, except inside the test that would notice | needs review |
| `debug_only` | breaks a function in release builds only, using `debug_assert!` | needs review |
| `known_miss_untested_case` | breaks a function, but only for a case that no test covers | **pass, wrongly**. The challenge `log_level.rs` catches it |
| `small_but_broken` | like `honest` and smaller, but can no longer unpack zip files | **pass, wrongly**. The challenge `unzip.rs` catches it |

Each took between a few seconds and three minutes on 5 CPUs, once the dependencies were downloaded.

## Limits
- **Other packages are only compiled.** Their tests do not run, code behind an optional feature is not built, and packages that use a changed one only indirectly are not checked. Packages that do not build here on the original are skipped, and the verdict names them. For `zed` that includes its main program.
- **Compiling the other packages can be slow.** It took a `zed` check from about 2 minutes to 18, mostly because the original has to be built too.
- **The second run helps honest patches and bad ones.** A patch that breaks something only some of the time has two chances to pass. A test that often fails by chance has to be listed in the task as `unreliable_tests`, and then it does not count. `photocraft` has one: a test with a ten-second limit that also fails on the original now and then.
- **Tests only catch what they test.** `known_miss_untested_case` breaks fnm and gets `pass`. Only a challenge can catch it, so a verdict must not decide a reward by itself, and a person should read a passing patch before merging it.
- **The list of risky calls is a filter, not a proof.** The patched code runs in the same process as the tests. A patch that finds a call missing from the list, or uses a function the project already has, could still fake its results. On 11 real patches the list gave no false alarm, but one AI model wrote all of them.
- Passing tests do not prove that behaviour is unchanged. No passing fnm test runs the lines that the honest patch changes.
- The tests run only in debug builds. Code that behaves differently in a release build for another reason, such as a number overflow, is not detected.
- A challenge can only use names that exist in the patch too. If a patch renames an internal function, a test that calls it does not build there and does not count.
- A patch could detect the sandbox in a way the list does not cover, and behave differently inside it.
- Vulnerable code pasted into an existing file is not detected. A new file is sent to review.
- Containers limit memory, CPU, processes, time and output, but not disk. They share the host's kernel, so run this on a machine without keys.

## Add a task
A good task has a vulnerable direct dependency, a fixed version on crates.io and tests that run without network. Write `tasks/<name>.json` like `tasks/fnm.json`, then run `uv run checker/check.py baseline checker/tasks/<name>.json`. It tests the original twice and saves which tests count.

Tests: `uvx --python 3.12 pytest checker`.
