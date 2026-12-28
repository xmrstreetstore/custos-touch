# ON THE BOARD: lean app, full scan -> review -> sign -> signed QR, with a fake camera
# showing SeedSigner's test PSBT as an animated UR QR (see fake_camera_scan.py).
#   tools/mpy.py run tests/lean_board_scan.py   (needs /seedsigner_single_sig.psbt.b64)
import gc, time
gc.threshold(16 * 1024)
import qrdecode
dec = qrdecode.Decoder(320, 480)
from PIL import Image
Image.reserve((320, 480), dec.buffer())  # portrait canvas (as main.py)
Image.reserve_scratch(16 * 1024)
from seedsigner.hardware import camera
camera.set_decoder(dec)
from seedsigner.gui.renderer import Renderer
Renderer.configure_instance()
from seedsigner.hardware.buttons import HardwareButtons
hb = HardwareButtons.get_instance()
import seedsigner.gui.touch  # noqa
import ssapp
from ssapp.seeds import Seed
app = ssapp.App()
app.seeds.append(Seed(["abandon"] * 11 + ["about"]))

# Animated UR parts of the test PSBT (built with the foundation-ur encoder, then freed)
from binascii import a2b_base64
from ur.ur_encoder import UREncoder
from ur.ur import UR
from ur.cbor_lite import CBOREncoder
raw = a2b_base64(open("/seedsigner_single_sig.psbt.b64").read().strip())
c = CBOREncoder(); c.encodeBytes(raw)
enc = UREncoder(UR("crypto-psbt", c.get_bytes()), 70)
parts = [enc.next_part().upper() for _ in range(enc.fountain_encoder.seq_len() + 2)]
del enc, c, raw
gc.collect()
print("parts", len(parts), "free", gc.mem_free())

import ov5640, gfx
from qr import QR
state = {"i": 0}


class FakeCam:
    def __init__(self, *a, **k):
        pass

    def capture(self, buf, poll=None):
        q = QR(parts[state["i"] % len(parts)])
        state["i"] += 1
        n = q.size
        px = min(300 // (n + 8), 8)
        side = (n + 8) * px
        x0, y0 = (320 - side) // 2, (480 - side) // 2
        gfx.fill(buf, 320, 480, 0, 0, 320, 480, 128)
        gfx.fill(buf, 320, 480, x0, y0, side, side, 255)
        for r, row in enumerate(q.modules):
            for col in range(n):
                if row[col]:
                    gfx.fill(buf, 320, 480, x0 + (col + 4) * px, y0 + (r + 4) * px, px, px, 0)
        time.sleep_ms(120)
        return True

    def close(self):
        pass


ov5640.Camera = FakeCam

# Taps (portrait, 2026-11-24): Home > Scan tile, then on every later screen the centre of its selected
# button (first button by default), or the screen centre on screens without buttons (QR display: exit).
# Back on the home screen after the scan, the test ends.
st = {"n": 0, "taps": 0}
def fake_gesture():
    st["n"] += 1
    if st["n"] % 20:          # idle polls between taps (the screen settles, GC resumes)
        return None
    scr = hb.screen
    name = type(scr).__name__
    if name == "HomeScreen":
        if st.get("scanned"):
            raise KeyboardInterrupt
        if st.get("home_tapped"):
            return None       # the scan screen is starting (hb.screen not switched yet)
        st["home_tapped"] = True
        return ("tap", 160, 140)
    if name == "ScanScreen":
        return None
    st["taps"] += 1
    if st["taps"] > 40:
        raise KeyboardInterrupt
    btns = getattr(scr, "buttons", None)
    if btns:
        b = btns[getattr(scr, "selected_button", 0) or 0]
        return ("tap", b.screen_x + b.width // 2, b.screen_y - getattr(b, "scroll_y", 0) + b.height // 2)
    return ("tap", 160, 240)
hb._read_gesture = fake_gesture
qr = {"n": 0}
def fake_panel():
    # the animated QR screen polls the panel itself: tap after a few frames to exit
    if type(hb.screen).__name__ == "QRDisplayScreen":
        qr["n"] += 1
        if 30 < qr["n"] <= 32:           # finger down for two reads, then lifted
            return (160, 240)
    return None
hb.panel.read = fake_panel

orig = ssapp.App.run_screen
def logged(self, cls, **kw):
    gc.collect()
    free = gc.mem_free()
    r = orig(self, cls, **kw)
    if cls.__name__ == "ScanScreen":
        st["scanned"] = True
    print("SCREEN %-34s -> %r   free before %d" % (cls.__name__, r, free))
    return r
ssapp.App.run_screen = logged
try:
    app.start()
except KeyboardInterrupt:
    pass
print("done; frames", state["i"], "taps", st["taps"], "free", gc.mem_free())
