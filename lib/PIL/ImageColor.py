# PIL.ImageColor stand-in.
from . import _pal


def getrgb(color):
    c = _pal.parse(color)
    if c is None:
        return (0, 0, 0, 0)
    return ((c >> 16) & 0xFF, (c >> 8) & 0xFF, c & 0xFF)
