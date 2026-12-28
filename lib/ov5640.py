# rp2350: copied from the app that did the Sparrow round trip (board-device-20261114/camera.py).
# OV5640 camera on the Waveshare RP2350-Touch-LCD-3.5, greyscale (Y8) capture.
# Data: D0-D7 = GP0-GP7, VSYNC = GP8, HREF = GP9, PCLK = GP10, XCLK = GP11.
# Control (SCCB) shares I2C1 (GP34/35) with the touch panel, at address 0x3C.
# Register values from Waveshare's 02_CAM example (Apache-2.0); output format
# changed from RGB565 to Y8 since QR decoding only needs luminance.
import machine
from machine import Pin, PWM, I2C
import rp2
import time

ADDR = 0x3C
WIDTH = 320
HEIGHT = 480

_PIO2_RXF0 = 0x50400020  # RP2350 PIO2 RX FIFO 0
_DREQ_PIO2_RX0 = 20
_SM_ID = 8  # PIO2, state machine 0

# (register, value); register 0xFFFF means "sleep value ms"
_INIT = (
    (0x3008, 0x82), (0xFFFF, 10), (0x3008, 0x42), (0x3103, 0x13), (0x3017, 0xFF), (0x3018, 0xFF),
    (0x302C, 0xC3), (0x4740, 0x21), (0x4713, 0x02), (0x5001, 0x83), (0x3000, 0x20), (0xFFFF, 10),
    (0x3002, 0x1C), (0x3004, 0xFF), (0x3006, 0xC3), (0x5000, 0xA7), (0x5001, 0xA3), (0x5003, 0x08),
    (0x370C, 0x02), (0x3634, 0x40), (0x3A02, 0x03), (0x3A03, 0xD8), (0x3A08, 0x01), (0x3A09, 0x27),
    (0x3A0A, 0x00), (0x3A0B, 0xF6), (0x3A0D, 0x04), (0x3A0E, 0x03), (0x3A0F, 0x30), (0x3A10, 0x28),
    (0x3A11, 0x60), (0x3A13, 0x43), (0x3A14, 0x03), (0x3A15, 0xD8), (0x3A18, 0x00), (0x3A19, 0xF8),
    (0x3A1B, 0x30), (0x3A1E, 0x26), (0x3A1F, 0x14), (0x3600, 0x08), (0x3601, 0x33), (0x3C01, 0xA4),
    (0x3C04, 0x28), (0x3C05, 0x98), (0x3C06, 0x00), (0x3C07, 0x08), (0x3C08, 0x00), (0x3C09, 0x1C),
    (0x3C0A, 0x9C), (0x3C0B, 0x40), (0x460C, 0x22), (0x4001, 0x02), (0x4004, 0x02), (0x5180, 0xFF),
    (0x5181, 0xF2), (0x5182, 0x00), (0x5183, 0x14), (0x5184, 0x25), (0x5185, 0x24), (0x5186, 0x09),
    (0x5187, 0x09), (0x5188, 0x09), (0x5189, 0x75), (0x518A, 0x54), (0x518B, 0xE0), (0x518C, 0xB2),
    (0x518D, 0x42), (0x518E, 0x3D), (0x518F, 0x56), (0x5190, 0x46), (0x5191, 0xF8), (0x5192, 0x04),
    (0x5193, 0x70), (0x5194, 0xF0), (0x5195, 0xF0), (0x5196, 0x03), (0x5197, 0x01), (0x5198, 0x04),
    (0x5199, 0x12), (0x519A, 0x04), (0x519B, 0x00), (0x519C, 0x06), (0x519D, 0x82), (0x519E, 0x38),
    (0x5381, 0x1E), (0x5382, 0x5B), (0x5383, 0x08), (0x5384, 0x0A), (0x5385, 0x7E), (0x5386, 0x88),
    (0x5387, 0x7C), (0x5388, 0x6C), (0x5389, 0x10), (0x538A, 0x01), (0x538B, 0x98), (0x5300, 0x10),
    (0x5301, 0x10), (0x5302, 0x18), (0x5303, 0x19), (0x5304, 0x10), (0x5305, 0x10), (0x5306, 0x08),
    (0x5307, 0x16), (0x5308, 0x40), (0x5309, 0x10), (0x530A, 0x10), (0x530B, 0x04), (0x530C, 0x06),
    (0x5480, 0x01), (0x5481, 0x00), (0x5482, 0x1E), (0x5483, 0x3B), (0x5484, 0x58), (0x5485, 0x66),
    (0x5486, 0x71), (0x5487, 0x7D), (0x5488, 0x83), (0x5489, 0x8F), (0x548A, 0x98), (0x548B, 0xA6),
    (0x548C, 0xB8), (0x548D, 0xCA), (0x548E, 0xD7), (0x548F, 0xE3), (0x5490, 0x1D), (0x5580, 0x04),
    (0x5583, 0x40), (0x5584, 0x10), (0x5586, 0x20), (0x5587, 0x00), (0x5588, 0x01), (0x5589, 0x10),
    (0x558A, 0x00), (0x558B, 0xF8), (0x501D, 0x40), (0x3008, 0x02), (0x3C00, 0x04), (0xFFFF, 300),
)

