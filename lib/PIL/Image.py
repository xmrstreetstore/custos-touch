# PIL.Image stand-in for the board: 8-bit palette images (see _pal.py).
# Implements the subset SeedSigner's GUI uses.
from . import _pal, _gfx

NEAREST = 0
LANCZOS = 1
BICUBIC = 3
BILINEAR = 2
BOX = 4
HAMMING = 5


class Resampling:
    NEAREST = 0
    LANCZOS = 1
    BILINEAR = 2
    BICUBIC = 3
    BOX = 4
    HAMMING = 5


class Transpose:
    FLIP_LEFT_RIGHT = 0
    FLIP_TOP_BOTTOM = 1
    ROTATE_90 = 2
    ROTATE_180 = 3
    ROTATE_270 = 4


# Scratch arena for temporary images. The board's heap fragments into small blocks,
# so a 10KB temp image can fail with 140KB free. When the heap can't supply a block,
# images come from this arena (reserved at boot), which is reset each time a screen
# finishes (BaseScreen.display()).
_arena = None
_arena_top = 0


def reserve_scratch(nbytes):
    global _arena
    _arena = bytearray(nbytes)


def scratch_reset():
    global _arena_top
    _arena_top = 0


def scratch_mark():
    return _arena_top


def scratch_release(mark):
    """Free everything taken from the arena since `mark` (LIFO; for transient buffers)."""
    global _arena_top
    if mark <= _arena_top:
        _arena_top = mark


def _alloc(n):
    global _arena_top
    try:
        return bytearray(n)
    except MemoryError:
        if _arena is None or _arena_top + n > len(_arena):
            raise
        mv = memoryview(_arena)[_arena_top:_arena_top + n]
        _arena_top += (n + 3) & ~3
        _gfx.fill(mv, n, 1, 0, 0, n, 1, 0)  # zero it, like a fresh bytearray
        return mv


