# PIL.ImageFont stand-in: SeedSigner's fonts, pre-rendered by tools/gen_fonts.py
# into frozen modules (ssfonts.<name>_<size>). Metrics follow Pillow 10.3 with
# libraqm so layouts match SeedSigner's own screens.
import struct

from . import _gfx

_cache = {}


def _key(name, size):
    return "%s_%d" % (name.replace("-", "_").replace("Font_Awesome_6_Free_Solid_900", "fa6"), size)


def _pixel(v):  # FreeType PIXEL(): 26.6 fixed point -> nearest whole pixel
    return (v + 32) >> 6


class FreeTypeFont:
    def __init__(self, name, size):
        mod = __import__("ssfonts." + _key(name, size), None, None, ["IDX"])
        self.path = name
        self.size = size
        self._asc = mod.ASC
        self._desc = mod.DESC
        self._idx = mod.IDX
        self._bbox = mod.BBOX
        self._bmp = mod.BMP
        self._kern = mod.KERN
        self._n = len(self._idx) // 16
        self._nk = len(self._kern) // 6

    # -- glyph lookup ---------------------------------------------------------
    def _find(self, cp):
        # No glyph cache: cached tuples created mid-session end up scattered through the
        # heap and fragment it (the board's main memory problem). Binary search is cheap.
        idx = self._idx
        lo, hi = 0, self._n - 1
        found = -1
        while lo <= hi:
            mid = (lo + hi) >> 1
            c = struct.unpack_from("<I", idx, mid * 16)[0]
            if c == cp:
                found = mid
                break
            if c < cp:
                lo = mid + 1
            else:
                hi = mid - 1
        if found < 0:
            if cp != 0x3F:
                return self._find(0x3F)  # '?' for missing glyphs
            g = (0, 0, 0, 0, 0, 0, 0, 0, 0, 0)
        else:
            _, off, w, h, ox, oy, adv, _a, _b = struct.unpack_from("<IIBBbbhbb", idx, found * 16)
            l, t, r, b = struct.unpack_from("<bbbb", self._bbox, found * 4)
            g = (off, w, h, ox, oy, adv, l, t, r, b)
        return g

    def _kern_of(self, a, b):
        if not self._nk:
            return 0
        k = self._kern
        target = (a << 16) | b
        lo, hi = 0, self._nk - 1
        while lo <= hi:
            mid = (lo + hi) >> 1
            ka, kb, v = struct.unpack_from("<HHh", k, mid * 6)
            c = (ka << 16) | kb
            if c == target:
                return v
            if c < target:
                lo = mid + 1
            else:
                hi = mid - 1
        return 0

    def _layout(self, text):
        """[(glyph, pen_px)], total advance in 26.6."""
        out = []
        pen = 0
        prev = None
        for ch in text:
            cp = ord(ch)
            if prev is not None:
                pen += self._kern_of(prev, cp)
            g = self._find(cp)
            out.append((g, _pixel(pen)))
            pen += g[5]
            prev = cp
        return out, pen

    # -- PIL API ----------------------------------------------------------------
    def getmetrics(self):
        return self._asc, self._desc

    def getlength(self, text, *args, **kwargs):
        if _gfx.text_measure is not None:
            return _gfx.text_measure(self._idx, self._kern, text)[0] / 64
        return self._layout(text)[1] / 64

    def _measure(self, text):
        """rp2350: (advance 26.6, ink box) - in C when the firmware has it (same rules as below)."""
        if _gfx.text_measure is not None:
            adv, l, t, r, b = _gfx.text_measure(self._idx, self._kern, text)
            return adv, (l, t, r, b)
        lay, adv = self._layout(text)
        return adv, self._ink_bbox(lay, adv)

    def _anchor_offset(self, anchor, lay, adv, bb):
        anchor = anchor or "la"
        h, v = anchor[0], anchor[1]
        if h == "l":
            ax = 0
        elif h == "m":
            ax = _pixel(adv // 2)
        elif h == "r":
            ax = _pixel(adv)
        else:
            raise ValueError("anchor " + anchor)
        if v == "s":
            ay = 0
        elif v == "a":
            ay = -self._asc
        elif v == "d":
            ay = self._desc
        elif v == "t":
            ay = bb[1]
        elif v == "b":
            ay = bb[3]
        elif v == "m":
            ay = (self._desc - self._asc) // 2
        else:
            raise ValueError("anchor " + anchor)
        return ax, ay

    def _ink_bbox(self, lay, adv):
        """Bounding box relative to the left baseline origin (anchor "ls")."""
        if not lay:
            return 0, 0, 0, 0
        l = t = 1 << 30
        r = b = -(1 << 30)
        for g, px in lay:
            if not (g[1] and g[2]):  # no ink (space): advance only
                continue
            gl = px + g[3]
            gt = g[4]
            if gl < l:
                l = gl
            if gl + g[1] > r:
                r = gl + g[1]
            if gt < t:
                t = gt
            if gt + g[2] > b:
                b = gt + g[2]
        if l > r:
            l = r = 0
            t = b = 0
        # Pillow measures the width from the origin to max(ink, advance)
        l = min(l, 0)
        r = max(r, _pixel(adv))
        return l, t, r, b

    def getbbox(self, text, mode="", direction=None, features=None, language=None,
                stroke_width=0, anchor=None):
        adv, bb = self._measure(text)
        ax, ay = self._anchor_offset(anchor, None, adv, bb)
        return bb[0] - ax, bb[1] - ay, bb[2] - ax, bb[3] - ay

    def draw(self, img, x, y, text, fg, anchor):
        """Render onto an Image at (x, y) with PIL anchor semantics. fg: 0xRRGGBB."""
        from . import _pal
        if not text:
            return
        adv, bb = self._measure(text)
        ax, ay = self._anchor_offset(anchor, None, adv, bb)
        ox = int(x) - ax
        oy = int(y) - ay
        buf, w, h = img._buf, img.width, img.height
        st = _gfx.stride(img)
        # Sample the background just outside the ink box (text sits on flat colour).
        bx0, by0, bx1, by1 = ox + bb[0] - 1, oy + bb[1] - 1, ox + bb[2], oy + bb[3]
        votes = {}
        for sx, sy in ((bx0, by0), (bx1, by0), (bx0, by1), (bx1, by1),
                       (bx0, (by0 + by1) // 2), (bx1, (by0 + by1) // 2)):
            if 0 <= sx < w and 0 <= sy < h:
                v = buf[sy * st + sx]
                votes[v] = votes.get(v, 0) + 1
        bg = 0
        if votes:
            best = -1
            for k, n in votes.items():
                if n > best:
                    bg, best = k, n
        ramp = _pal.ramp(fg, bg)
        bmp = self._bmp
        if _gfx.text_draw is not None:
            _gfx.text_draw(buf, st, h, w, ox, oy, self._idx, self._kern, bmp, text, ramp)
        else:
            for g, px in self._layout(text)[0]:
                if g[1] and g[2]:
                    _gfx.glyph(buf, st, h, ox + px + g[3], oy + g[4], bmp, g[0], g[1], g[2], ramp, w)
        img._touch(ox + bb[0], oy + bb[1], bb[2] - bb[0], bb[3] - bb[1])


def truetype(font=None, size=10, index=0, encoding="", layout_engine=None):
    # Accept a path or bare name ("…/OpenSans-Regular.ttf").
    name = font
    if "/" in name:
        name = name[name.rfind("/") + 1:]
    if "." in name:
        name = name[:name.rfind(".")]
    k = (name, size)
    f = _cache.get(k)
    if f is None:
        f = FreeTypeFont(name, size)
        _cache[k] = f
    return f


class Layout:
    BASIC = 0
    RAQM = 1