# Digital zoom. The lens is fixed-focus and blurry up close, so zooming lets a QR be held
# further away while still filling the frame. 1 = Waveshare's full 1280x1920 sensor window,
# 2x2 subsampled + binned, then scaled to 320x480. 2 or 3 = a centred 1/zoom window read at
# full resolution (no subsampling), scaled to 320x480. The ISP only scales down, so max 3.
ZOOM = 2
_CX, _CY = 1312, 986  # centre of Waveshare's window (x 672..1952, y 26..1946)


def _window(zoom):
    w, h = 1280 // zoom, 1920 // zoom
    x0, y0, x1, y1 = _CX - w // 2, _CY - h // 2, _CX + w // 2, _CY + h // 2
    sub = 0x31 if zoom == 1 else 0x11  # odd/even skip: 0x31 = every 2nd pixel, 0x11 = all
    # 0x3820 bits 2:1 = vertical flip, 0x3821 bits 2:1 = horizontal mirror, bit 0 = binning
    # (only with subsampling). Flip + mirror = 180 degree turn: with neither, the preview moved
    # opposite to the board on both axes (user, 2026-10-19); mirror alone (0x3821=0x06) gave a
    # mirror image (tools/scan_probe.py). That was with the landscape UI, which transposed the frame.
    # The portrait UI (2026-11-23) shows the frame 1:1, and flip + mirror then gave a mirror image
    # (user, text test): vertical flip on, horizontal mirror off.
    # New standard camera module (user, 2026-12-26): its sensor sits 180 degrees turned, so both are
    # inverted: vertical flip off, horizontal mirror on. (The first camera type needs 0x06 / 0x00.)
    flip = 0x01 if zoom == 1 else 0x00     # bit 0 = vertical binning (with subsampling)
    mirror = 0x07 if zoom == 1 else 0x06   # bit 0 = horizontal binning (with subsampling)
    return (
        (0x3800, x0 >> 8), (0x3801, x0 & 0xFF), (0x3802, y0 >> 8), (0x3803, y0 & 0xFF),
        (0x3804, x1 >> 8), (0x3805, x1 & 0xFF), (0x3806, y1 >> 8), (0x3807, y1 & 0xFF),
        (0x3808, WIDTH >> 8), (0x3809, WIDTH & 0xFF), (0x380A, HEIGHT >> 8), (0x380B, HEIGHT & 0xFF),
        (0x380C, 2592 >> 8), (0x380D, 2592 & 0xFF), (0x380E, 1944 >> 8), (0x380F, 1944 & 0xFF),
        (0x3810, 0), (0x3811, 16), (0x3812, 0), (0x3813, 14),
        (0x3820, flip), (0x3821, mirror), (0x4514, 0xAA), (0x4520, 0x0B),
        (0x3814, sub), (0x3815, sub),
    )


# Auto-exposure target (OmniVision's EV table: 0x3A0F, 0x3A10, 0x3A11, 0x3A1B, 0x3A1E, 0x3A1F).
# Waveshare's values are about EV -1, which left white paper at ~147/255 indoors and made
# scanning need extra light (user, 2026-11-23).
_EV = {
    -1: (0x30, 0x28, 0x61, 0x30, 0x28, 0x10),
    0: (0x38, 0x30, 0x61, 0x38, 0x30, 0x10),
    1: (0x40, 0x38, 0x71, 0x40, 0x38, 0x10),
    2: (0x50, 0x48, 0x90, 0x50, 0x48, 0x20),
    3: (0x60, 0x58, 0xA0, 0x60, 0x58, 0x20),
}
EV = 2


