#!/bin/bash
# resolve only, nothing is compiled
r=$1;pk=$2;k=${r//\//__};w=/tmp/t/w2/$k;o=/tmp/t/st/$k; export PATH=/tmp/t/ce/bin:$PATH RUSTUP_TOOLCHAIN=stable CARGO_NET_GIT_FETCH_WITH_CLI=true
[ -d $w ] || timeout 40 git clone -q --depth 1 https://github.com/$r $w || { echo "$r clonefail"; exit; }
cd $w; rm -rf .cargo rust-toolchain*; a=(); for p in ${pk//,/ }; do a+=(-p $p); done
timeout 30 cargo upgrade --incompatible allow --pinned allow "${a[@]}" > $o.up.log 2>&1; u=$?
timeout 40 cargo update >> $o.up.log 2>&1; v=$?; [ $v = 0 ] && cp Cargo.lock $o.lock; echo "$r upgrade=$u resolve=$v"
