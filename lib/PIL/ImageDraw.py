# PIL.ImageDraw stand-in for the board (subset used by SeedSigner's GUI).
# Coordinates follow Pillow: rectangle/ellipse boxes are inclusive.
from . import _pal, _gfx, _ellipse


def _box(xy):
    if len(xy) == 2:  # ((x0, y0), (x1, y1))
        (x0, y0), (x1, y1) = xy
    else:
        x0, y0, x1, y1 = xy
    return int(round(x0)), int(round(y0)), int(round(x1)), int(round(y1))


def _points(xy):
    if not xy:
        return []
    if isinstance(xy[0], (tuple, list)):
        return [(int(round(p[0])), int(round(p[1]))) for p in xy]
    return [(int(round(xy[i])), int(round(xy[i + 1]))) for i in range(0, len(xy), 2)]


# rp2350: half circles (start, end) -> the starts of their two quarters
_HALVES = {(90, 270): (90, 180), (270, 90): (270, 0), (180, 0): (180, 270), (0, 180): (0, 90)}


def _quarters(s, e):
    """rounded_rectangle corner parts as quarter circles: a half circle (full_x/full_y) is two quarters."""
    h = _HALVES.get((s % 360, e % 360))
    return ((h[0], h[0] + 90), (h[1], h[1] + 90)) if h else ((s, e),)


