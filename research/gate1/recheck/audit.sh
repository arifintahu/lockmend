#!/bin/bash
# Original Cargo.lock of each of the 108 projects, audited with the Gate 1 advisory commit. Reads lockfiles only.
export MSYS_NO_PATHCONV=1; here="$(cd "$(dirname "$0")" && (pwd -W 2>/dev/null || pwd))"
docker run --rm --cap-drop ALL --user b -v "$here/..:/in:ro" lockmend-gate2 bash -c '
mkdir /tmp/l; cp -r /advisory-db /tmp/db; cd /tmp/l
tail -n +2 /in/before-after.csv | cut -d, -f1 | while read r; do b=$(awk -v r="$r" "\$1==r{print \$2}" /in/repos.txt); k=${r//\//__}
 git init -q --bare $k.git
 if git -C $k.git fetch -q --filter=blob:none --shallow-since=2026-12-15 https://github.com/$r $b 2>/dev/null || git -C $k.git fetch -q --filter=blob:none --depth 1 https://github.com/$r $b 2>/dev/null; then
  git -C $k.git remote add origin https://github.com/$r; git -C $k.git config remote.origin.promisor true; git -C $k.git config remote.origin.partialclonefilter blob:none
  c=$(git -C $k.git rev-list -1 --before="2026-12-22T23:59:59Z" FETCH_HEAD); [ -z "$c" ] && c=$(git -C $k.git rev-parse FETCH_HEAD)
  git -C $k.git show $c:Cargo.lock > $k.lock 2>/dev/null || echo "nolock $r" >&2
  cargo audit --no-yanked --db /tmp/db --no-fetch --stale --json --file $k.lock > $k.json 2>$k.err || true
  jq -r --arg r "$r" --arg c "$c" ".vulnerabilities.list[]|[\$r,\$c,.package.name,.package.version,.advisory.id,(.advisory.informational//\"\")]|@csv" $k.json 2>/dev/null || { echo "auditfail $r" >&2; head -3 $k.err >&2; }
  echo "\"$r\",\"$c\",\"\",\"\",\"\",\"scanned\""
 else echo "fetchfail $r" >&2; fi; rm -rf $k.git; done'
