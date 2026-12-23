FROM rust:bookworm
RUN apt-get update && apt-get install -y --no-install-recommends python3-dev python3-venv cmake clang libclang-dev protobuf-compiler jq && rm -rf /var/lib/apt/lists/*
RUN rustc -vV && cargo install --locked cargo-edit@0.13.14 cargo-audit@0.23.0 && rm -rf /usr/local/cargo/registry
RUN git clone -q https://github.com/RustSec/advisory-db /advisory-db && git -C /advisory-db checkout -q 29d9e4e844651b31bd6068413007e75158cdb6e4
RUN rustup toolchain install 1.99.1 --profile minimal
RUN rustup component add rustfmt && ln -s 1.100.1-x86_64-unknown-linux-gnu /usr/local/rustup/toolchains/stable-x86_64-unknown-linux-gnu
ENV LANG=C.UTF-8
RUN useradd -m -u 1000 b && mkdir -p /w /ch /rh && chown b:b /w /ch /rh && chmod -R a+rX /advisory-db