class ImageDraw:
    def __init__(self, im, mode=None):
        self.im = im
        self.mode = im.mode

    # -- helpers ----------------------------------------------------------------
    def _ink(self, color):
        if color is None:
            return None
        return _pal.color_index(color, self.mode)

    def _fill(self, x, y, w, h, v):
        im = self.im
        _gfx.fill(im._buf, _gfx.stride(im), im.height, x, y, w, h, v, im.width)
        im._touch(x, y, w, h)

    def _spans(self, x0, y0, n, r0, r1, xa, xb, v):
        """rp2350: rows r0..r1 of Pillow's filled circle in the n x n box at (x0, y0), clipped to
        xa..xb (relative) - in C. False when the C helper or the table entry isn't there."""
        if _gfx.spans is None or not 1 <= n <= _ellipse.N:
            return False
        im = self.im
        _gfx.spans(im._buf, _gfx.stride(im), im.height, x0, y0, _ellipse.SPANS, _ellipse.OFFS[n - 1],
                   r0, r1, xa, xb, v, im.width)
        im._touch(x0, y0, n, n)
        return True

    def _hspan(self, x0, x1, y, v):
        if x1 >= x0:
            self._fill(x0, y, x1 - x0 + 1, 1, v)

    def _ellipse_spans(self, x0, y0, x1, y1):
        """Yield (y, first_x, last_x) of Pillow's filled ellipse in the box."""
        w, h = x1 - x0 + 1, y1 - y0 + 1
        if w == h and 1 <= w <= _ellipse.N:
            sp = _ellipse.SPANS
            o = _ellipse.OFFS[w - 1]
            for r in range(h):
                a, b = sp[o + 2 * r], sp[o + 2 * r + 1]
                if a != 255:
                    yield y0 + r, x0 + a, x0 + b
            return
        # Fallback (non-circular boxes): geometric ellipse
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        rx, ry = w / 2, h / 2
        for r in range(h):
            dy = (y0 + r + 0.5 - (cy + 0.5)) / ry
            t = 1 - dy * dy
            if t < 0:
                continue
            hw = rx * t ** 0.5
            a = int(cx + 0.5 - hw + 0.5)
            b = int(cx + 0.5 + hw - 0.5)
            if b >= a:
                yield y0 + r, a, b

    # -- PIL API ----------------------------------------------------------------
    def rectangle(self, xy, fill=None, outline=None, width=1):
        x0, y0, x1, y1 = _box(xy)
        if x1 < x0 or y1 < y0:
            return
        f = self._ink(fill)
        o = self._ink(outline)
        if f is not None:
            self._fill(x0, y0, x1 - x0 + 1, y1 - y0 + 1, f)
        if o is not None and width > 0 and o != f:
            w = int(width)
            self._fill(x0, y0, x1 - x0 + 1, w, o)
            self._fill(x0, y1 - w + 1, x1 - x0 + 1, w, o)
            self._fill(x0, y0, w, y1 - y0 + 1, o)
            self._fill(x1 - w + 1, y0, w, y1 - y0 + 1, o)

    def ellipse(self, xy, fill=None, outline=None, width=1):
        x0, y0, x1, y1 = _box(xy)
        f = self._ink(fill)
        o = self._ink(outline)
        if f is not None:
            n = x1 - x0 + 1
            if not (n == y1 - y0 + 1 and self._spans(x0, y0, n, 0, n - 1, -1, 1 << 20, f)):
                for y, a, b in self._ellipse_spans(x0, y0, x1, y1):
                    self._hspan(a, b, y, f)
        if o is not None and o != f:
            self._ring(x0, y0, x1, y1, int(width), o, 0, 360)

    _QUAD = {(180, 270): 0, (270, 0): 1, (0, 90): 2, (90, 180): 3}

    def _ring(self, x0, y0, x1, y1, width, v, start, end):
        # Outline/arc: outer ellipse minus inner ellipse, limited to the angle range.
        n = x1 - x0 + 1
        if _gfx.ring is not None and n == y1 - y0 + 1 and 1 <= n <= _ellipse.N:
            # rp2350: circles in whole quadrants (rounded-rectangle corners, outlines) in C
            if (end - start) % 360 == 0 and end != start:
                q = -1
            else:
                q = self._QUAD.get((start % 360, end % 360))
            ni = n - 2 * width
            if q is not None and ni <= _ellipse.N:
                im = self.im
                _gfx.ring(im._buf, _gfx.stride(im), im.height, x0, y0, _ellipse.SPANS, _ellipse.OFFS[n - 1], n,
                          _ellipse.OFFS[ni - 1] if ni >= 1 else 0, ni, width, q, v, im.width)
                im._touch(x0, y0, n, n)
                return
        import math
        inner = {}
        for y, a, b in self._ellipse_spans(x0 + width, y0 + width, x1 - width, y1 - width):
            inner[y] = (a, b)
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        full = (end - start) % 360 == 0 and end != start
        s, e = start % 360, end % 360
        for y, a, b in self._ellipse_spans(x0, y0, x1, y1):
            ia = inner.get(y)
            for x in range(a, b + 1):
                if ia and ia[0] <= x <= ia[1]:
                    continue
                if not full:
                    ang = math.degrees(math.atan2(y - cy, x - cx)) % 360
                    if s <= e:
                        if not (s <= ang <= e):
                            continue
                    elif not (ang >= s or ang <= e):
                        continue
                self._fill(x, y, 1, 1, v)

    def arc(self, xy, start, end, fill=None, width=1):
        x0, y0, x1, y1 = _box(xy)
        v = self._ink(fill)
        if v is not None:
            self._ring(x0, y0, x1, y1, int(width), v, start, end)

    def pieslice(self, xy, start, end, fill=None, outline=None, width=1):
        import math
        x0, y0, x1, y1 = _box(xy)
        f = self._ink(fill)
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        s, e = start % 360, end % 360
        for y, a, b in self._ellipse_spans(x0, y0, x1, y1):
            for x in range(a, b + 1):
                ang = math.degrees(math.atan2(y - cy, x - cx)) % 360
                if (s <= ang <= e) if s <= e else (ang >= s or ang <= e):
                    self._fill(x, y, 1, 1, f)

    def rounded_rectangle(self, xy, radius=0, fill=None, outline=None, width=1, corners=None):
        # Port of Pillow 10.3 ImageDraw.rounded_rectangle
        x0, y0, x1, y1 = _box(xy)
        if corners is None:
            corners = (True, True, True, True)
        d = int(radius) * 2
        full_x = full_y = False
        if all(corners):
            full_x = d >= x1 - x0 - 1
            if full_x:
                d = x1 - x0
            full_y = d >= y1 - y0 - 1
            if full_y:
                d = y1 - y0
            if full_x and full_y:
                return self.ellipse((x0, y0, x1, y1), fill, outline, width)
        if d == 0 or not any(corners):
            return self.rectangle((x0, y0, x1, y1), fill, outline, width)
        r = d // 2
        f = self._ink(fill)
        o = self._ink(outline)

        if _gfx.rrect is not None and not full_x and not full_y and d + 1 <= _ellipse.N:
            # rp2350: the whole shape (fills + outline, same steps as below) in one C call
            im = self.im
            cm = (1 if corners[0] else 0) | (2 if corners[1] else 0) | (4 if corners[2] else 0) | (8 if corners[3] else 0)
            _gfx.rrect(im._buf, _gfx.stride(im), im.height, im.width, x0, y0, x1, y1, d, cm,
                       -1 if f is None else f, -1 if o is None else o, int(width) if width else 0, _ellipse.SPANS)
            im._touch(x0, y0, x1 - x0 + 1, y1 - y0 + 1)
            return

        if full_x:
            parts = (((x0, y0, x0 + d, y0 + d), 180, 360), ((x0, y1 - d, x0 + d, y1), 0, 180))
        elif full_y:
            parts = (((x0, y0, x0 + d, y0 + d), 90, 270), ((x1 - d, y0, x1, y0 + d), 270, 90))
        else:
            parts = [p for i, p in enumerate((
                ((x0, y0, x0 + d, y0 + d), 180, 270),
                ((x1 - d, y0, x1, y0 + d), 270, 360),
                ((x1 - d, y1 - d, x1, y1), 0, 90),
                ((x0, y1 - d, x0 + d, y1), 90, 180),
            )) if corners[i]]

        if f is not None:
            for (bx0, by0, bx1, by1), s, e in parts:
                # rp2350 (2026-11-24): _corner_fill draws one quarter; the half circles of full_x/full_y
                # shapes (e.g. a 24 px high button with radius 12) are two quarters. Before this, only one
                # quarter of each end was filled (notch at the top left, lump at the bottom left).
                for qs, qe in _quarters(s, e):
                    self._corner_fill(bx0, by0, bx1, by1, qs, qe, f)
            if full_x:
                self._fill(x0, y0 + r + 1, x1 - x0 + 1, (y1 - r - 1) - (y0 + r + 1) + 1, f)
            else:
                self._fill(x0 + r + 1, y0, (x1 - r - 1) - (x0 + r + 1) + 1, y1 - y0 + 1, f)
            if not full_x and not full_y:
                left = [x0, y0, x0 + r, y1]
                if corners[0]:
                    left[1] += r + 1
                if corners[3]:
                    left[3] -= r + 1
                self._fill(left[0], left[1], left[2] - left[0] + 1, left[3] - left[1] + 1, f)
                right = [x1 - r, y0, x1, y1]
                if corners[1]:
                    right[1] += r + 1
                if corners[2]:
                    right[3] -= r + 1
                self._fill(right[0], right[1], right[2] - right[0] + 1, right[3] - right[1] + 1, f)
        if o is not None and o != f and width:
            w = int(width)
            for (bx0, by0, bx1, by1), s, e in parts:
                for qs, qe in _quarters(s, e):   # rp2350: same pixels as one half, via the C quadrant path
                    self._ring(bx0, by0, bx1, by1, w, o, qs, qe)
            if not full_x:
                top = (x0 + (r + 1 if corners[0] else 0), y0, x1 - (r + 1 if corners[1] else 0), y0 + w - 1)
                bottom = (x0 + (r + 1 if corners[3] else 0), y1 - w + 1, x1 - (r + 1 if corners[2] else 0), y1)
                self.rectangle(top, fill=outline)
                self.rectangle(bottom, fill=outline)
            if not full_y:
                left = (x0, y0 + (r + 1 if corners[0] else 0), x0 + w - 1, y1 - (r + 1 if corners[3] else 0))
                right = (x1 - w + 1, y0 + (r + 1 if corners[1] else 0), x1, y1 - (r + 1 if corners[2] else 0))
                self.rectangle(left, fill=outline)
                self.rectangle(right, fill=outline)

    def _corner_fill(self, x0, y0, x1, y1, start, end, v):
        # Quadrant of the ellipse inside the given box (Pillow pieslice of 90deg)
        cx2 = x0 + x1  # doubled centre, avoids halves
        cy2 = y0 + y1
        s = start % 360
        n = x1 - x0 + 1
        if n == y1 - y0 + 1:
            # rp2350: same rows/columns as the loop below, filled in C
            r0, r1 = (0, (y1 - y0) // 2) if s in (180, 270) else ((y1 - y0 + 1) // 2, n - 1)
            xa, xb = (-1, cx2 // 2 - x0) if s in (180, 90) else ((cx2 + 1) // 2 - x0, 1 << 20)
            if self._spans(x0, y0, n, r0, r1, xa, xb, v):
                return
        for y, a, b in self._ellipse_spans(x0, y0, x1, y1):
            top = 2 * y <= cy2
            bottom = 2 * y >= cy2
            if s == 180:
                ok, left = top, True
            elif s == 270:
                ok, left = top, False
            elif s == 0:
                ok, left = bottom, False
            else:  # 90
                ok, left = bottom, True
            if not ok:
                continue
            if left:
                self._hspan(a, min(b, cx2 // 2), y, v)
            else:
                self._hspan(max(a, (cx2 + 1) // 2), b, y, v)

    def line(self, xy, fill=None, width=0, joint=None):
        v = self._ink(fill)
        if v is None:
            return
        pts = _points(xy)
        w = max(1, int(width))
        for i in range(len(pts) - 1):
            self._segment(pts[i], pts[i + 1], w, v)

    def _segment(self, p0, p1, w, v):
        x0, y0 = p0
        x1, y1 = p1
        if y0 == y1:
            a, b = min(x0, x1), max(x0, x1)
            self._fill(a, y0 - (w - 1) // 2, b - a + 1, w, v)
            return
        if x0 == x1:
            a, b = min(y0, y1), max(y0, y1)
            self._fill(x0 - (w - 1) // 2, a, w, b - a + 1, v)
            return
        # Bresenham, thickened with a square pen
        dx, dy = abs(x1 - x0), -abs(y1 - y0)
        sx = 1 if x0 < x1 else -1
        sy = 1 if y0 < y1 else -1
        err = dx + dy
        h = (w - 1) // 2
        while True:
            self._fill(x0 - h, y0 - h, w, w, v)
            if x0 == x1 and y0 == y1:
                break
            e2 = 2 * err
            if e2 >= dy:
                err += dy
                x0 += sx
            if e2 <= dx:
                err += dx
                y0 += sy

    def point(self, xy, fill=None):
        v = self._ink(fill)
        for x, y in _points(xy):
            self._fill(x, y, 1, 1, v)

    def polygon(self, xy, fill=None, outline=None, width=1):
        pts = _points(xy)
        f = self._ink(fill)
        if f is not None and len(pts) >= 3:
            ys = [p[1] for p in pts]
            for y in range(min(ys), max(ys) + 1):
                xs = []
                n = len(pts)
                for i in range(n):
                    (ax, ay), (bx, by) = pts[i], pts[(i + 1) % n]
                    if (ay <= y < by) or (by <= y < ay):
                        xs.append(ax + (y - ay) * (bx - ax) / (by - ay))
                xs.sort()
                for i in range(0, len(xs) - 1, 2):
                    self._hspan(int(round(xs[i])), int(round(xs[i + 1])), y, f)
        if outline is not None:
            self.line(pts + [pts[0]], fill=outline, width=width)

    def text(self, xy, text, fill=None, font=None, anchor=None, spacing=4, align="left",
             direction=None, features=None, language=None, stroke_width=0, stroke_fill=None,
             embedded_color=False, *args, **kwargs):
        if font is None or text is None or text == "":
            return
        fg = _pal.parse(fill if fill is not None else "white", self.mode)
        if fg is None:
            return
        x, y = xy
        if "\n" in text:
            asc, desc = font.getmetrics()
            line_h = asc + desc + spacing
            for i, line in enumerate(text.split("\n")):
                font.draw(self.im, x, y + i * line_h, line, fg, anchor or "la")
            return
        font.draw(self.im, x, y, text, fg, anchor or "la")

    def textbbox(self, xy, text, font=None, anchor=None, *args, **kwargs):
        l, t, r, b = font.getbbox(text, anchor=anchor)
        return (xy[0] + l, xy[1] + t, xy[0] + r, xy[1] + b)

    def textlength(self, text, font=None, *args, **kwargs):
        return font.getlength(text)


_BOX_OPS = ("rectangle", "rounded_rectangle", "ellipse", "arc", "pieslice")
_POINT_OPS = ("line", "polygon", "point")


def _offset_args(name, args, kw, ox, oy):
    """Translate the xy argument of a recorded drawing call by (ox, oy)."""
    args = list(args)
    kw = dict(kw)
    if args:
        xy = args[0]
        key = None
    else:
        key = "xy"
        xy = kw.get("xy")
    if name in _BOX_OPS:
        x0, y0, x1, y1 = _box(xy)
        xy = (x0 + ox, y0 + oy, x1 + ox, y1 + oy)
    elif name in _POINT_OPS:
        xy = [(x + ox, y + oy) for x, y in _points(xy)]
    elif name == "text":
        xy = (xy[0] + ox, xy[1] + oy)
    if key:
        kw[key] = xy
    else:
        args[0] = xy
    return args, kw


class _RecordingDraw:
    """ImageDraw for a recording image (PIL.Image._Recorded)."""
    def __init__(self, im):
        self.im = im
        self.mode = im.mode

    def _rec(name):
        def f(self, *args, **kw):
            if self.im._ops is None:  # already materialised: draw for real
                return getattr(ImageDraw(self.im), name)(*args, **kw)
            self.im._ops.append((name, args, kw))
        return f

    text = _rec("text")
    rectangle = _rec("rectangle")
    rounded_rectangle = _rec("rounded_rectangle")
    line = _rec("line")
    ellipse = _rec("ellipse")
    arc = _rec("arc")
    pieslice = _rec("pieslice")
    polygon = _rec("polygon")
    point = _rec("point")

    def textbbox(self, xy, text, font=None, anchor=None, *args, **kwargs):
        l, t, r, b = font.getbbox(text, anchor=anchor)
        return (xy[0] + l, xy[1] + t, xy[0] + r, xy[1] + b)

    def textlength(self, text, font=None, *args, **kwargs):
        return font.getlength(text)


def Draw(im, mode=None):
    if getattr(im, "_ops", None) is not None:
        return _RecordingDraw(im)
    return ImageDraw(im, mode)
