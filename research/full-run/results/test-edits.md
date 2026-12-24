# Test edits

Every change to test code in a patch, with its reason and the review. Rule: test code may change only to adapt calls to a changed dependency API.

| Project | File | Change | Reason | Review |
|---|---|---|---|---|
| encore | `crates/encore_cli/src/daemon/api/tests.rs:3834` | `[...].into()` → `[...].into_iter().collect()` | The new `connectrpc` generates a different map type for `attrs`, so the old conversion does not compile. The data and the checks are the same. | Approved by the project owner, 24 Dec 2026 |
| gitbutler | `crates/but-debug/tests/debug/dump.rs:607,973-976` | `entry.name()` → `entry.name()?`; `file.name()` → `file.name()?`, with `name` passed as `&name` | In the new `zip`, reading an entry's name returns a `Result`. The checks are the same. | Approved by the project owner, 24 Dec 2026 |
| gitbutler | `crates/but/src/command/mcp/mod.rs` (test module, two inputs) | `Root { uri, name }` → `Root::new(uri).with_name(name)` | The new `rmcp` no longer allows building `Root` from its fields. The values are the same. | Approved by the project owner, 24 Dec 2026 |
| wealthfolio | `apps/server/tests/agent_access.rs:6841` | `.column_names().iter()` → `.column_names()` | In the new `rusqlite`, `column_names()` returns an iterator. The checks are the same. The planned check does not build this file; a whole-project compile found it. | Approved by the project owner, 24 Dec 2026 |
| EasyTier | 69 places in 6 files, listed in full in `EasyTier__EasyTier.test-edits.diff` | Methods became fields (`answers()` → `answers`); `Message`, client and test-server setup use the new constructors; `as_a()` and `as_soa()` became `match`; the expected CNAME in one test is built with `Name::parse`, because `RData::parse` was removed | The new `hickory` DNS crates renamed or removed these calls. No expected value changes. | Approved by the project owner, 24 Dec 2026 |
