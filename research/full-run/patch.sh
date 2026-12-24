#!/bin/bash
# patch.sh <owner/repo>... : one full check run of the patch in /f/patch/<repo>. Saves it as a diff, applies the diff to a fresh
# copy of the original commit, rejects protected files and non-crates.io sources, audits the lockfile, then builds and tests.
set -u; export MSYS_NO_PATHCONV=1; here="$(cd "$(dirname "$0")" && (pwd -W 2>/dev/null || pwd))"
for repo in "$@"; do
 k=${repo//\//__}; log="$here/logs/$k.patch"; n=$(( $(grep -cs "^$repo " "$here/attempts.txt") + 1 ))
 [ $n -gt 3 ] && { echo "$repo already used its 3 check runs"; continue; }
 IFS='|' read -r _ tc _ < <(tr -d '\r' < "$here/crates.txt" | grep "^$repo|"); rm -f "$log".*
 docker run --rm --cap-drop ALL --security-opt no-new-privileges --user b --memory 8g --cpus 5 --pids-limit 2048 -v lockmend-full:/f \
  -v "$here/fixes.sh:/fixes.sh:ro" -v "$here/results:/out" -e HOME=/home/b -e CARGO_HOME=/f/ch -e RUSTUP_TOOLCHAIN=$tc -e CARGO_TERM_COLOR=never lockmend-full bash -c '
  repo=$1; k=$2; n=$3; d=/f/work/$k.patch; o=/out/$k.patch; rm -rf $d $o.*; date -u
  cd /f/patch/$k && git add -N . && git diff --binary HEAD > $o.diff && cp $o.diff /out/$k.attempt$n.diff
  cp -r /f/src/$k $d && cd $d && git rev-parse HEAD && git apply $o.diff || { echo APPLY_FAILED; exit 6; }
  git diff --name-only > /tmp/files; cat /tmp/files
  grep -E "(^|/)(build\.rs|\.cargo/|\.github/|rust-toolchain)" /tmp/files && { echo PROTECTED_FILE; exit 7; }
  src(){ grep -E "^source = " $1 | grep -v "registry+https://github.com/rust-lang/crates.io-index" | sort -u; }
  git show HEAD:Cargo.lock > /tmp/old.lock; comm -13 <(src /tmp/old.lock) <(src Cargo.lock) | grep . && { echo FOREIGN_SOURCE; exit 8; }
  git diff -U0 -- "*.toml" | grep -E "^\+.*(\[patch|git *=)" && { echo FOREIGN_SOURCE; exit 8; }
  bash /fixes.sh $repo || exit 3
  cargo fetch --locked || { echo FETCH_FAILED; exit 5; }
  cp -r /advisory-db /tmp/db; cargo audit --no-yanked --db /tmp/db --no-fetch --stale --json > /tmp/a.json
  jq -r ".vulnerabilities.list[]|[.package.name,.package.version,.advisory.id]|@tsv" /tmp/a.json | sort > $o.audit.tsv' _ $repo $k $n > "$log.prep.log" 2>&1
 rc=$?; echo "$(date +%H:%M) $repo patch attempt=$n prep=$rc"; echo "$repo $(date -u +%FT%TZ) attempt=$n prep=$rc" >> "$here/attempts.txt"
 [ $rc = 0 ] && bash "$here/check.sh" patch "$repo"
done
python -B "$here/verdict.py" | grep " patch "
