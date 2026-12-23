FROM lockmend-gate2
RUN apt-get update && apt-get install -y --no-install-recommends mold lld pkg-config file xz-utils unzip zsh \
 libssl-dev libdbus-1-dev libwebkit2gtk-4.1-dev libgtk-3-dev libsoup-3.0-dev libayatana-appindicator3-dev librsvg2-dev \
 libasound2-dev libudev-dev libx11-dev libxtst-dev libxrandr-dev libxcb1-dev libxkbcommon-x11-dev libfontconfig-dev \
 libpq-dev libsasl2-dev libgstreamer1.0-dev libopenblas-dev libnm-dev libcurl4-openssl-dev ninja-build perl nodejs npm \
 && rm -rf /var/lib/apt/lists/*
RUN for t in 1.95 1.95.0 1.98 1.98.0 1.98.1 1.100.0 nightly-2026-10-08; do rustup toolchain install $t --profile minimal -c rustfmt || exit 1; done
# Added after the first pass: protobuf includes, and a Git with `worktree add --orphan`
RUN apt-get update && apt-get install -y --no-install-recommends libprotobuf-dev libexpat1-dev gettext && rm -rf /var/lib/apt/lists/*
RUN git clone -q --depth 1 -b v2.56.1 https://github.com/git/git /tmp/git && make -s -C /tmp/git -j5 prefix=/usr/local NO_TCLTK=1 NO_RUST=1 install && rm -rf /tmp/git
