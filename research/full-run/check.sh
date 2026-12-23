#!/bin/bash
# check.sh <stage> <owner/repo>... : build and test /f/work/<repo>.<stage> with no network. Same limits as base.sh.
# A test run that hits the 20-minute limit is repeated once and the repeat is used.
set -u; export MSYS_NO_PATHCONV=1; how=$1; shift; here="$(cd "$(dirname "$0")" && (pwd -W 2>/dev/null || pwd))"
for repo in "$@"; do
 IFS='|' read -r _ tc args < <(tr -d '\r' < "$here/crates.txt" | grep "^$repo|"); k=${repo//\//__}; log="$here/logs/$k.$how"; d=/f/work/$k.$how
 box=(--rm --cap-drop ALL --security-opt no-new-privileges --user b --memory 8g --memory-swap 8g --cpus 5 --pids-limit 2048 --network none
  -v lockmend-full:/f -e HOME=/home/b -e CARGO_HOME=/f/ch -e CARGO_TARGET_DIR=/f/target/$k -e RUSTUP_TOOLCHAIN=$tc
  -e CARGO_INCREMENTAL=0 -e CARGO_PROFILE_DEV_DEBUG=0 -e CARGO_PROFILE_TEST_DEBUG=0 -e CARGO_TERM_COLOR=never)
 [ "$repo" = denoland/deno ] && box+=(-e RUSTY_V8_ARCHIVE=/f/dl/librusty_v8.a.gz)
 rm -f "$log".{build,test1,test2}.log "$log.exit"
 step(){ local s=$(date +%s); docker run "${box[@]}" -w $d lockmend-full timeout -k 10 1200 cargo test --locked --offline $args "${@:2}" > "$log.$1.log" 2>&1; rc=$?; echo "$1=$rc" >> "$log.exit"; echo "$(date +%H:%M) $repo $how $1=$rc $(( $(date +%s)-s ))s"; }
 step build --no-run
 if [ $rc = 0 ]; then step test1 --no-fail-fast; [ $rc = 124 ] && step test2 --no-fail-fast; fi
 docker run --rm --user b --network none -v lockmend-full:/f lockmend-full rm -rf /f/target/$k
done