class Image:
    # rp2350 (2026-11-24): changed rectangles [x0, y0, x1, y1) since the last display push, or None when
    # not tracked. Only the display canvas is tracked (Renderer.show_image), so in-screen updates (a
    # tapped button, a key) send just those rectangles instead of the whole 320x480 frame.
    _dirty = None

    def __init__(self, mode, size, buf=None):
        self.mode = mode
        self.width = int(size[0])
        self.height = int(size[1])
        self._buf = buf if buf is not None else _alloc(self.width * self.height)

    def _touch(self, x, y, w, h):
        """Record that rect (x, y, w, h) changed. Keeps at most 4 rects (nearby ones merge)."""
        d = self._dirty
        if d is None:
            return
        x1, y1 = x + w, y + h
        if x < 0:
            x = 0
        if y < 0:
            y = 0
        if x1 > self.width:
            x1 = self.width
        if y1 > self.height:
            y1 = self.height
        if x1 <= x or y1 <= y:
            return
        for r in d:
            if x <= r[2] + 16 and r[0] - 16 <= x1 and y <= r[3] + 16 and r[1] - 16 <= y1:
                if x < r[0]:
                    r[0] = x
                if y < r[1]:
                    r[1] = y
                if x1 > r[2]:
                    r[2] = x1
                if y1 > r[3]:
                    r[3] = y1
                return
        if len(d) < 4:
            d.append([x, y, x1, y1])
            return
        r = d[0]
        for q in d[1:] + [[x, y, x1, y1]]:
            r[0] = min(r[0], q[0])
            r[1] = min(r[1], q[1])
            r[2] = max(r[2], q[2])
            r[3] = max(r[3], q[3])
        del d[1:]

    @property
    def size(self):
        return (self.width, self.height)

    def copy(self):
        im = Image(self.mode, self.size)
        im._buf[:] = self._buf
        return im

    def convert(self, mode=None, *args, **kwargs):
        im = self.copy()
        if mode:
            im.mode = mode
        return im

    def filter(self, f):
        return self

    def getpixel(self, xy):
        return _pal.rgb_of(self._buf[int(xy[1]) * self.width + int(xy[0])])

    def putpixel(self, xy, color):
        x, y = int(xy[0]), int(xy[1])
        if 0 <= x < self.width and 0 <= y < self.height:
            self._buf[y * self.width + x] = _pal.color_index(color, self.mode)
            self._touch(x, y, 1, 1)

    def crop(self, box):
        # Lazy: `canvas.paste(img.crop(box), xy)` is common and would otherwise need a
        # second large buffer. The pixels are copied only if the crop is used otherwise.
        x0, y0, x1, y1 = (int(v) for v in box)
        return _CropView(self, x0, y0, max(0, x1 - x0), max(0, y1 - y0))

    def paste(self, im, box=None, mask=None):
        if box is None:
            box = (0, 0)
        x, y = int(box[0]), int(box[1])
        if not isinstance(im, Image):
            # paste(colour, box): fill
            if len(box) == 4:
                w, h = int(box[2]) - x, int(box[3]) - y
            else:
                w, h = self.width - x, self.height - y
            _gfx.fill(self._buf, _gfx.stride(self), self.height, x, y, w, h, _pal.color_index(im, self.mode), self.width)
            self._touch(x, y, w, h)
            return
        self._touch(x, y, im.width, im.height)
        key = _pal.TRANSPARENT if (mask is not None or im.mode in ("RGBA", "LA")) else -1
        if hasattr(im, "paste_into"):
            im.paste_into(self, x, y)  # e.g. lazily drawn QR codes
            return
        if isinstance(im, _CropView) and im._mat is None:
            im._paste_into(self, x, y, key)
            return
        _gfx.paste(self._buf, _gfx.stride(self), self.height, x, y, im._buf, im.width, im.height, key, self.width)

    def alpha_composite(self, im, dest=(0, 0), source=(0, 0)):
        self._touch(int(dest[0]), int(dest[1]), im.width, im.height)
        _gfx.paste(self._buf, _gfx.stride(self), self.height, int(dest[0]), int(dest[1]),
                   im._buf, im.width, im.height, _pal.TRANSPARENT, self.width)

    def resize(self, size, resample=None, box=None, reducing_gap=None):
        w, h = int(size[0]), int(size[1])
        out = Image(self.mode, (w, h))
        if w and h and self.width and self.height:
            _gfx.scale(out._buf, w, h, self._buf, self.width, self.height)
        return out

    def transpose(self, method):
        w, h = self.width, self.height
        src = self._buf
        if method == Transpose.FLIP_LEFT_RIGHT:
            out = Image(self.mode, (w, h))
            for y in range(h):
                row = src[y * w:(y + 1) * w]
                out._buf[y * w:(y + 1) * w] = bytes(reversed(row))
            return out
        if method == Transpose.FLIP_TOP_BOTTOM:
            out = Image(self.mode, (w, h))
            for y in range(h):
                out._buf[(h - 1 - y) * w:(h - y) * w] = src[y * w:(y + 1) * w]
            return out
        if method == Transpose.ROTATE_180:
            out = Image(self.mode, (w, h), bytearray(reversed(src)))
            return out
        out = Image(self.mode, (h, w))
        d = out._buf
        for y in range(h):
            for x in range(w):
                v = src[y * w + x]
                if method == Transpose.ROTATE_90:  # counter-clockwise
                    d[(w - 1 - x) * h + y] = v
                else:  # ROTATE_270
                    d[x * h + (h - 1 - y)] = v
        return out

    def rotate(self, angle, *args, **kwargs):
        a = int(angle) % 360
        if a == 0:
            return self.copy()
        if a == 90:
            return self.transpose(Transpose.ROTATE_90)
        if a == 180:
            return self.transpose(Transpose.ROTATE_180)
        if a == 270:
            return self.transpose(Transpose.ROTATE_270)
        raise ValueError("rotate: multiples of 90 only")

    def thumbnail(self, size, *args, **kwargs):
        pass

    def getbbox(self):
        # Box of pixels that are not the (0,0) background / transparent
        bg = self._buf[0] if self.mode not in ("RGBA", "LA") else _pal.TRANSPARENT
        w = self.width
        x0 = y0 = 1 << 30
        x1 = y1 = -1
        for y in range(self.height):
            row = self._buf[y * w:(y + 1) * w]
            for x in range(w):
                if row[x] != bg:
                    if x < x0:
                        x0 = x
                    if x > x1:
                        x1 = x
                    if y < y0:
                        y0 = y
                    y1 = y
        if x1 < 0:
            return None
        return (x0, y0, x1 + 1, y1 + 1)

    def save(self, *args, **kwargs):
        raise NotImplementedError("Image.save")


