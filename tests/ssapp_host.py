# Lean SeedSigner app (lib/ssapp) on the PC under the MicroPython unix port:
#   MICROPYPATH=lib/compat:lib micropython -X heapsize=8M tests/ssapp_host.py OUTDIR [seed] x,y x,y ...
# "seed" preloads the "abandon ... about" test seed. Frames go to OUTDIR/frame_NNN.ppm.
import sys
from PIL import _pal

out_dir = sys.argv[1]
args = sys.argv[2:]
preload = bool(args) and args[0] in ("seed", "psbt")
mode = args[0] if preload else None
if preload:
    args = args[1:]
taps = [tuple(int(v) for v in t.split(",")) for t in args]

from seedsigner.gui.renderer import Renderer
Renderer.configure_instance()
from seedsigner.hardware.buttons import HardwareButtons
hb = HardwareButtons.get_instance()
for t in taps:
    hb.inject_tap(*t)
import seedsigner.gui.touch  # noqa: F401

n = [0]
last = [None]


def save(image):
    data = bytes(image._buf)
    if data == last[0]:
        return
    last[0] = data
    rgb = _pal._rgb
    w = image.width
    with open("%s/frame_%03d.ppm" % (out_dir, n[0]), "wb") as f:
        f.write(b"P6 %d %d 255\n" % (image.width, image.height))
        row = bytearray(w * 3)
        for y in range(image.height):
            o = 0
            for i in data[y * w:(y + 1) * w]:
                row[o] = rgb[3 * i]; row[o + 1] = rgb[3 * i + 1]; row[o + 2] = rgb[3 * i + 2]
                o += 3
            f.write(row)
    n[0] += 1


Renderer.get_instance().disp.on_show = save
import ssapp
from ssapp.seeds import Seed
app = ssapp.App()
if preload:
    app.seeds.append(Seed(["abandon"] * 11 + ["about"]))
try:
    if mode == "psbt":
        # Review/sign SeedSigner's single-sig test PSBT as if it had been scanned
        from binascii import a2b_base64
        from ssapp import psbt as P
        raw = a2b_base64(open("tests/data/seedsigner_single_sig.psbt.b64").read().strip())
        try:
            P.review_and_sign(app, raw)
        except ssapp.Home:
            pass
    else:
        app.start()
except Exception as e:
    if type(e).__name__ != "StopFlowBasedTest":
        raise
print("frames:", n[0])
