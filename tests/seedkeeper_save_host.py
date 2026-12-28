# Save/load seeds on a simulated SeedKeeper card, under the MicroPython unix port (needs cryptolib: build
# with MICROPY_SSL_MBEDTLS=1), with the real screens rendered:
#   MICROPYPATH=lib/compat:lib:. micropython -X heapsize=16M tests/seedkeeper_save_host.py OUTDIR
import sys, os, time, hashlib
import cryptolib, secp256k1
out = sys.argv[1]


class FakePin:
    OUT = IN = 0
    log = []
    def __init__(self, n, mode=None, value=None): self.n = n; self.value(value)
    def value(self, v=None): FakePin.log.append((self.n, v))
class M: pass
m = M(); m.Pin = FakePin; m.UART = None
sys.modules["machine"] = m

from sk import seedkeeper as K, sec1210, t1, ui
sha = lambda d: hashlib.sha256(bytes(d)).digest()
U = K.EC_UNCOMPRESSED


def signed(priv, msg):
    s = secp256k1.ecdsa_signature_serialize_der(secp256k1.ecdsa_sign(sha(msg), priv))
    return bytes(msg) + len(s).to_bytes(2, "big") + s
def pub(priv): return secp256k1.ec_pubkey_serialize(secp256k1.ec_pubkey_create(priv), U)


class Card:
    """The applet's side: secure channel, PIN, setup, import, export."""
    def __init__(self, minor=2, pin=b"1234", free=4000):
        self.minor, self.pin, self.free = minor, pin, free
        self.tries, self.auth, self.secrets, self.ok = 5, os.urandom(32), [], False
        self.corrupt = self.die = False; self.seen = []; self.imp = None

    def reset(self): self.ok = False; self.key = None

    def transceive(self, a):
        assert len(a) <= 260 and a[4] == len(a) - 5 if len(a) > 4 else True
        if a[1] != 0x82:
            assert a[1] in (0xA4, 0x3C, 0x81), "sent unencrypted: %02x" % a[1]
            return self.do(a)
        d = a[5:]; iv, n = d[:16], (d[16] << 8) | d[17]; ct = d[18:18 + n]
        assert d[18 + n:20 + n] == b"\x00\x14" and d[20 + n:] == K._hmac_sha1(self.mac, d[:18 + n])
        pt = cryptolib.aes(self.key, 2, iv).decrypt(ct); r = self.do(pt[:-pt[-1]])
        if r[-2:] != b"\x90\x00" or len(r) == 2: return r
        r = r[:-2]; p = 16 - len(r) % 16; iv = os.urandom(16)
        ct = cryptolib.aes(self.key, 2, iv).encrypt(r + bytes((p,)) * p)
        return iv + len(ct).to_bytes(2, "big") + ct + b"\x90\x00"

    def do(self, a):
        ins, p2, d = a[1], a[3], a[5:]; OK = b"\x90\x00"
        if ins == 0xA4: return OK
        if ins == 0x3C:
            return bytes((0, self.minor, 0, 1, self.tries, 1, 5, 1, 0, 1, int(self.pin is not None), 1)) + OK
        if ins == 0x81:
            e = os.urandom(32); x = pub(e)[1:33]
            s = bytearray(secp256k1.ec_pubkey_parse(d)); secp256k1.ec_pubkey_tweak_mul(s, e)
            s = secp256k1.ec_pubkey_serialize(s, U)[1:33]
            self.key, self.mac = K._hmac_sha1(s, b"sc_key")[:16], K._hmac_sha1(s, b"sc_mac")
            return signed(e, b"\x00\x20" + x) + OK
        self.seen.append(ins)
        if ins == 0x2A:
            assert self.pin is None and d[:9] == b"\x08Muscle00" and d[9:11] == b"\x05\x01"
            self.pin = bytes(d[12:12 + d[11]]); return OK
        if ins == 0x42:
            if self.tries and bytes(d) == self.pin: self.tries = 5; self.ok = True; return OK
            self.tries = max(0, self.tries - 1); return bytes((0x63, 0xC0 | self.tries)) if self.tries else b"\x9c\x0c"
        assert self.ok, "not logged in"
        if ins == 0xA7: return bytes((0, len(self.secrets), 16, 0)) + self.free.to_bytes(2, "big") + bytes(11) + OK
        if ins == 0x73: return signed(self.auth, b"\x00\x20" + pub(self.auth)[1:33]) + OK
        if ins == 0x75: return OK
        if ins == 0xA6:
            self.i = 0 if p2 == 1 else self.i + 1
            return self.secrets[self.i][0] + OK if self.i < len(self.secrets) else b"\x9c\x12"
        if ins == 0xA1:
            if self.die and p2 == 3: raise sec1210.ReaderError("no answer from the reader")
            if p2 == 1:
                assert len(d) == 13 + d[12] + 2
                self.imp = [bytes(d[:-2]), b"", (d[-2] << 8) | d[-1]]; return OK
            n = (d[0] << 8) | d[1]; assert n == len(d) - 2 <= 128; self.imp[1] += d[2:]
            if p2 == 2: return OK
            h, s, padded = self.imp; assert padded == len(s) + 16 - len(s) % 16
            sid = len(self.secrets); fp = sha(s)[:4]
            head = bytes((0, sid)) + h[:3] + bytes(3) + fp + h[10:]
            if self.corrupt: s = s[:-3] + b"zzz"
            self.secrets.append((head, s)); return bytes((0, sid)) + fp + OK
        if ins == 0xA2:
            h, s = self.secrets[(d[0] << 8) | d[1]]
            if p2 == 1: self.off = 0; return h + OK
            c = s[self.off:self.off + 128]; self.off += len(c); r = len(c).to_bytes(2, "big") + c
            if self.off < len(s): return r + OK
            g = signed(self.auth, h + s)[len(h + s):]
            return r + g + OK
        assert 0, ins


