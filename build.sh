#!/bin/sh
# Build the Custos Touch firmware in Docker -> out/custos-touch.uf2
set -e
cd "$(dirname "$0")"
IMAGE=${IMAGE:-custos-touch-build}
JOBS=${JOBS:-4}
test -f deps/micropython/py/mpconfig.h && test -f deps/secp256k1/src/secp256k1.c || git submodule update --init
if [ "$IMAGE" = custos-touch-build ]; then docker build -t "$IMAGE" - < Dockerfile; fi
mkdir -p out
docker run --rm -v "$PWD":/w -w /w -e HOME=/tmp -u "$(id -u):$(id -g)" "$IMAGE" sh -ec "
  git config --global --add safe.directory '*'
  ARGS='BOARD=CUSTOS_TOUCH_RP2350 BOARD_DIR=/w/firmware/boards/CUSTOS_TOUCH_RP2350 BUILD=build-custos'
  make -C deps/micropython/ports/rp2 \$ARGS submodules
  make -C deps/micropython/mpy-cross -j$JOBS
  make -C deps/micropython/ports/rp2 -j$JOBS \$ARGS USER_C_MODULES=/w/firmware/cmodules/micropython.cmake
  cp deps/micropython/ports/rp2/build-custos/firmware.uf2 out/custos-touch.uf2"
sha256sum out/custos-touch.uf2
