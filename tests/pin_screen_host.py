# The touch keyboard (lib/ssapp/keypad.py) and PIN screen (lib/sk/pin.py) under the unix port: real taps on every key, plus page images.
#   MICROPYPATH=lib/compat:lib:. micropython -X heapsize=16M tests/pin_screen_host.py OUTDIR
import sys
from seedsigner.gui.renderer import Renderer
Renderer.configure_instance()
import seedsigner.gui.touch
from seedsigner.hardware.buttons import HardwareButtons, TouchReturn
from sk import pin as P
from ssapp import keypad as T
from PIL import _pal
R = Renderer.get_instance(); hb = HardwareButtons.get_instance()
class C: screensaver_activation_ms = 10**9; is_screensaver_start_allowed = False
hb.controller = C()
def shot(name):
    im = R.canvas; rgb = _pal._rgb
    with open("%s/%s.ppm" % (sys.argv[1], name), "wb") as f:
        f.write(b"P6 %d %d 255\n" % (im.width, im.height)); f.write(b"".join([bytes(rgb[3 * i:3 * i + 3]) for i in bytes(im._buf)]))
def pos(page, k):
    s = P.PinScreen(title="x"); s._set_page(page)
    q = [q for q in s.keys if q[0] == k][0]; return (q[1] + q[3]) // 2, (q[2] + q[4]) // 2
def run(taps):
    for t in taps: hb.inject_tap(*t)
    r = P.PinScreen(title="SeedKeeper PIN").display(); assert not hb._taps, "ended early"; return r
N, A, SH, SY = T.NUM, T.ABC, T.SHIFT, T.SYM
n = lambda k: pos(N, k)
assert run([n(c) for c in "1234"] + [n("ok")]) == "1234"
assert run([n(c) for c in "7890"] + [n("del"), n("5"), n("6"), n("ok")]) == "78956"
assert run([n(c) for c in "123"] + [n("ok"), n("4"), n("ok")]) == "1234"          # OK is off below 4
assert run([n("1")] * 20 + [n("ok")]) == "1" * 16
assert run([n("del"), n("1"), (25, 25)]) == P.BACK
al = "abcdefghijklmnopqrstuvwxyz"
for i in range(0, 26, 13):
    w = al[i:i + 13]
    assert run([n("abc")] + [pos(A, c) for c in w] + [pos(A, "ok")]) == w
    t = [n("abc")]
    for c in w.upper(): t += [pos(A, "shift"), pos(SH, c)]                     # back to small letters by itself
    assert run(t + [pos(A, "ok")]) == w.upper()
sym = [chr(c) for c in range(33, 127) if not (chr(c).isdigit() or chr(c).isalpha())]
assert len(sym) == 32
for i in (0, 16):
    assert run([n("abc"), pos(A, "#+=")] + [pos(SY, c) for c in sym[i:i + 16]] + [pos(SY, "ok")]) == "".join(sym[i:i + 16])
assert run([n("abc"), pos(A, "a"), pos(A, "space"), pos(A, "123"), n("1"), n("2"), n("ok")]) == "a 12"
# geometry: on screen, no overlap, centred, every pixel of the pad in at most one key
s = P.PinScreen(title="SeedKeeper PIN")
for page in (N, A, SH, SY):
    s._set_page(page); sizes = []
    for k, x0, y0, x1, y1 in s.keys:
        assert 0 <= x0 < x1 < 320 and T.KEYS_Y <= y0 < y1 < 480; sizes.append(x1 - x0 + 1)
    for y in set(k[2] for k in s.keys):
        row = sorted([k[1:] for k in s.keys if k[2] == y]); assert abs(row[0][0] - (319 - row[-1][2])) <= 2, (page, row)
        for a, b in zip(row, row[1:]): assert a[2] < b[0]
    print("page", page, "narrowest key", min(sizes), "px")