class _Window(Image):
    """A rectangle of another image's buffer (rows keep the parent's stride). Drawing
    into it is clipped to the rectangle; used to paste crops of recorded images
    without a temp buffer."""
    def __init__(self, parent, x, y, w, h):
        self.mode = parent.mode
        st = _gfx.stride(parent)
        self._st = st
        self._x = x  # position in the parent
        self._y = y
        self._parent = parent
        self.width = w
        self.height = h
        self._buf = memoryview(parent._buf)[y * st + x:]

    def _touch(self, x, y, w, h):
        # rp2350: changes in the window are changes in its parent (the canvas)
        x0, y0 = max(x, 0), max(y, 0)
        x1, y1 = min(x + w, self.width), min(y + h, self.height)
        if x1 > x0 and y1 > y0:
            self._parent._touch(x0 + self._x, y0 + self._y, x1 - x0, y1 - y0)

    @classmethod
    def of(cls, parent, x, y, w, h):
        """Window for rect (x, y, w, h) of parent, clipped to it; None if empty."""
        x0, y0 = max(0, x), max(0, y)
        x1, y1 = min(parent.width, x + w), min(parent.height, y + h)
        if x1 <= x0 or y1 <= y0:
            return None
        return cls(parent, x0, y0, x1 - x0, y1 - y0)


class _CropView(Image):
    """A crop that references its source until it's needed as a real image."""
    def __init__(self, src, x0, y0, w, h):
        self.mode = src.mode
        self.width = w
        self.height = h
        self._src = src
        self._x0 = x0
        self._y0 = y0
        self._mat = None

    @property
    def _buf(self):
        if self._mat is None:
            w, h = self.width, self.height
            buf = _alloc(w * h)
            if w and h:
                src = self._src
                _gfx.paste(buf, w, h, -self._x0, -self._y0, src._buf, src.width, src.height, -1)
            self._mat = buf
        return self._mat

    def _paste_into(self, dst, x, y, key):
        src = self._src
        if getattr(src, "_ops", None) is not None or (hasattr(src, "paste_into") and getattr(src, "_mat", 1) is None):
            # Recorded/lazy source: render just the cropped window into a crop-sized
            # buffer (replay clips to it), then paste that.
            # Recorded/lazy source: replay it into a clipped window of dst (no buffer)
            win = _Window.of(dst, x, y, self.width, self.height)
            if win is not None:
                src.paste_into(win, x - win._x - self._x0, y - win._y - self._y0)
            return
        sb, sw, sh = src._buf, src.width, src.height
        for j in range(self.height):
            sy = self._y0 + j
            dy = y + j
            if sy < 0 or sy >= sh or dy < 0 or dy >= dst.height:
                continue
            sx0 = self._x0
            dx = x
            n = self.width
            if sx0 < 0:
                dx -= sx0
                n += sx0
                sx0 = 0
            if sx0 + n > sw:
                n = sw - sx0
            if n <= 0:
                continue
            row = memoryview(sb)[sy * sw + sx0:sy * sw + sx0 + n]
            _gfx.paste(dst._buf, _gfx.stride(dst), dst.height, dx, dy, row, n, 1, key, dst.width)


_reserved = None


def reserve(size, buf=None):
    """Allocate the buffer for the next new() of this size now, while the heap is
    still unfragmented (the board's 150KB display canvas), or hand over an existing
    buffer (the QR decoder's image buffer, shared with the canvas)."""
    global _reserved
    n = int(size[0]) * int(size[1])
    if buf is None:
        buf = bytearray(n)
    elif len(buf) < n:
        raise ValueError("reserve: buffer too small")
    _reserved = (int(size[0]), int(size[1]), memoryview(buf)[:n])


