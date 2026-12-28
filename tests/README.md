# Tests

## On a PC

These run the real screens under MicroPython's unix port, built with this project's C modules. In the build container
(see `../build.sh`), from the repository root:

```sh
make -C deps/micropython/ports/unix submodules
make -C deps/micropython/mpy-cross
make -C deps/micropython/ports/unix USER_C_MODULES=$PWD/firmware/cmodules \
  MICROPY_PY_BTREE=0 MICROPY_PY_FFI=0 MICROPY_SSL_MBEDTLS=1 CFLAGS_EXTRA=-Wno-error

MPY=deps/micropython/ports/unix/build-standard/micropython
export MICROPYPATH=lib/compat:lib:.:firmware/boards/CUSTOS_TOUCH_RP2350
mkdir -p out/t
$MPY -X heapsize=64M tests/pin_screen_host.py out/t        # touch keyboard, PIN and passphrase entry
$MPY -X heapsize=64M tests/seedkeeper_save_host.py out/t   # save and load on a simulated SeedKeeper card
$MPY -X heapsize=8M tests/power_off_host.py out/t          # power menu
$MPY -X heapsize=8M tests/ssapp_host.py out/t seed 160,250 # the app: tap x,y ... and save each screen
```

## On the board

`python3 tools/mpy.py run tests/test_device_crypto.py` checks the crypto modules (Linux, over USB).
`tests/lean_board_scan.py` runs scan, review and sign with a simulated camera; first copy its transaction with
`python3 tools/mpy.py put tests/data/seedsigner_single_sig.psbt.b64 seedsigner_single_sig.psbt.b64`.
Only use test seeds. Run `python3 tools/mpy.py reset` afterwards.
