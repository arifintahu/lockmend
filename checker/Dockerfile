FROM rust:1.99.1-bookworm
RUN apt-get update && apt-get install -y --no-install-recommends python3 cmake clang protobuf-compiler && rm -rf /var/lib/apt/lists/*
RUN cargo install --locked cargo-audit@0.23.0 cargo-edit@0.13.14 && rm -rf /usr/local/cargo/registry
RUN git clone -q https://github.com/RustSec/advisory-db /advisory-db && git -C /advisory-db checkout -q 29d9e4e844651b31bd6068413007e75158cdb6e4
# Second Rust version, for projects that need it. rustfmt because some tests call it.
RUN rustup toolchain install 1.100.1 --profile minimal -c rustfmt && rustup component add rustfmt --toolchain 1.99.1 \
 && ln -s 1.100.1-x86_64-unknown-linux-gnu /usr/local/rustup/toolchains/stable-x86_64-unknown-linux-gnu
ENV LANG=C.UTF-8
RUN useradd -m -u 1000 b && mkdir /w /cache && chown -R b:b /w /cache /advisory-db
USER b
