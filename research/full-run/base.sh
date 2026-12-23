#!/bin/bash
# base.sh <owner/repo>... : fetch with network, then build and test the original commit twice with none.
# Limits from docs/analysis-plan.md: 8 GB, 5 CPUs, 20 minutes per step. Build files are deleted after each project.
set -u; export MSYS_NO_PATHCONV=1
here="$(cd "$(dirname "$0")" && (pwd -W 2>/dev/null || pwd))"; mkdir -p "$here/logs"
for repo in "$@"; do
 IFS='|' read -r _ tc args < <(tr -d '\r' < "$here/crates.txt" | grep "^$repo|"); k=${repo//\//__}; log="$here/logs/$k.base"; d=/f/work/$k
 box=(--rm --cap-drop ALL --security-opt no-new-privileges --user b --memory 8g --memory-swap 8g --cpus 5 --pids-limit 2048
  -v lockmend-full:/f -e HOME=/home/b -e CARGO_HOME=/f/ch -e CARGO_TARGET_DIR=/f/target/$k -e RUSTUP_TOOLCHAIN=$tc
  -e CARGO_INCREMENTAL=0 -e CARGO_PROFILE_DEV_DEBUG=0 -e CARGO_PROFILE_TEST_DEBUG=0 -e CARGO_TERM_COLOR=never)
 case $repo in
  denoland/deno) box+=(-e RUSTY_V8_ARCHIVE=/f/dl/librusty_v8.a.gz) ;;
  Zackriya-Solutions/meetily) box+=(-e XDG_CACHE_HOME=/f/xdg/ort.pyke.io) ;;
 esac
 rm -f "$log".*.log; t0=$(date +%s)
 docker run "${box[@]}" -v "$here/fixes.sh:/fixes.sh:ro" lockmend-full bash -c 'set -e; rm -rf $1; mkdir -p /f/work; cp -r /f/src/$2 $1; cd $1; git rev-parse HEAD; rustc -V; bash /fixes.sh $3; cargo fetch --locked' _ $d $k $repo > "$log.prep.log" 2>&1
 rc=$?; echo "$(date +%H:%M) $repo prep=$rc $(( $(date +%s)-t0 ))s"; [ $rc = 0 ] || continue
 step(){ local s=$(date +%s); docker run "${box[@]}" --network none -w $d lockmend-full timeout -k 10 1200 cargo test --locked --offline $args "${@:2}" > "$log.$1.log" 2>&1; rc=$?; echo "$(date +%H:%M) $repo $1=$rc $(( $(date +%s)-s ))s"; }
 case $repo in
  jlcodes99/cockpit-tools|warpdotdev/warp) # one crate needs most of the memory: dependencies in parallel, then the rest one at a time, same 20 minutes
   s=$(date +%s); docker run "${box[@]}" --network none -w $d lockmend-full timeout -k 10 1200 bash -c 'cargo build --tests --locked --offline "$@" --keep-going; echo "== second step: one job"; CARGO_BUILD_JOBS=1 cargo test --locked --offline "$@" --no-run' _ $args > "$log.build.log" 2>&1
   rc=$?; echo "$(date +%H:%M) $repo build=$rc $(( $(date +%s)-s ))s" ;;
  *) step build --no-run ;;
 esac
 if [ $rc = 0 ]; then step test1 --no-fail-fast; step test2 --no-fail-fast; fi
 docker run --rm --user b --network none -v lockmend-full:/f lockmend-full rm -rf /f/target/$k $d
done
