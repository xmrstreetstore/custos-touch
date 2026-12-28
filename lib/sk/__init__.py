# SeedKeeper smart card support for the RP2350 board (2026-11-24).
#
#   sec1210.py     Microchip SEC1210 reader on a UART: CCID messages in the ROM's serial framing
#                  (port of libccid 1.7.1 src/ccid_serial.c, reader "SEC1210URT", LGPL-2.1+)
#   t1.py          ATR parsing and the card transmission protocol (T=1 blocks / T=0), which the
#                  SEC1210 leaves to the host (it is a TPDU-level reader, dwFeatures 0x000100B2)
#   seedkeeper.py  Satochip SeedKeeper applet: secure channel, PIN, secret list/export, after
#                  pysatochip 0.6a (LGPL) and Custos OS's helpers/seedkeeper.py
#
# Upstream versions: see THIRD_PARTY.md. Test use only.
