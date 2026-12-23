#!/bin/bash
r=$1;b=$2;k=${r//\//__};d=/tmp/t/h/$k; mkdir -p $d
g=/tmp/t/hg/$k; timeout 60 git clone -q --bare --filter=blob:none --single-branch https://github.com/$r $g 2>/dev/null || { echo clonefail $r; exit; }
for m in $(seq 0 47); do day=$(date -u -d "2026-12-22 -$m month" +%F)
 c=$(git -C $g rev-list -1 --first-parent --before="$day 23:59" HEAD); [ -z "$c" ] && break
 timeout 20 git -C $g show $c:Cargo.lock > $d/$day.lock 2>/dev/null || rm -f $d/$day.lock
done; rm -rf $g; echo ok $r $(ls $d | wc -l)
