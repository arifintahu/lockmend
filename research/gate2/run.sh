#!/bin/bash
# run.sh <base|up|patch> <owner/repo> : fetch with network, then build and test with none.
# base: original commit. up: cargo upgrade --incompatible + cargo update. patch: original + patches/<repo>.diff, smallest lockfile change
set -u; export MSYS_NO_PATHCONV=1
stage=$1; repo=$2; here="$(cd "$(dirname "$0")" && (pwd -W 2>/dev/null || pwd))"
IFS='|' read -r _ pkgs args < <(grep "^$repo|" "$here/projects.txt")
k=${repo//\//__}; d=/w/$k/$stage; log="$here/logs/$k.$stage"
tc=$(docker run --rm lockmend-gate2 rustc -V | cut -d' ' -f2); [ "$repo" = Schniz/fnm ] && tc=1.99.1
box=(--rm --cap-drop ALL --security-opt no-new-privileges --user b --memory 8g --memory-swap 8g --cpus 5 --pids-limit 2048
 -v lockmend-work:/w -e HOME=/home/b -e CARGO_HOME=/w/$k/ch -e CARGO_TARGET_DIR=/w/$k/target-$stage -e RUSTUP_TOOLCHAIN=$tc
 -e PATH=/usr/local/cargo/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
 -e CARGO_INCREMENTAL=0 -e CARGO_PROFILE_DEV_DEBUG=0 -e CARGO_PROFILE_TEST_DEBUG=0 -e CARGO_TERM_COLOR=never)
pk=(); for p in $pkgs; do pk+=(-p "$p"); done
# --- prepare: network on, nothing mounted from the host except the patch and the read-only clone
docker run "${box[@]}" -v lockmend-src:/src:ro -v "$here/patches:/patches:ro" lockmend-gate2 bash -c '
 set -e; d=$1; k=$2; stage=$3; shift 3; rm -rf $d; mkdir -p $(dirname $d); cp -r /src/$k $d; cd $d; git rev-parse HEAD
 if [ $stage = up ]; then cargo upgrade --incompatible allow --pinned allow "$@" || echo UPGRADE_NONZERO; git diff --quiet -- "*.toml" && echo MANIFEST_UNCHANGED; cargo update; fi
 if [ $stage = patch ]; then git apply --verbose /patches/$k.diff; cargo metadata --format-version 1 >/dev/null; fi
 cargo fetch --locked; git diff --stat; git diff -- "*.toml"
 cp -r /advisory-db /tmp/db; cargo audit --no-yanked --db /tmp/db --no-fetch --stale --json > /w/$k/$stage.audit.json || true' _ $d $k $stage "${pk[@]}" > "$log.prep.log" 2>&1
rc=$?; echo "$repo $stage prep=$rc"; [ $rc = 0 ] || exit 1; rm -f "$log".{build,test1,test2}.log
docker run --rm --network none -v lockmend-work:/w:ro lockmend-gate2 jq -r '.vulnerabilities.list[]|select(.advisory.informational==null)|[.package.name,.package.version,.advisory.id]|@tsv' /w/$k/$stage.audit.json > "$log.audit.tsv"
# --- build and test: no network
step(){ docker run "${box[@]}" --network none -w $d lockmend-gate2 timeout -k 10 1200 cargo test --locked --offline $args "${@:2}" > "$log.$1.log" 2>&1; echo "$repo $stage $1=$?"; }
step build --no-run
step test1 --no-fail-fast
[ $stage = base ] && step test2 --no-fail-fast
true
