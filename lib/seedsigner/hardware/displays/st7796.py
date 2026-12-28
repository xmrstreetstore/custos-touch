# rp2350: ST7796 (320x480 panel) driven in its native portrait orientation for the
# SeedSigner UI: the board is held upright with the smart card reader at the bottom
# (USB-C end down). Touch and camera frames use the same orientation.
# Init sequence from Waveshare's example driver (Apache-2.0), as in board/lcd.py.
import time
import machine
from machine import Pin, SPI
import gfx
from PIL import _pal

# MADCTL: MX + BGR = 0x48 = native portrait, as in board/lcd.py. (0x28 = MV + BGR was
# the landscape mode the UI used before 2026-11-23.)
MADCTL_LANDSCAPE = 0x28
MADCTL_PORTRAIT = 0x48
SYS_CLOCK_HZ = 360_000_000     # rp2350: overclock for a faster UI (UI drawing is CPU-bound)
CORE_VSEL = 0b01111             # core voltage 1.30 V (default 1.10; 1.30 is the highest without the unlock bit)
_VREG_CTRL_SET, _VREG = 0x40102004, 0x4010000C   # POWMAN VREG_CTRL (atomic-set alias) and VREG


def _set_core_voltage(vsel):
    """pico-sdk vreg_set_voltage() via registers: POWMAN writes need the 0x5AFE password."""
    m = machine.mem32
    m[_VREG_CTRL_SET] = 0x5AFE0000 | 0x2000            # VREG_CTRL.UNLOCK
    while m[_VREG] & 0x8000:                           # UPDATE_IN_PROGRESS
        pass
    m[_VREG] = 0x5AFE0000 | (m[_VREG] & 0xFFFF & ~0x1F0) | (vsel << 4)
    while m[_VREG] & 0x8000:
        pass
    time.sleep_ms(2)


