# `zlib` stand-in (decompressobj only, as BBQr uses) on MicroPython's deflate.
import io
import deflate


class _Decompress:
    def __init__(self, wbits):
        self._fmt = deflate.RAW if wbits < 0 else (deflate.GZIP if wbits > 15 else deflate.ZLIB)
        self._wbits = abs(wbits) if wbits < 0 else (wbits & 15)
        self._data = b""

    def decompress(self, data):
        self._data += data
        return b""

    def flush(self, *args):
        d = deflate.DeflateIO(io.BytesIO(self._data), self._fmt, self._wbits)
        out = d.read()
        self._data = b""
        return out


def decompressobj(wbits=15):
    return _Decompress(wbits)


def decompress(data, wbits=15):
    z = _Decompress(wbits)
    z.decompress(data)
    return z.flush()
