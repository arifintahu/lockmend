#!/bin/bash
# fixes.sh <owner/repo> : runs in the network step, inside the copied project. Supplies files that the project's own
# setup or build script would otherwise create or download. Changes no source, manifest or test.
set -e; dl=/f/dl; mkdir -p $dl
get(){ [ -s "$dl/$2" ] || { curl -fsSL --retry 3 -o "$dl/$2.part" "$1"; mv "$dl/$2.part" "$dl/$2"; }; sha256sum "$dl/$2"; }
case $1 in
denoland/deno) get https://github.com/denoland/rusty_v8/releases/download/v158.0.0/librusty_v8_release_x86_64-unknown-linux-gnu.a.gz librusty_v8.a.gz ;;
Zackriya-Solutions/meetily)
 h=ED1716DE95974BF47AB0223CA33734A0B5A5D09A181225D0E8ED62D070AEA893 # from ort-sys dist.txt
 get https://cdn.pyke.io/0/pyke:ort-rs/ms@1.22.0/x86_64-unknown-linux-gnu.tgz ort.tgz; echo "${h,,}  $dl/ort.tgz" | sha256sum -c
 o=/f/xdg/ort.pyke.io/dfbin/x86_64-unknown-linux-gnu/$h; mkdir -p $o; tar xzf $dl/ort.tgz -C $o; ls $o
 get https://github.com/Zackriya-Solutions/ffmpeg-binaries/releases/download/0.0.1/ffmpeg-release-amd64-static.tar.xz ffmpeg.tar.xz
 b=frontend/src-tauri/binaries; mkdir -p $b; tar xJf $dl/ffmpeg.tar.xz -O --wildcards '*/ffmpeg' > $b/ffmpeg-x86_64-unknown-linux-gnu; chmod +x $b/ffmpeg-*; ls -l $b ;;
rerun-io/rerun) printf 'implementation=CPython\nversion=3.11\nshared=true\nabi3=false\nlib_name=python3.11\nlib_dir=/usr/lib/x86_64-linux-gnu\nexecutable=/usr/bin/python3\npointer_width=64\nbuild_flags=\nsuppress_build_script_link_lines=false\n' > rerun_py/pyo3-build.cfg ;;
swc-project/swc) git submodule update --init --depth 1 ;;
juspay/hyperswitch) openssl genrsa -out private_key.pem 2048 && openssl rsa -in private_key.pem -pubout -out public_key.pem ;; # throwaway test key
esac
