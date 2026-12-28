# Shared 256-colour palette for the 8-bit canvas (PIL stand-in for the board).
# Every Image holds palette indexes; the display converts them to RGB565.
# Anti-aliased text blends a foreground over a background through "ramps":
# 8 blend levels per (fg, bg) pair, allocated on demand.

TRANSPARENT = 255  # reserved: empty pixels of "RGBA" images

_rgb = bytearray(256 * 3)
PAL565 = bytearray(512)  # big-endian RGB565 per index, for gfx.pal565/rect565
_lookup = {}
_n = 0
_ramps = {}

NAMED = {
    "black": 0x000000, "white": 0xFFFFFF, "red": 0xFF0000, "green": 0x008000,
    "blue": 0x0000FF, "orange": 0xFFA500, "yellow": 0xFFFF00, "grey": 0x808080,
    "gray": 0x808080, "lime": 0x00FF00, "cyan": 0x00FFFF, "magenta": 0xFF00FF,
    "purple": 0x800080, "pink": 0xFFC0CB, "brown": 0xA52A2A, "darkgrey": 0xA9A9A9,
    "lightgrey": 0xD3D3D3, "darkgray": 0xA9A9A9, "lightgray": 0xD3D3D3,
    "darkorange": 0xFF8C00, "gold": 0xFFD700, "silver": 0xC0C0C0, "navy": 0x000080,
    "darkred": 0x8B0000, "darkgreen": 0x006400, "darkblue": 0x00008B, "olive": 0x808000,
    "teal": 0x008080, "maroon": 0x800000, "orangered": 0xFF4500, "dimgray": 0x696969,
    "dimgrey": 0x696969, "transparent": None,
}


def _set(i, c):
    r, g, b = (c >> 16) & 0xFF, (c >> 8) & 0xFF, c & 0xFF
    _rgb[3 * i] = r
    _rgb[3 * i + 1] = g
    _rgb[3 * i + 2] = b
    v = ((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (b >> 3)
    PAL565[2 * i] = v >> 8
    PAL565[2 * i + 1] = v & 0xFF


def rgb_of(i):
    return (_rgb[3 * i] << 16) | (_rgb[3 * i + 1] << 8) | _rgb[3 * i + 2]


def parse(color, mode="RGB"):
    """Colour spec (PIL style) -> 0xRRGGBB int, or None for fully transparent."""
    if color is None:
        return 0
    if isinstance(color, str):
        if color[0] == "#":
            h = color[1:]
            if len(h) == 3:
                h = h[0] * 2 + h[1] * 2 + h[2] * 2
            if len(h) == 8:  # #RRGGBBAA
                if int(h[6:8], 16) == 0:
                    return None
                h = h[:6]
            return int(h, 16)
        c = NAMED[color.lower()]
        return c
    if isinstance(color, int):
        if mode in ("L", "1"):
            return color * 0x010101
        return color
    if isinstance(color, (tuple, list)):
        if len(color) == 4 and color[3] == 0:
            return None
        if len(color) == 1:
            return color[0] * 0x010101
        return (color[0] << 16) | (color[1] << 8) | color[2]
    raise ValueError("colour %r" % (color,))


def index(c):
    """0xRRGGBB -> palette index (allocates; nearest match when full)."""
    global _n
    i = _lookup.get(c)
    if i is not None:
        return i
    if _n < TRANSPARENT:
        i = _n
        _n += 1
        _set(i, c)
        _lookup[c] = i
        return i
    r, g, b = (c >> 16) & 0xFF, (c >> 8) & 0xFF, c & 0xFF
    best, bd = 0, 1 << 30
    for j in range(TRANSPARENT):
        dr = _rgb[3 * j] - r
        dg = _rgb[3 * j + 1] - g
        db = _rgb[3 * j + 2] - b
        d = dr * dr + dg * dg + db * db
        if d < bd:
            best, bd = j, d
    _lookup[c] = best
    return best


_str_idx = {}  # rp2350: colour string -> palette index (the UI uses a few dozen constant strings)


def color_index(color, mode="RGB"):
    if isinstance(color, str):
        i = _str_idx.get(color)
        if i is not None:
            return i
        c = parse(color, mode)
        i = TRANSPARENT if c is None else index(c)
        if len(_str_idx) < 64:
            _str_idx[color] = i
        return i
    c = parse(color, mode)
    if c is None:
        return TRANSPARENT
    return index(c)


def ramp(fg, bg_i):
    """16-entry alpha -> index map blending fg (0xRRGGBB) over palette index bg_i."""
    key = (fg << 8) | bg_i
    r = _ramps.get(key)
    if r is not None:
        return r
    r = bytearray(16)
    r[0] = bg_i
    if bg_i == TRANSPARENT:
        # Text on a transparent image: no background to blend with.
        fi = index(fg)
        for a in range(1, 16):
            r[a] = fi if a >= 6 else TRANSPARENT
    else:
        bg = rgb_of(bg_i)
        fr, fgc, fb = (fg >> 16) & 0xFF, (fg >> 8) & 0xFF, fg & 0xFF
        br, bgc, bb = (bg >> 16) & 0xFF, (bg >> 8) & 0xFF, bg & 0xFF
        levels = {}
        for a in range(1, 16):
            lv = (a * 7 + 7) // 15  # 1..7
            i = levels.get(lv)
            if i is None:
                c = ((br + (fr - br) * lv // 7) << 16) | ((bgc + (fgc - bgc) * lv // 7) << 8) | (bb + (fb - bb) * lv // 7)
                i = index(c)
                levels[lv] = i
            r[a] = i
    r = bytes(r)
    _ramps[key] = r
    return r


index(0x000000)  # index 0 is black
_set(TRANSPARENT, 0x000000)