class Reader:
    off = 0
    def slot_status(self): return 1
    def power_off(self): Reader.off += 1
card = [None]
ui.SEC1210 = Reader
def _connect(r): card[0].reset(); return card[0], b""
t1.connect = _connect

from seedsigner.gui.renderer import Renderer
Renderer.configure_instance()
import seedsigner.gui.touch
import ssapp
ssapp.SEEDKEEPER = True
from ssapp import seeds as SS
from PIL import _pal

SS.forget = ssapp.forget = lambda *a: None   # keep the patched sk modules
app = ssapp.App()
script, shown, n = [], [], [0]


def run_screen(cls, **kw):
    s = cls(**kw); s._render(); r = Renderer.get_instance(); r.show_image()
    im = r.canvas; data = bytes(im._buf); rgb = _pal._rgb
    with open("%s/%02d_%s.ppm" % (out, n[0], cls.__name__), "wb") as f:
        f.write(b"P6 %d %d 255\n" % (im.width, im.height))
        f.write(b"".join([bytes(rgb[3 * i:3 * i + 3]) for i in data]))
    n[0] += 1
    want, ans = script.pop(0)
    text = " | ".join([str(kw.get(k)) for k in ("title", "custom_title", "status_headline", "text") if kw.get(k)])
    text += " " + str([b.button_label for b in kw.get("button_data") or []])
    shown.append(text)
    assert want in text, (want, text)
    if want == "Card label":
        return dict(passphrase=cls.initial_text if ans is None else ans)
    return ans
app.run_screen = run_screen


def go(name, c, seed, steps, result=None, load=None):
    card[0] = c; script[:] = steps; off = Reader.off; fp = seed.get_fingerprint()
    r = SS._to_seedkeeper(app, seed)
    assert not script, script
    assert r == result, (name, r); assert Reader.off == off + 1 and FakePin.log[-1] == (44, 0)
    assert seed.get_fingerprint() == fp
    if load:
        script[:] = [("PIN", c.pin.decode())] + load[0]
        s = SS._from_seedkeeper(app); assert not script
        assert (s.mnemonic_list, s.passphrase) == (seed.mnemonic_list, load[1]), (s.mnemonic_list, s.passphrase)
        assert load[1] != seed.passphrase or s.seed_bytes == seed.seed_bytes
    print("ok:", name)


W12 = ["abandon"] * 11 + ["about"]
from embit import bip39
W24 = bip39.mnemonic_from_bytes(bytes(range(32))).split()
S12 = SS.Seed(W12); S24 = SS.Seed(W24); SP = SS.Seed(W24, "correct horse battery staple, " * 5)
SAVE, DONE = ("Save this seed?", 0), ("Success!", 0)
for minor in (1, 2):
    go("12 words, protocol 0.%d" % minor, Card(minor), S12, [("Card label", None), ("PIN", "1234"), SAVE, DONE], True, ([], ""))
    go("24 words, own label", Card(minor), S24, [("Card label", "My wallet"), ("PIN", "1234"), SAVE, DONE], True, ([], ""))
    go("24 words + long passphrase", Card(minor), SP, [("Passphrase", 1), ("Card label", None), ("PIN", "1234"), SAVE, DONE],
       True, ([("Passphrase on card", 0)], SP.passphrase))
    go("words only", Card(minor), SP, [("Passphrase", 0), ("Card label", None), ("PIN", "1234"), SAVE, DONE], True, ([], ""))
c = Card(pin=None)
go("new card", c, S12, [("Card label", None), ("New card", 0), ("New PIN", "9876"),
   ("Repeat PIN", "9875"), ("Check the PIN", 0), ("New PIN", "9876"), ("Repeat PIN", "9876"), ("No recovery!", 0), SAVE, DONE], True, ([], ""))
go("duplicate, stop", c, S12, [("Card label", None), ("PIN", "9876"), ("Already saved", ssapp.BACK)], False)
assert len(c.secrets) == 1
c = Card(pin=None)
go("new card, back at warning", c, S12, [("Card label", None), ("New card", 0), ("New PIN", "9876"), ("Repeat PIN", "9876"),
   ("No recovery!", ssapp.BACK)], False); assert c.pin is None
c = Card()
go("wrong PIN, then back at confirm", c, S12, [("Card label", None), ("PIN", "0000"), ("Incorrect PIN", 0), ("PIN", "1234"),
   ("Save this seed?", ssapp.BACK)], False); assert not c.secrets and 0xA1 not in c.seen
c = Card(free=50); go("full card", c, S24, [("Card label", None), ("PIN", "1234"), ("Card is full", 0)], False); assert 0xA1 not in c.seen
c = Card(); c.corrupt = True
go("card stores wrong data", c, S24, [("Card label", None), ("PIN", "1234"), SAVE, ("Not saved safely", 0)], False)
c = Card(); c.die = True
go("card pulled while saving", c, S24, [("Card label", None), ("PIN", "1234"), SAVE, ("Not saved safely", 0)], False)
script[:] = [("Save to SeedKeeper", 2), ("Card label", None), ("PIN", "1234"), SAVE, DONE]; card[0] = Card()
SS.backup_seed(app, S12); assert not script
ssapp.SEEDKEEPER = False; script[:] = [("Export as SeedQR", ssapp.BACK)]; SS.backup_seed(app, S12)
assert "SeedKeeper" not in shown[-1]
print("ALL OK, screens:", n[0])