class ST7796:
    width = 320
    height = 480

    def __init__(self):
        # Core 1.30 V + system clock 360 MHz (rated 150 MHz at 1.10 V). 2026-11-24 at 1.30 V: 30 s stress tests
        # clean at 300, 330, 360 and 384 MHz (chip <30 C), 400 MHz hung. clk_peri = system clock so SPI isn't capped
        # at 24 MHz (see CLAUDE.md); SPI divides by even numbers only, so the LCD runs at 60 MHz.
        if machine.freq() < SYS_CLOCK_HZ:
            _set_core_voltage(CORE_VSEL)               # voltage up before the clock
        machine.freq(SYS_CLOCK_HZ, SYS_CLOCK_HZ)
        self.cs = Pin(21, Pin.OUT, value=1)
        self.dc = Pin(20, Pin.OUT, value=1)
        self.rst = Pin(23, Pin.OUT, value=1)
        self.bl = Pin(22, Pin.OUT, value=0)
        self.spi = SPI(0, baudrate=75_000_000, polarity=0, phase=0,
                       sck=Pin(18), mosi=Pin(19), miso=None)
        self._line = bytearray(480 * 2 * 16)  # 7680 pixels per SPI burst
        self._inverted = False
        # rp2350: True when the panel may differ from the canvas (camera preview, screensaver, other
        # images), so Renderer.show_image() sends the whole canvas instead of just the changed parts.
        self.canvas = None
        self.stale = True
        self._init()
        self.bl(1)

    def _cmd(self, c, data=None):
        self.cs(0)
        self.dc(0)
        self.spi.write(bytes((c,)))
        if data:
            self.dc(1)
            self.spi.write(data)
        self.cs(1)

    def _init(self):
        self.rst(0)
        time.sleep_ms(100)
        self.rst(1)
        time.sleep_ms(100)
        self._cmd(0x11)
        time.sleep_ms(120)
        for c, d in (
            (0x36, bytes((MADCTL_PORTRAIT,))),
            (0x3A, b"\x05"),
            (0xF0, b"\xC3"), (0xF0, b"\x96"),
            (0xB4, b"\x01"), (0xB7, b"\xC6"),
            (0xC0, b"\x80\x45"), (0xC1, b"\x13"), (0xC2, b"\xA7"), (0xC5, b"\x0A"),
            (0xE8, b"\x40\x8A\x00\x00\x29\x19\xA5\x33"),
            (0xE0, b"\xD0\x08\x0F\x06\x06\x33\x30\x33\x47\x17\x13\x13\x2B\x31"),
            (0xE1, b"\xD0\x0A\x11\x0B\x09\x07\x2F\x33\x47\x38\x15\x16\x2C\x32"),
            (0xF0, b"\x3C"), (0xF0, b"\x69"),
        ):
            self._cmd(c, d)
        time.sleep_ms(120)
        self._cmd(0x21)  # panel needs inversion on for normal colours
        self._cmd(0x29)

    def set_orientation(self, landscape=False):
        self._cmd(0x36, bytes((MADCTL_LANDSCAPE if landscape else MADCTL_PORTRAIT,)))

    def window(self, x0, y0, x1, y1):
        self._cmd(0x2A, bytes((x0 >> 8, x0 & 0xFF, x1 >> 8, x1 & 0xFF)))
        self._cmd(0x2B, bytes((y0 >> 8, y0 & 0xFF, y1 >> 8, y1 & 0xFF)))
        self.cs(0)
        self.dc(0)
        self.spi.write(b"\x2C")
        self.dc(1)

    def show_image(self, image, x=0, y=0, region=None):
        """Push an 8-bit palette Image (or a region (x0, y0, x1, y1) of it)."""
        if region is None:
            x0, y0, x1, y1 = 0, 0, image.width, image.height
        else:
            x0, y0, x1, y1 = region
        if image is not self.canvas or x or y:
            self.stale = True
        elif region is None:
            self.stale = False
        w = x1 - x0
        rows = len(self._line) // (w * 2)
        buf, pal, line = image._buf, _pal.PAL565, self._line
        mv = memoryview(line)
        self.window(x + x0, y + y0, x + x1 - 1, y + y1 - 1)
        r = y0
        while r < y1:
            n = min(rows, y1 - r)
            gfx.rect565(buf, image.width, x0, r, w, n, line, pal)
            self.spi.write(mv[:w * n * 2])
            r += n
        self.cs(1)

    def fill_rect(self, x, y, w, h, color565=0):
        """Solid rectangle straight to the panel (screensaver), bypassing the canvas."""
        if x < 0:
            w += x
            x = 0
        if y < 0:
            h += y
            y = 0
        w = min(w, self.width - x)
        h = min(h, self.height - y)
        if w <= 0 or h <= 0:
            return
        self.stale = True
        line = self._line
        hi, lo = color565 >> 8, color565 & 0xFF
        rows = min(len(line) // (w * 2), h)
        n = w * 2 * rows
        for i in range(0, n, 2):
            line[i] = hi
            line[i + 1] = lo
        mv = memoryview(line)[:n]
        self.window(x, y, x + w - 1, y + h - 1)
        r = h
        while r >= rows:
            self.spi.write(mv)
            r -= rows
        if r:
            self.spi.write(mv[:w * 2 * r])
        self.cs(1)

    def show_portrait_gray(self, x, y, w, h, src, src_w=320):
        """Draw the part of a greyscale camera frame (src_w wide, same orientation as the
        screen) that falls inside the screen rect x,y,w,h, 1:1. Unrotated, the preview
        lines up with the camera on the back of the board."""
        self.stale = True
        line = self._line
        per = len(line) // (w * 2)
        mv = memoryview(line)
        rows = [mv[i * w * 2:] for i in range(per)]
        self.window(x, y, x + w - 1, y + h - 1)
        for r in range(0, h, per):
            n = min(per, h - r)
            for i in range(n):
                gfx.gray565(src, (y + r + i) * src_w + x, rows[i], w)
            self.spi.write(mv[:n * w * 2])
        self.cs(1)

    def invert(self, enabled=True):
        # The panel is inverted at init for normal colours, so flip the meaning.
        self._inverted = enabled
        self._cmd(0x20 if enabled else 0x21)

    def cleanup(self):
        pass
