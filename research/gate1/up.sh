#!/bin/bash
cd /tmp/t; r=$1;k=${r//\//__}; rm -rf wd/$k; timeout 100 git clone -q --depth 1 https://github.com/$r wd/$k 2>/dev/null || { echo "clonefail $r"; exit; }
rm -rf wd/$k/.cargo wd/$k/rust-toolchain*
(cd wd/$k && RUSTUP_TOOLCHAIN=stable CARGO_NET_GIT_FETCH_WITH_CLI=true timeout 100 cargo update >/tmp/t/a1/$k.log 2>&1 && cp Cargo.lock /tmp/t/a1/$k.lock || echo "updfail $r"); rm -rf wd/$k
