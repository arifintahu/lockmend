#!/bin/bash
# sh.sh <owner/repo> <net|nonet> <command> : run a command in the patch workspace /f/patch/<repo>, inside the sandbox.
export MSYS_NO_PATHCONV=1; here="$(cd "$(dirname "$0")" && (pwd -W 2>/dev/null || pwd))"; k=${1//\//__}
IFS='|' read -r _ tc _ < <(tr -d '\r' < "$here/crates.txt" | grep "^$1|"); n=(); [ "$2" = net ] || n=(--network none); [ "$1" = denoland/deno ] && n+=(-e RUSTY_V8_ARCHIVE=/f/dl/librusty_v8.a.gz)
exec docker run --rm --cap-drop ALL --security-opt no-new-privileges --user b --memory 8g --memory-swap 8g --cpus 5 --pids-limit 2048 "${n[@]}" -v lockmend-full:/f -e HOME=/home/b -e CARGO_HOME=/f/ch \
 -e CARGO_TARGET_DIR=/f/target/patch-$k -e RUSTUP_TOOLCHAIN=$tc -e CARGO_INCREMENTAL=0 -e CARGO_PROFILE_DEV_DEBUG=0 -e CARGO_PROFILE_TEST_DEBUG=0 -e CARGO_TERM_COLOR=never -w /f/patch/$k lockmend-full bash -c "$3"
