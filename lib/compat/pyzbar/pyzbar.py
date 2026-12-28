# rp2350: pyzbar.pyzbar stand-in backed by quirc (see pyzbar/__init__.py).


class ZBarSymbol:
    QRCODE = 64


class Decoded:
    def __init__(self, data):
        self.data = data
        self.type = "QRCODE"


def decode(image, symbols=None, binary=False):
    """`image` is the camera frame wrapper from seedsigner/hardware/camera.py, which
    already ran quirc on it; return its payloads in pyzbar's shape."""
    results = getattr(image, "qr_results", None)
    if not results:
        return []
    return [Decoded(p) for p in results]