# press, slide off, release: OK must not fire
s = P.PinScreen(title="SeedKeeper PIN"); s._render(); s.text = "1234"; x, y = n("ok")
assert s.touch_down(x, y); s.touch_move(x, y - 100); s.touch_up()
s.touch_down(x, y)
try: s.touch_up(); assert 0
except TouchReturn as e: assert e.value == "1234"
for name, page, p in (("1num_empty", N, ""), ("2num", N, "123456"), ("3abc", A, "x" * 12), ("4shift", SH, "xx"), ("5sym", SY, "x" * 16)):
    s = P.PinScreen(title="SeedKeeper PIN"); s.text = p; s._set_page(page); s._render(); shot(name)
# text entry
import time
class App:
    def run_screen(self, cls, **kw): return cls(**kw).display()
def text(start, taps):
    for t in taps: hb.inject_tap(*t)
    r = T.enter_text(App(), "Card label", start); assert not hb._taps; return r
a = lambda k: pos(A, k)
at = lambda i: (12 + (i % 26) * 11, 50 + 14 + (i // 26) * 28)
assert T.TextScreen(title="x")._layout()[0] == 26
assert text("", [a("ok")]) == {"passphrase": ""}
assert text("73c5", [a("ok")]) == {"passphrase": "73c5"}
assert text("abc", [a("x"), (20, 20)]) == {"passphrase": "abcx", "is_back_button": True}
assert text("abcd", [at(2), a("x"), a("space"), at(0), a("del"), a("y"), at(20), a("z"), a("ok")]) == {"passphrase": "yabx cdz"}
assert text(al * 2, [at(1), a("del"), a("ok")])["passphrase"] == al + al[1:]           # first line shown is 1: rows are lines 1, 2
assert text("", [a("shift"), a("shift")] + [pos(SH, "q"[0].upper())] * 3 + [a("shift"), a("q"), a("ok")])["passphrase"] == "QQQq"   # caps lock
assert text("x" * 255, [a("q"), a("ok")])["passphrase"] == "x" * 255
# a held finger through the real gesture loop: delete repeats, a short press deletes once
class Panel:
    def __init__(self, p, ms): self.p = p; self.end = time.ticks_add(time.ticks_ms(), ms)
    def read(self): return self.p if time.ticks_diff(self.end, time.ticks_ms()) > 0 else None
for ms, lo, hi in ((60, 1, 1), (1200, 6, 9)):
    s = T.TextScreen(title="x"); s.text = "y" * 30; s.cursor = 30; s._render(); hb.screen = s
    hb.panel = Panel(a("del"), ms); hb._read_gesture(); hb.panel = None
    assert lo <= 30 - len(s.text) <= hi, (ms, len(s.text))
for name, page, t, caps in (("6label", A, "73c5da0a", 0), ("7empty", A, "", 0), ("8long", SH, "Correct horse battery staple! WWW mmm 1234567", 1), ("9num", N, "abc 123", 0)):
    T.TextScreen.initial_text = t; s = T.TextScreen(title="Card label" if page == A and t else "BIP-39 Passphrase"); s._set_page(page); s.caps = caps; s._render(); shot(name)
# the whole BIP-39 passphrase flow: empty -> "Edit" -> type -> review "Done"
import ssapp
from ssapp import seeds as SS
class Rec(ssapp.App):
    def run_screen(self, cls, **kw):
        if cls is T.TextScreen:
            for t in self.typed.pop(0): hb.inject_tap(*t)
            return super().run_screen(cls, **kw)
        return self.answers.pop(0)
app = Rec(); hb.controller = C()
app.typed = [[a("ok")], [a("t"), a("e"), a("s"), a("t"), a("123"), n("1"), n("ok")]]; app.answers = [0, 1]
seed = SS.Seed(["abandon"] * 11 + ["about"])
assert SS.add_passphrase(app, seed) and seed.passphrase == "test1" and not app.typed and not app.answers
from embit import bip39
assert seed.seed_bytes == bip39.mnemonic_to_seed("abandon " * 11 + "about", "test1")
assert T.TextScreen.initial_text == ""
print("PIN + TEXT SCREENS OK")
