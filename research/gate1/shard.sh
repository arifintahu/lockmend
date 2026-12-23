#!/bin/bash
# shard.sh <srcdir> <outdir> <i>
n=0; for f in $1/*.lock; do if [ $((n%4)) = $3 ]; then o=$2/$(basename $f).json; [ -s $o ] || CARGO_HOME=/tmp/ch /tmp/t/ca2/bin/cargo-audit audit --no-yanked --db /tmp/db$3 --no-fetch --stale --json --file $f > $o 2>$o.err; fi; n=$((n+1)); done
