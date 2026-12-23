#!/bin/bash
# Clone every project at its planned commit into the lockmend-full volume, then list the affected crates. Builds nothing.
export MSYS_NO_PATHCONV=1; here="$(cd "$(dirname "$0")" && (pwd -W 2>/dev/null || pwd))"
docker volume create lockmend-full >/dev/null
docker run --rm -v lockmend-full:/f lockmend-gate2 chown b:b /f
docker run --rm --cap-drop ALL --security-opt no-new-privileges --user b --memory 4g -v lockmend-full:/f -v "$here:/h:ro" -e HOME=/home/b -e CARGO_HOME=/f/ch -e RUSTUP_TOOLCHAIN=1.100.1 lockmend-gate2 bash -c '
mkdir -p /f/src /f/meta
while IFS="|" read -r r c pk; do k=${r//\//__}; d=/f/src/$k
 if [ "$(git -C $d rev-parse HEAD 2>/dev/null)" != $c ]; then rm -rf $d; git init -q $d; git -C $d fetch -q --depth 1 https://github.com/$r $c && git -C $d checkout -q FETCH_HEAD || { echo "== $r FETCH FAILED"; continue; }; fi
 cd $d; echo "== $r $(git rev-parse --short HEAD) toolchain=$(cat rust-toolchain rust-toolchain.toml 2>/dev/null | grep -oE "nightly[-0-9]*|stable|[0-9]+\.[0-9]+(\.[0-9]+)?" | head -1) submodules=$(grep -c "path =" .gitmodules 2>/dev/null)"
 if cargo metadata --locked --format-version 1 --no-deps > /f/meta/$k.json 2>/f/meta/$k.err; then python3 -I /h/affected.py /f/meta/$k.json $pk; else tail -3 /f/meta/$k.err; fi
done < /h/projects.txt'
