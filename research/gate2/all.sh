#!/bin/bash
# base then up for every project, one at a time; target folders are removed to save disk
cd "$(dirname "$0")"
while IFS='|' read -r r _ <&3; do for s in ${1:-base up}; do t=$SECONDS; bash run.sh $s "$r" </dev/null; echo "$r $s seconds=$((SECONDS-t))"; done
 MSYS_NO_PATHCONV=1 docker run --rm --network none -v lockmend-work:/w lockmend-gate2 sh -c "rm -rf /w/${r//\//__}/target-*"; done 3< projects.txt
