#!/bin/bash
# Run today's collection in a container (image: research/gate2/Dockerfile). Only collector/data is writable.
export MSYS_NO_PATHCONV=1; here="$(cd "$(dirname "$0")" && (pwd -W 2>/dev/null || pwd))"
mkdir -p "$here/data"
docker run --rm --cap-drop ALL --security-opt no-new-privileges --user b --memory 2g --pids-limit 512 \
  -v "$here:/c:ro" -v "$here/data:/data" lockmend-gate2 python3 /c/collect.py --db /tmp/advisory-db --out /data
