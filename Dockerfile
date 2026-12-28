# Toolchain for build.sh
FROM debian:bookworm
RUN apt-get update && apt-get install -y --no-install-recommends \
      gcc-arm-none-eabi libnewlib-arm-none-eabi libstdc++-arm-none-eabi-newlib \
      cmake make gcc g++ python3 git ca-certificates pkg-config \
    && rm -rf /var/lib/apt/lists/*
