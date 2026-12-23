# Daily collector

Each day it records new RustSec advisories, and which of the 300 tracked projects have a vulnerable version in their root `Cargo.lock`. It reads lockfiles only and builds nothing.

```bash
docker build -t lockmend-gate2 - < research/gate2/Dockerfile   # once
bash collector/run.sh                                          # once a day
```

`data/<UTC date>/` holds:

| File | Content |
|---|---|
| `run.json` | Collection time, and the advisory database commits compared |
| `new-advisories.csv` | Advisories added since the previous collected day |
| `projects.csv` | Commit and status of every project: `ok`, `nolock` or `error: <reason>` |
| `findings.csv` | Vulnerable versions, the fixed versions, and `direct` or `upstream` |

- A day is written once and never changed. If over 10% of projects fail, nothing is written.
- A missed day loses that day's project snapshot. New advisories still appear in the next run.
- A project with status `error` has no findings that day. Do not read that as fixed.
- A finding is a version match, not proof that a project can be attacked.

Tests: `uvx pytest collector`. Advisories are from [RustSec](https://github.com/RustSec/advisory-db) (CC0, some imported ones CC-BY-4.0).