# Images larger than this are created as recordings (see _Recorded)
RECORD_THRESHOLD = 4096


class _Recorded(Image):
    """A large temp image that records drawing instead of holding pixels. Pasting it
    replays the drawing straight onto the destination, so SeedSigner's pattern of
    'draw a panel into a temp image, then paste it' needs no big buffer. Reading the
    pixels (`_buf`) materialises it."""
    def __init__(self, mode, size, color):
        self.mode = mode
        self.width = int(size[0])
        self.height = int(size[1])
        self._color = color
        self._ops = []
        self._mat = None

    @property
    def _buf(self):
        if self._mat is None:
            buf = _alloc(self.width * self.height)
            tmp = Image(self.mode, self.size, buf)
            self._replay(tmp, 0, 0)
            self._mat = buf
            self._ops = None
        return self._mat

    def _replay(self, dst, x, y):
        from . import ImageDraw
        if self.mode in ("RGBA", "LA") and (self._color == 0 or self._color is None):
            pass  # transparent background
        else:
            _gfx.fill(dst._buf, _gfx.stride(dst), dst.height, x, y, self.width, self.height,
                      _pal.color_index(self._color, self.mode), dst.width)
        d = ImageDraw.ImageDraw(dst)
        for op in self._ops:
            if op[0] == "paste":
                _, im, box, mask = op
                dst.paste(im, (x + int(box[0]), y + int(box[1])), mask)
            else:
                name, args, kw = op
                a, k = ImageDraw._offset_args(name, args, kw, x, y)
                getattr(d, name)(*a, **k)

    def paste_into(self, dst, x, y):
        if self._mat is not None:
            Image.paste(dst, Image(self.mode, self.size, self._mat), (x, y),
                        True if self.mode in ("RGBA", "LA") else None)
        else:
            self._replay(dst, x, y)

    def paste(self, im, box=None, mask=None):
        if self._mat is None:
            if not isinstance(im, Image):
                from . import ImageDraw
                b = box or (0, 0, self.width, self.height)
                if len(b) == 2:
                    b = (b[0], b[1], self.width, self.height)
                self._ops.append(("rectangle", ((b[0], b[1], b[2] - 1, b[3] - 1),), {"fill": im}))
                return
            self._ops.append(("paste", im, box or (0, 0), mask))
            return
        Image.paste(self, im, box, mask)

    def resize(self, size, resample=None, box=None, reducing_gap=None):
        if int(size[0]) == self.width and int(size[1]) == self.height:
            return self
        return Image.resize(self, size, resample)

    def filter(self, f):
        return self

    def convert(self, mode=None, *args, **kwargs):
        return self


def new_canvas(mode, size):
    """A real pixel buffer (never a recording): the reserved one if it matches."""
    if _reserved is not None and _reserved[0] == int(size[0]) and _reserved[1] == int(size[1]):
        return new(mode, size)
    return Image(mode, size)


def new(mode, size, color=0):
    global _reserved
    if _reserved is not None and _reserved[0] == int(size[0]) and _reserved[1] == int(size[1]):
        im = Image(mode, size, _reserved[2])
        _reserved = None
        if color:
            im.paste(color)
        else:
            _gfx.fill(im._buf, im.width, im.height, 0, 0, im.width, im.height, 0)
        return im
    if int(size[0]) * int(size[1]) > RECORD_THRESHOLD:
        return _Recorded(mode, size, color)
    im = Image(mode, size)
    if mode in ("RGBA", "LA") and (color == 0 or color is None):
        v = _pal.TRANSPARENT
    else:
        v = _pal.color_index(color, mode)
    if v:
        _gfx.fill(im._buf, im.width, im.height, 0, 0, im.width, im.height, v)
    return im


def alpha_composite(im1, im2):
    out = im1.copy()
    out.alpha_composite(im2)
    return out


def open(fp, *args, **kwargs):
    raise OSError("Image.open is not available on the board: %r" % (fp,))
