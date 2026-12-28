# Power menu and power off on the PC (unix port), with a fake AXP2101:
#   MICROPYPATH=lib/compat:lib:firmware/boards/CUSTOS_TOUCH_RP2350 micropython -X heapsize=8M tests/power_off_host.py OUTDIR
import sys
sys.path.append("tests")
from seedsigner.gui.renderer import Renderer
Renderer.configure_instance()
from seedsigner.hardware.buttons import HardwareButtons
hb = HardwareButtons.get_instance()
import seedsigner.gui.touch  # noqa: F401
import ssapp
from ssapp import battery, home

class Off(BaseException):
    pass

class PMU:
    def __init__(self, works=True):
        self.reg, self.log, self.works = {0x10: 0x34, 0x00: 0x38, 0x01: 0x32, 0xA4: 77}, [], works
    def readfrom_mem(self, a, r, n):
        assert a == 0x34
        return bytes(self.reg.get(r + i, 0) for i in range(n))
    def writeto_mem(self, a, r, d):
        assert a == 0x34
        self.log.append((r, bytes(d)))
        if r == 0x10 and d[0] & 1 and self.works:
            raise Off()

def frame(name):
    from PIL import _pal
    im = Renderer.get_instance().canvas
    with open("%s/%s.ppm" % (sys.argv[1], name), "wb") as f:
        f.write(b"P6 %d %d 255\n" % (im.width, im.height))
        for i in bytes(im._buf):
            f.write(_pal._rgb[3 * i:3 * i + 3])

app = ssapp.App()
hb.panel = getattr(hb, "panel", None) or type("P", (), {})()
custos = ssapp.SEEDKEEPER
h = home.HomeScreen(); h._render(); frame("home")
assert (h.touch(20, 20) == ("return", home.RET_CODE__POWER_BUTTON)) == custos     # power icon, Custos only
assert h.touch(300, 20) == ("return", home.RET_CODE__POWER_BUTTON)                # battery
assert h.touch(150, 20) is None
if custos:
    hb.panel.i2c = PMU()
    try:
        app.power_off(); assert False
    except Off:
        pass
    frame("off")
    assert hb.panel.i2c.log == [(0x40, bytes(3)), (0x48, b"\xff" * 3), (0x10, b"\x35")], hb.panel.i2c.log
    hb.panel.i2c = PMU(works=False)
    shown = []
    app.run_screen = lambda cls, **kw: shown.append(kw["status_headline"])
    try:
        app.power_off(); assert False
    except ssapp.Home:
        pass
    assert shown == ["Still on"]
print("power off test OK", "custos" if custos else "stock")
