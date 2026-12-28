# `base64` stand-in built on binascii (MicroPython).
import binascii


def b64encode(s, altchars=None):
    return binascii.b2a_base64(s)[:-1]  # drop trailing newline


def b64decode(s, altchars=None, validate=False):
    if isinstance(s, str):
        s = s.encode("ascii")
    if validate:
        for c in s:
            if not (48 <= c <= 57 or 65 <= c <= 90 or 97 <= c <= 122 or c in b"+/="):
                raise binascii.Error("Non-base64 digit found")
    return binascii.a2b_base64(s)


standard_b64encode = b64encode
standard_b64decode = b64decode


_B32 = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567"


def b32encode(s):
    out = []
    bits = 0
    acc = 0
    for b in s:
        acc = (acc << 8) | b
        bits += 8
        while bits >= 5:
            bits -= 5
            out.append(_B32[(acc >> bits) & 31])
    if bits:
        out.append(_B32[(acc << (5 - bits)) & 31])
    while len(out) % 8:
        out.append("=")
    return "".join(out).encode()


def b32decode(s, casefold=False):
    if isinstance(s, (bytes, bytearray)):
        s = s.decode()
    s = s.rstrip("=")
    if casefold:
        s = s.upper()
    out = bytearray()
    acc = 0
    bits = 0
    for ch in s:
        v = _B32.find(ch)
        if v < 0:
            raise ValueError("Non-base32 digit found")
        acc = (acc << 5) | v
        bits += 5
        if bits >= 8:
            bits -= 8
            out.append((acc >> bits) & 0xFF)
    return bytes(out)
