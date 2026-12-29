# SPDX-License-Identifier: MIT
# cobol-mcp with every compiler and tool it can use, ready to run:
#
#   docker run -i --rm --network none ghcr.io/cobolverse/cobol-mcp
#
# Programs the tools run can then reach neither your files nor your network.
# (ferrobol's code generator needs a newer Rust than Ubuntu has.)
FROM rust:1.100-trixie AS ferrobol
# ferrobol, main 2026-12-20
ENV FERROBOL_REV=df4faefc7a58099d91de3d0aaebc856c2690804e
RUN git init -q /src && cd /src \
 && git fetch -q --depth 1 https://github.com/cobolverse/ferrobol $FERROBOL_REV \
 && git checkout -q FETCH_HEAD \
 && rm rust-toolchain.toml \
 && cargo build --release --locked \
 && install -m 755 target/release/ferrobol /usr/local/bin/ferrobol

FROM ubuntu:26.04
RUN apt-get update && apt-get install -y --no-install-recommends \
      ca-certificates git gnucobol3 gcobol-16 gcc libc6-dev rustc cargo \
      python3 \
 && rm -rf /var/lib/apt/lists/*
COPY --from=ferrobol /usr/local/bin/ferrobol /usr/local/bin/ferrobol
ENV CORN_HOME=/opt/corn PYTHONPATH=/opt/cobol-mcp PYTHONDONTWRITEBYTECODE=1
COPY cobol_mcp /opt/cobol-mcp/cobol_mcp
# Fetch and build the tools now, so the container needs no network later.
RUN CARGO_HOME=/tmp/cargo python3 -m cobol_mcp setup \
 && rm -rf /tmp/cargo \
 && find /opt/corn/tools -path '*/release/*' -type d \
      \( -name deps -o -name build -o -name .fingerprint \) \
      -prune -exec rm -rf {} + \
 && chmod -R a+rX /opt \
 && useradd --create-home cobol && mkdir /work && chown cobol /work
USER cobol
WORKDIR /work
ENTRYPOINT ["python3", "-m", "cobol_mcp"]
