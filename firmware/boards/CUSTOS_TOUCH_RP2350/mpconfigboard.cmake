# Custos-Touch: Waveshare RP2350-Touch-LCD-3.5 + SEC1210 smart card reader (RP2350B, 16MB flash, no PSRAM).
# Based on WEACTSTUDIO_RP2350B_CORE, which has the same flash layout.

set(PICO_NUM_GPIOS 48)

# The pico-sdk WeAct header matches this board's flash (W25Q-compatible, 16MB).
set(PICO_BOARD "weact_studio_rp2350b_core")

set(MICROPY_FROZEN_MANIFEST ${MICROPY_BOARD_DIR}/manifest.py)

if(NOT DEFINED MICROPY_HW_FLASH_STORAGE_BYTES)
    set(MICROPY_HW_FLASH_STORAGE_BYTES 12582912)  # 16MB - 4MB for firmware (frozen SeedSigner UI + fonts)
endif()
