# rp2350: QR image generation on the board. Replaces SeedSigner's helpers/qr.py
# (python-qrcode + Pillow + qrencode subprocess) with the project's own encoder
# (board/qr.py) and the 8-bit PIL stand-in. Same API and visual styles.
from PIL import Image, ImageDraw


class QRImage(Image.Image):
    """rp2350: a QR code as its module matrix. Pasting it draws the modules straight
    onto the destination (a 320x320 QR image would need 100KB). Pixels are only
    materialised if something reads `_buf` directly."""

    def __init__(self, modules, width, height, border, background_color, style=None):
        self.mode = "RGB"
        self.width = int(width)
        self.height = int(height)
        self.modules = modules
        self.border = border
        self.background_color = background_color
        self.style = style
        self._mat = None

    @property
    def _buf(self):
        if self._mat is None:
            from PIL import _pal
            buf = Image._alloc(self.width * self.height)
            tmp = Image.Image("RGB", (self.width, self.height), buf)
            self._draw_onto(tmp, 0, 0)
            self._mat = buf
        return self._mat

    def _square_module(self, r, c, n):
        """Finder patterns (and the 25x25/29x29 alignment pattern, as upstream squares
        it off) stay square in the dotted style, like python-qrcode's StyledPilImage."""
        for fr, fc in ((0, 0), (0, n - 7), (n - 7, 0)):
            if fr <= r < fr + 7 and fc <= c < fc + 7:
                return True
        if n in (25, 29) and n - 9 <= r < n - 4 and n - 9 <= c < n - 4:
            return True
        return False

    def _draw_onto(self, dst, x, y):
        from PIL import _pal, _gfx, ImageDraw
        n = len(self.modules)
        total = n + 2 * self.border
        w, h = self.width, self.height
        db, dw, dh = dst._buf, _gfx.stride(dst), dst.height
        cw = dst.width
        styled = self.style in (QR.STYLE__ROUNDED, QR.STYLE__GRID)
        # StyledPilImage (ROUNDED/GRID upstream) ignores back_color: black on white
        bg = "white" if styled else self.background_color
        _gfx.fill(db, dw, dh, x, y, w, h, _pal.color_index(bg), cw)
        black = _pal.index(0)
        xs = [i * w // total for i in range(total + 1)]
        ys = [i * h // total for i in range(total + 1)]
        b = self.border
        draw = ImageDraw.Draw(dst) if styled else None
        for r, row in enumerate(self.modules):
            y0, y1 = y + ys[r + b], y + ys[r + b + 1]
            if y1 <= 0 or y0 >= dh:
                continue
            c = 0
            while c < n:
                if not row[c]:
                    c += 1
                    continue
                if styled and not self._square_module(r, c, n):
                    x0, x1 = x + xs[c + b], x + xs[c + b + 1]
                    if x1 > 0 and x0 < cw:
                        if self.style == QR.STYLE__ROUNDED:
                            draw.ellipse((x0, y0, x1 - 1, y1 - 1), fill="black")
                        else:  # GRID: gapped squares
                            draw.rectangle((x0 + 1, y0 + 1, x1 - 2, y1 - 2), fill="black")
                    c += 1
                    continue
                c0 = c
                while c < n and row[c] and not (styled and not self._square_module(r, c, n)):
                    c += 1
                x0, x1 = x + xs[c0 + b], x + xs[c + b]
                _gfx.fill(db, dw, dh, x0, y0, x1 - x0, y1 - y0, black, cw)

    def paste_into(self, dst, x, y):
        if self._mat is not None:
            Image.Image.paste(dst, Image.Image(self.mode, self.size, self._mat), (x, y))
        else:
            self._draw_onto(dst, x, y)

    def convert(self, mode=None, *args, **kwargs):
        return self


class QR:
    STYLE__DEFAULT = 1
    STYLE__ROUNDED = 2
    STYLE__GRID = 3

    def __init__(self) -> None:
        return

    @staticmethod
    def _modules(data):
        from qr import QR as _Encoder
        return _Encoder(data).modules

    def qrimage(self, data, width=240, height=240, border=3, style=None, background_color="#444"):
        # rp2350: lazy module image (see QRImage). The ROUNDED/GRID dot styles are
        # drawn as plain squares.
        return QRImage(self._modules(data), width, height, border, background_color, style)

    def qrimage_io(self, data, width=240, height=240, border=3, background_color="808080"):
        if not background_color.startswith("#"):
            background_color = "#" + background_color
        return self.qrimage(data, width, height, border, background_color=background_color)