_SETUP = (
    # PLL
    (0x3039, 0x00), (0x3034, 0x1A), (0x3035, 0x11), (0x3037, 0x01),   # 0x3036 (PLL multiplier): see _xclk()
    (0x3108, 0x16), (0x3824, 0x04), (0x460C, 0x22), (0x3103, 0x13),
    # Y8 greyscale: ISP output YUV, format Y8
    (0x501F, 0x00), (0x4300, 0x10),
)


def _xclk():
    """Camera master clock and PLL multiplier for the current system clock. XCLK comes from a PWM
    divider, so it's a whole fraction of the system clock: 37.5 MHz at 150 MHz (PLL x11, Waveshare's
    values), 40 MHz at 200 MHz. The PLL multiplier is chosen so XCLK x PLL stays at or below
    37.5 MHz x 11 = 412.5 MHz: a faster PLL gave corrupted frames."""
    sys_hz = machine.freq()
    for div in range(2, 16):
        if sys_hz % div == 0 and sys_hz // div <= 40_000_000:
            xclk = sys_hz // div
            break
    else:
        xclk = 37_500_000
    return xclk, min(11, 412_500_000 // xclk)


@rp2.asm_pio(in_shiftdir=rp2.PIO.SHIFT_RIGHT, autopush=True, push_thresh=32,
             fifo_join=rp2.PIO.JOIN_RX)
def _cam_y8():
    # Pins relative to in_base=GP0: 8 = VSYNC, 9 = HREF, 10 = PCLK
    wait(0, pin, 8)
    wait(1, pin, 8)        # frame start
    wrap_target()
    wait(1, pin, 9)        # inside an active line
    wait(1, pin, 10)       # PCLK rising: data valid
    in_(pins, 8)
    wait(0, pin, 10)
    wrap()


class Camera:
    def __init__(self, i2c=None, zoom=ZOOM):
        self.xclk = PWM(Pin(11))
        xclk, self.pll = _xclk()
        self.xclk.freq(xclk)
        self.xclk.duty_u16(32768)
        time.sleep_ms(50)
        self.i2c = i2c or I2C(1, sda=Pin(34), scl=Pin(35), freq=400_000)
        cid = (self._rd(0x300A) << 8) | self._rd(0x300B)
        if cid != 0x5640:
            raise OSError("OV5640 not found (id %04x)" % cid)
        for r, v in _INIT:
            if r == 0xFFFF:
                time.sleep_ms(v)
            else:
                self._wr(r, v)
        self._wr(0x5001, self._rd(0x5001) | 0x20)  # enable scaling
        for r, v in _window(zoom) + _SETUP:
            self._wr(r, v)
        self._wr(0x3036, self.pll)
        self.set_ev(EV)
        time.sleep_ms(100)
        for n in range(11):
            Pin(n, Pin.IN)
        self.sm = rp2.StateMachine(_SM_ID)
        self.dma = rp2.DMA()
        self._ctrl = self.dma.pack_ctrl(size=2, inc_read=False, inc_write=True,
                                        treq_sel=_DREQ_PIO2_RX0)

    def set_ev(self, ev):
        for r, v in zip((0x3A0F, 0x3A10, 0x3A11, 0x3A1B, 0x3A1E, 0x3A1F), _EV[ev]):
            self._wr(r, v)

    def _wr(self, reg, val):
        self.i2c.writeto(ADDR, bytes((reg >> 8, reg & 0xFF, val)))

    def _rd(self, reg):
        self.i2c.writeto(ADDR, bytes((reg >> 8, reg & 0xFF)), False)
        return self.i2c.readfrom(ADDR, 1)[0]

    def capture(self, buf, timeout_ms=500, poll=None):
        """Capture one WIDTH x HEIGHT greyscale frame into buf. Returns True on success.
        poll: optional callable run about every 15 ms while the DMA fills buf (e.g. a touch check)."""
        sm = self.sm
        sm.active(0)
        sm.init(_cam_y8, freq=machine.freq(), in_base=Pin(0))   # sample at the full system clock
        while sm.rx_fifo():
            sm.get()
        self.dma.config(read=_PIO2_RXF0, write=buf, count=len(buf) // 4,
                        ctrl=self._ctrl, trigger=True)
        sm.active(1)
        t0 = tp = time.ticks_ms()
        while self.dma.active():
            if poll is not None and time.ticks_diff(time.ticks_ms(), tp) >= 15:
                tp = time.ticks_ms()
                poll()
            if time.ticks_diff(time.ticks_ms(), t0) > timeout_ms:
                self.dma.active(0)
                sm.active(0)
                return False
        sm.active(0)
        return True

    def close(self):
        self.sm.active(0)
        self.dma.close()
        self.xclk.deinit()
