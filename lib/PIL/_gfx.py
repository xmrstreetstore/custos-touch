# Pixel primitives: the firmware's C `gfx` module on the board, a slow pure
# Python copy elsewhere (host-side tests render the same pixels).
try:
    from gfx import glyph, paste, scale, fill  # noqa: F401
except ImportError:
    pass
# rp2350 (2026-11-24): rounded-rectangle corners and text layout in C; callers fall back to their
# Python code when the firmware doesn't have them (None).
try:
    from gfx import spans, ring, rrect, text_measure, text_draw  # noqa: F401
except ImportError:
    spans = ring = rrect = text_measure = text_draw = None
try:
    glyph
except NameError:

    def glyph(dst, dw, dh, x0, y0, src, off, gw, gh, ramp, cw=None):
        cw = dw if cw is None else cw
        stride = (gw + 1) >> 1
        for gy in range(gh):
            y = y0 + gy
            if y < 0 or y >= dh:
                continue
            row = off + gy * stride
            base = y * dw
            for gx in range(gw):
                x = x0 + gx
                if x < 0 or x >= cw:
                    continue
                a = src[row + (gx >> 1)]
                a = (a & 0x0F) if gx & 1 else (a >> 4)
                if a:
                    dst[base + x] = ramp[a]

    def paste(dst, dw, dh, x0, y0, src, sw, sh, key, cw=None):
        cw = dw if cw is None else cw
        xa = -x0 if x0 < 0 else 0
        xb = cw - x0 if x0 + sw > cw else sw
        if xb <= xa:
            return
        for j in range(sh):
            y = y0 + j
            if y < 0 or y >= dh:
                continue
            s = j * sw
            d = y * dw + x0
            if key < 0:
                dst[d + xa:d + xb] = src[s + xa:s + xb]
            else:
                for i in range(xa, xb):
                    v = src[s + i]
                    if v != key:
                        dst[d + i] = v

    def scale(dst, dw, dh, src, sw, sh):
        o = 0
        for j in range(dh):
            sr = ((2 * j + 1) * sh // (2 * dh)) * sw
            for i in range(dw):
                dst[o] = src[sr + (2 * i + 1) * sw // (2 * dw)]
                o += 1

    def fill(dst, dw, dh, x, y, w, h, v, cw=None):
        cw = dw if cw is None else cw
        if x < 0:
            w += x
            x = 0
        if y < 0:
            h += y
            y = 0
        if x + w > cw:
            w = cw - x
        if y + h > dh:
            h = dh - y
        if w <= 0 or h <= 0:
            return
        row = bytes((v,)) * w
        for j in range(h):
            d = (y + j) * dw + x
            dst[d:d + w] = row



def stride(im):
    """Row stride of an image buffer (differs from width for _Window views)."""
    return getattr(im, "_st", None) or im.width
