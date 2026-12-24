FROM rust:1.99.1-bookworm
RUN apt-get update && apt-get install -y --no-install-recommends python3 cmake clang && rm -rf /var/lib/apt/lists/*
RUN cargo install --locked cargo-audit@0.23.0 && rm -rf /usr/local/cargo/registry
RUN git clone -q https://github.com/RustSec/advisory-db /advisory-db && git -C /advisory-db checkout -q 29d9e4e844651b31bd6068413007e75158cdb6e4
ENV LANG=C.UTF-8
RUN useradd -m -u 1000 b && mkdir /w /cache && chown -R b:b /w /cache /advisory-db
USER b
