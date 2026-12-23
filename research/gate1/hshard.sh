#!/bin/bash
n=0; for f in /tmp/t/h/*/*.lock; do if [ $((n%4)) = $1 ]; then CARGO_HOME=/tmp/ch /tmp/t/ca2/bin/cargo-audit audit --no-yanked --db /tmp/db$1 --no-fetch --stale --json --file $f > ${f%.lock}.json 2>/dev/null; fi; n=$((n+1)); done
