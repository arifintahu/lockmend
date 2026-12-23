#!/bin/bash
# upgrade.sh <update|upgrade|minimal> <owner/repo>... : network step only. Apply one automatic upgrade to the original commit,
# then save the lockfile, the manifest diff and an audit against the fixed advisory database. Builds nothing.
set -u; export MSYS_NO_PATHCONV=1; how=$1; shift
here="$(cd "$(dirname "$0")" && (pwd -W 2>/dev/null || pwd))"; mkdir -p "$here/logs" "$here/results"
for repo in "$@"; do
 IFS='|' read -r _ tc _ < <(tr -d '\r' < "$here/crates.txt" | grep "^$repo|"); IFS='|' read -r _ _ pkgs < <(tr -d '\r' < "$here/projects.txt" | grep "^$repo|")
 k=${repo//\//__}; pk=(); for p in $pkgs; do pk+=(-p "$p"); done
 docker run --rm --cap-drop ALL --security-opt no-new-privileges --user b --memory 8g --cpus 5 --pids-limit 2048 -v lockmend-full:/f \
  -v "$here/fixes.sh:/fixes.sh:ro" -v "$here/results:/out" -e HOME=/home/b -e CARGO_HOME=/f/ch -e RUSTUP_TOOLCHAIN=$tc -e CARGO_TERM_COLOR=never lockmend-full bash -c '
  repo=$1; k=$2; how=$3; shift 3; d=/f/work/$k.$how; o=/out/$k.$how; mkdir -p /f/work; rm -rf $d $o.*; cp -r /f/src/$k $d; cd $d; date -u; git rev-parse HEAD
  audit(){ cp -r /advisory-db /tmp/db$2; cargo audit --no-yanked --db /tmp/db$2 --no-fetch --stale --json > /tmp/a.json; jq -r ".vulnerabilities.list[]|[.package.name,.package.version,.advisory.id]|@tsv" /tmp/a.json | sort > $1; }
  audit /out/$k.original.audit.tsv 1
  bash /fixes.sh $repo || exit 3; git status --porcelain | head
  if [ $how != update ]; then cargo upgrade --incompatible allow --pinned allow "$@" || echo "UPGRADE_NONZERO"; git diff --quiet -- "*.toml" && echo MANIFEST_UNCHANGED; fi
  # minimal: put the original lockfile back, so cargo moves only what the new manifests force
  if [ $how = minimal ]; then git checkout -q -- Cargo.lock; cargo metadata --format-version 1 > /dev/null; else cargo update; fi || { echo RESOLVE_FAILED; exit 4; }
  cargo fetch --locked || { echo FETCH_FAILED; exit 5; }
  cp Cargo.lock $o.lock; git diff -- "*.toml" > $o.toml.diff; audit $o.audit.tsv 2' _ $repo $k $how "${pk[@]}" > "$here/logs/$k.$how.prep.log" 2>&1
 echo "$(date +%H:%M) $repo $how prep=$?"
done
