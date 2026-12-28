#
# crc32.py
#
# Copyright © 2020 Foundation Devices, Inc.
# Licensed under the "BSD-2-Clause Plus Patent License"
#

from .constants import MAX_UINT32

def bit_length(n):
    return len(bin(abs(n))) - 2

TABLE = None

def crc32(buf):
    if _crc32_c is not None:
        return _crc32_c(buf) & 0xFFFFFFFF  # rp2350: binascii's C implementation
    return _crc32_py(buf)


try:
    from binascii import crc32 as _crc32_c  # rp2350
    if _crc32_c(b"123456789") & 0xFFFFFFFF != 0xCBF43926:
        _crc32_c = None
except ImportError:
    _crc32_c = None


def _crc32_py(buf):
    # Lazily instantiate CRC table
    global TABLE
    if TABLE == None:
        TABLE = [None] * (256 * 4)

        for i in range(256):
            c = i
            for j in range(8):
                c = (c >> 1) if (c % 2 == 0) else (0xEDB88320 ^ (c >> 1))

            TABLE[i] = c

    crc = MAX_UINT32 & ~0
    for byte in buf:
        crc = (crc >> 8) ^ TABLE[(crc ^ byte) & 0xFF]

    return MAX_UINT32 & ~crc

def crc32n(buf):
    n = crc32(buf)
    return n.to_bytes((bit_length(n) + 7) // 8, 'big')
