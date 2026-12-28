# Satochip SeedKeeper applet, the parts needed to load and save a seed: select, status, secure channel,
# card setup, PIN, list secret headers, plaintext export and import, and the mnemonic layouts. Ported from pysatochip
# 0.6a (CardConnector.py, SecureChannel.py, CardDataParser.py; LGPL) and Custos OS's
# seedsigner/helpers/seedkeeper.py (list_importable, export_mnemonic, verify_pin, initialize,
# build_seed_secret, import_secret).
#
# Secure channel (pysatochip SecureChannel): ECDH on secp256k1 with an ephemeral key; the shared
# secret is the x coordinate of the shared point; key = HMAC-SHA1(secret, "sc_key")[:16],
# mac key = HMAC-SHA1(secret, "sc_mac"); commands are AES-128-CBC (PKCS#7) with IV = 12 random
# bytes + a counter (odd, +2 per command), MAC = HMAC-SHA1(iv | len(ct) | ct).
import hashlib
import os

import cryptolib
import secp256k1

CLA = 0xB0
SEEDKEEPER_AID = b"SeedKeeper"
INS_GET_STATUS = 0x3C
INS_SETUP = 0x2A
INS_VERIFY_PIN = 0x42
INS_INIT_SC = 0x81
INS_PROCESS_SC = 0x82
INS_GET_AUTHENTIKEY = 0x73
INS_SET_AUTHENTIKEY_PUBKEY = 0x75
INS_IMPORT_SECRET = 0xA1
INS_EXPORT_SECRET = 0xA2
INS_LIST_HEADERS = 0xA6
INS_SEEDKEEPER_STATUS = 0xA7
_PLAIN_INS = (0xA4, INS_INIT_SC, INS_PROCESS_SC, 0xFF, INS_GET_STATUS)   # never encrypted

TYPE_MASTERSEED = 0x10
TYPE_BIP39 = 0x30
TYPE_ELECTRUM = 0x40
EXPORT_PLAINTEXT_ALLOWED = 0x01
PIN_TRIES = 5             # wrong PINs before a card set up here locks (as Custos OS)
IMPORT_CHUNK = 128

EC_UNCOMPRESSED = getattr(secp256k1, "EC_UNCOMPRESSED", 2)


class SeedKeeperError(Exception):
    pass


class WrongPinError(SeedKeeperError):
    def __init__(self, msg, tries_left):
        super().__init__(msg)
        self.tries_left = tries_left


def _hmac_sha1(key, msg):
    if len(key) > 64:
        key = hashlib.sha1(key).digest()
    key = bytes(key) + b"\x00" * (64 - len(key))
    inner = hashlib.sha1(bytes(k ^ 0x36 for k in key))
    inner.update(msg)
    outer = hashlib.sha1(bytes(k ^ 0x5C for k in key))
    outer.update(inner.digest())
    return outer.digest()


def _sha256(data):
    return hashlib.sha256(bytes(data)).digest()


def _pubkey_from_x(coordx, msg, der_sig):
    """The card sends only x and a signature by that key over msg (pysatochip
    get_pubkey_from_signature): the right y is the one whose key verifies the signature."""
    h = _sha256(msg)
    sig = secp256k1.ecdsa_signature_normalize(secp256k1.ecdsa_signature_parse_der(bytes(der_sig)))
    for prefix in (2, 3):
        try:
            pk = secp256k1.ec_pubkey_parse(bytes((prefix,)) + bytes(coordx))
        except Exception:
            continue
        if secp256k1.ecdsa_verify(sig, h, pk):
            return pk
    raise SeedKeeperError("card signature did not verify")


def _verify(data, der_sig, pubkey):
    sig = secp256k1.ecdsa_signature_normalize(secp256k1.ecdsa_signature_parse_der(bytes(der_sig)))
    if not secp256k1.ecdsa_verify(sig, _sha256(data), pubkey):
        raise SeedKeeperError("secret signature did not verify")


def _signed_x(response):
    """[len | coordx | siglen | sig] -> (coordx, signed message, sig, rest)"""
    n = (response[0] << 8) | response[1]
    msg = response[:2 + n]
    m = (response[2 + n] << 8) | response[3 + n]
    sig = response[4 + n:4 + n + m]
    if not m:
        raise SeedKeeperError("signature missing")
    return response[2:2 + n], msg, sig, response[4 + n + m:]


def _prefixed(data):
    """[len][data], the card's layout for every variable-length field."""
    if len(data) > 255:
        raise SeedKeeperError("a field is too long for the card")
    return bytes((len(data),)) + bytes(data)


def build_seed_secret(protocol_minor, mnemonic, passphrase, label, seed_bytes):
    """Custos build_seed_secret -> (header, secret), laid out as export_mnemonic() reads them.
    Protocol 0.1 cards only know the plain BIP-39 type; newer ones get the master seed + BIP-39.
    seed_bytes is the master seed this device derived from mnemonic + passphrase."""
    label = label.encode()
    if len(label) > 127:
        raise SeedKeeperError("label too long")
    if protocol_minor <= 1:
        stype, subtype = TYPE_BIP39, 0
        secret = _prefixed(mnemonic.encode()) + _prefixed(passphrase.encode())
    else:
        from embit import bip39
        stype, subtype = TYPE_MASTERSEED, 1
        secret = (_prefixed(seed_bytes) + b"\x00"            # 0 = English wordlist
                  + _prefixed(bip39.mnemonic_to_bytes(mnemonic)) + _prefixed(passphrase.encode()))
    # id(2) type origin export_rights counters(3) fingerprint(4) subtype rfu label_len label
    header = (bytes((0, 0, stype, 0, EXPORT_PLAINTEXT_ALLOWED)) + bytes(7) + bytes((subtype, 0))
              + _prefixed(label))
    return header, secret


def secret_size_on_card(header, secret):
    """Card memory needed: the applet pads the secret to 16 bytes, always adding at least one."""
    return len(header) + len(secret) + 16 - len(secret) % 16


class SeedKeeper:
    def __init__(self, transport):
        self.t = transport
        self.status = None
        self.authentikey = None
        self._key = None

    # -- transport ------------------------------------------------------------------------
    def _raw(self, apdu):
        r = self.t.transceive(bytes(apdu))
        return r[:-2], (r[-2] << 8) | r[-1]

    def send(self, apdu):
        """pysatochip card_transmit: encrypted when the card uses a secure channel."""
        ins = apdu[1]
        secure = self._key is not None and ins not in _PLAIN_INS
        data, sw = self._raw(self._encrypt(apdu) if secure else apdu)
        if sw == 0x9000 and secure:
            data = self._decrypt(data)
        return data, sw

    # -- secure channel ---------------------------------------------------------------------
    def init_secure_channel(self):
        while True:
            priv = os.urandom(32)
            if secp256k1.ec_seckey_verify(priv):
                break
        pub = secp256k1.ec_pubkey_serialize(secp256k1.ec_pubkey_create(priv), EC_UNCOMPRESSED)
        data, sw = self._raw(bytes((CLA, INS_INIT_SC, 0, 0, len(pub))) + pub)
        if sw != 0x9000:
            raise SeedKeeperError("secure channel refused (%04X)" % sw)
        coordx, msg, sig, _rest = _signed_x(data)
        shared = bytearray(_pubkey_from_x(coordx, msg, sig))
        secp256k1.ec_pubkey_tweak_mul(shared, priv)
        secret = secp256k1.ec_pubkey_serialize(shared, EC_UNCOMPRESSED)[1:33]
        self._key = _hmac_sha1(secret, b"sc_key")[:16]
        self._mac = _hmac_sha1(secret, b"sc_mac")
        self._iv_counter = 1

    def _encrypt(self, apdu):
        iv = os.urandom(12) + self._iv_counter.to_bytes(4, "big")
        self._iv_counter += 2
        pad = 16 - len(apdu) % 16
        ct = cryptolib.aes(self._key, 2, iv).encrypt(bytes(apdu) + bytes((pad,)) * pad)
        mac = _hmac_sha1(self._mac, iv + len(ct).to_bytes(2, "big") + ct)
        data = iv + len(ct).to_bytes(2, "big") + ct + len(mac).to_bytes(2, "big") + mac
        return bytes((CLA, INS_PROCESS_SC, 0, 0, len(data))) + data

    def _decrypt(self, data):
        if not data:
            return data
        if len(data) < 18:
            raise SeedKeeperError("encrypted answer too short")
        iv = bytes(data[:16])
        n = (data[16] << 8) | data[17]
        ct = bytes(data[18:18 + n])
        if len(ct) != n or n % 16:
            raise SeedKeeperError("encrypted answer has the wrong length")
        pt = cryptolib.aes(self._key, 2, iv).decrypt(ct)
        pad = pt[-1]
        if not 1 <= pad <= 16:
            raise SeedKeeperError("bad padding in encrypted answer")
        return pt[:-pad]

    # -- applet -------------------------------------------------------------------------
    def select(self):
        data, sw = self._raw(bytes((0x00, 0xA4, 0x04, 0x00, len(SEEDKEEPER_AID))) + SEEDKEEPER_AID)
        if sw != 0x9000:
            raise SeedKeeperError("no SeedKeeper applet on this card (%04X)" % sw)

    def get_status(self):
        data, sw = self._raw(bytes((CLA, INS_GET_STATUS, 0, 0)))
        if sw == 0x9C04:
            self.status = {"setup_done": False, "needs_secure_channel": False}
            return self.status
        if sw != 0x9000:
            raise SeedKeeperError("status failed (%04X)" % sw)
        d = {"protocol": (data[0], data[1]), "applet": (data[2], data[3])}
        if len(data) >= 8:
            d["pin_tries"] = data[4]
            d["puk_tries"] = data[5]
        d["setup_done"] = data[10] != 0 if len(data) >= 11 else True
        d["needs_secure_channel"] = data[11] != 0 if len(data) >= 12 else False
        self.status = d
        return d

    def open(self):
        """Custos connect(): select, status, secure channel if the card wants one."""
        self.select()
        st = self.get_status()
        if st.get("needs_secure_channel"):
            self.init_secure_channel()
        return st

    def verify_pin(self, pin):
        pin = pin.encode() if isinstance(pin, str) else bytes(pin)
        _data, sw = self.send(bytes((CLA, INS_VERIFY_PIN, 0, 0, len(pin))) + pin)
        if sw == 0x9000:
            return
        if sw & 0xFFC0 == 0x63C0:
            left = sw & 0x3F
            raise WrongPinError("Incorrect PIN, %d tries left" % left, left)
        if sw == 0x9C0C:
            raise WrongPinError("PIN blocked", 0)
        if sw == 0x9C0F:
            raise SeedKeeperError("PIN must be 4-16 characters")
        raise SeedKeeperError("PIN refused (%04X)" % sw)

    def setup(self, pin):
        """First-time setup: set the PIN (pysatochip card_setup with satochip_cli's parameters). The
        PUK and the unused second PIN are random and forgotten, as Custos OS and Satochip's tool do."""
        pin = pin.encode()
        if not 4 <= len(pin) <= 16:
            raise SeedKeeperError("PIN must be 4-16 characters")
        body = (_prefixed(b"Muscle00")
                + bytes((PIN_TRIES, 1)) + _prefixed(pin) + _prefixed(os.urandom(16))
                + bytes((1, 1)) + _prefixed(os.urandom(16)) + _prefixed(os.urandom(16))
                + b"\x00\x20\x00\x00\x01\x01\x01")          # memory sizes, ACLs (reserved)
        _data, sw = self.send(bytes((CLA, INS_SETUP, 0, 0, len(body))) + body)
        if sw != 0x9000:
            raise SeedKeeperError("card setup refused (%04X)" % sw)
        if not self.get_status().get("setup_done"):
            raise SeedKeeperError("the card still reports it is not set up")

    def free_memory(self):
        data, sw = self.send(bytes((CLA, INS_SEEDKEEPER_STATUS, 0, 0)))
        if sw != 0x9000 or len(data) < 6:
            raise SeedKeeperError("reading card memory failed (%04X)" % sw)
        return (data[4] << 8) | data[5]

    def import_secret(self, header, secret):
        """Plaintext import (pysatochip seedkeeper_import_secret with sid_pubkey=None; the secure
        channel still encrypts it on the wire). Returns the new secret's id."""
        def step(p2, body):
            data, sw = self.send(bytes((CLA, INS_IMPORT_SECRET, 0x01, p2, len(body))) + body)
            if sw == 0x9C01:
                raise SeedKeeperError("the card is full")
            if sw != 0x9000:
                raise SeedKeeperError("the card refused the secret (%04X)" % sw)
            return data
        padded = len(secret) + 16 - len(secret) % 16
        step(1, header[2:] + padded.to_bytes(2, "big"))
        off = 0
        while len(secret) - off > IMPORT_CHUNK:
            step(2, IMPORT_CHUNK.to_bytes(2, "big") + secret[off:off + IMPORT_CHUNK])
            off += IMPORT_CHUNK
        data = step(3, (len(secret) - off).to_bytes(2, "big") + secret[off:])
        if len(data) < 6 or bytes(data[2:6]) != _sha256(secret)[:4]:
            raise SeedKeeperError("the card stored different data")
        return (data[0] << 8) | data[1]

    def verify_saved(self, sid, header, secret):
        """Read the secret back (signature and fingerprint are checked too) and compare it all."""
        h, raw = self.export_secret(sid)
        if raw != secret or h["header"][12] != header[12] or h["type"] != header[2] \
                or h["export_rights"] != header[4] or h["header"][14:] != header[14:]:
            raise SeedKeeperError("the card returned different data")

    @staticmethod
    def _header(r):
        if len(r) < 15:
            raise SeedKeeperError("secret header too short")
        n = r[14]
        label = bytes(r[15:15 + n])
        try:
            label = label.decode()
        except UnicodeError:
            label = str(label)
        return {"id": (r[0] << 8) | r[1], "type": r[2], "origin": r[3], "export_rights": r[4],
                "fingerprint": bytes(r[8:12]).hex(), "subtype": r[12], "label": label,
                "header": bytes(r[:15 + n])}

    def list_headers(self):
        out = []
        p2 = 1
        while True:
            data, sw = self.send(bytes((CLA, INS_LIST_HEADERS, 0, p2)))
            if sw == 0x9C12:
                return out                       # no more objects
            if sw == 0x9C04:
                raise SeedKeeperError("SeedKeeper is not set up")
            if sw != 0x9000:
                raise SeedKeeperError("listing secrets failed (%04X)" % sw)
            out.append(self._header(data))
            p2 = 2

    def list_importable(self):
        """Custos list_importable: seeds that can be exported in plaintext."""
        out = []
        for h in self.list_headers():
            if h["export_rights"] != EXPORT_PLAINTEXT_ALLOWED:
                continue
            if h["type"] in (TYPE_BIP39, TYPE_ELECTRUM) or (h["type"] == TYPE_MASTERSEED and h["subtype"] == 1):
                out.append(h)
        return out

    def get_authentikey(self):
        """pysatochip card_bip32_get_authentikey + card_bip32_set_authentikey_pubkey."""
        data, sw = self.send(bytes((CLA, INS_GET_AUTHENTIKEY, 0, 0)))
        if sw != 0x9000:
            raise SeedKeeperError("authentikey failed (%04X)" % sw)
        coordx, msg, sig, _rest = _signed_x(data)
        pk = _pubkey_from_x(coordx, msg, sig)
        coordy = secp256k1.ec_pubkey_serialize(pk, EC_UNCOMPRESSED)[33:]
        body = bytes(data) + bytes(((len(coordy) & 0xFF00), len(coordy) & 0xFF)) + coordy
        self.send(bytes((CLA, INS_SET_AUTHENTIKEY_PUBKEY, 0, 0, len(body))) + body)
        self.authentikey = pk
        return pk

    def export_secret(self, sid):
        """Plaintext export (pysatochip seedkeeper_export_secret with sid_pubkey=None)."""
        if self.authentikey is None:
            self.get_authentikey()
        body = bytes(((sid >> 8) & 0xFF, sid & 0xFF))
        data, sw = self.send(bytes((CLA, INS_EXPORT_SECRET, 0x01, 0x01, 2)) + body)
        if sw == 0x9C31:
            raise SeedKeeperError("export not allowed by the card's policy")
        if sw == 0x9C08:
            raise SeedKeeperError("secret not found")
        if sw != 0x9000:
            raise SeedKeeperError("export failed (%04X)" % sw)
        header = self._header(data)
        secret = bytearray()
        while True:
            data, sw = self.send(bytes((CLA, INS_EXPORT_SECRET, 0x01, 0x02, 2)) + body)
            if sw != 0x9000:
                raise SeedKeeperError("export failed (%04X)" % sw)
            n = (data[0] << 8) | data[1]
            secret += data[2:2 + n]
            if n + 2 < len(data):
                off = n + 2
                m = (data[off] << 8) | data[off + 1]
                sign = data[off + 2:off + 2 + m]
                if m != 20:                      # 20 bytes = HMAC (not checked, as pysatochip)
                    _verify(header["header"] + secret, sign, self.authentikey)
                break
        if hashlib.sha256(bytes(secret)).digest()[:4].hex() != header["fingerprint"]:
            raise SeedKeeperError("secret fingerprint mismatch")
        return header, bytes(secret)

    def export_mnemonic(self, header):
        """Custos export_mnemonic -> (mnemonic, passphrase)."""
        _h, raw = self.export_secret(header["id"])
        if not raw:
            raise SeedKeeperError("the card returned an empty secret")
        stype, subtype = header["type"], header["subtype"]
        if stype in (TYPE_BIP39, TYPE_ELECTRUM):
            n = raw[0]
            mnemonic = raw[1:1 + n].decode().strip()
            rest = raw[1 + n:]
            passphrase = rest[1:1 + rest[0]].decode() if rest else ""
            return mnemonic, passphrase
        if stype == TYPE_MASTERSEED and subtype == 1:
            off = 1 + raw[0]                     # skip the masterseed
            wordlist = raw[off]
            off += 1
            n = raw[off]
            entropy = raw[off + 1:off + 1 + n]
            off += 1 + n
            passphrase = ""
            if off < len(raw):
                passphrase = raw[off + 1:off + 1 + raw[off]].decode()
            if wordlist != 0:
                raise SeedKeeperError("seed stored with a non-English wordlist")
            from embit import bip39
            return bip39.mnemonic_from_bytes(entropy), passphrase
        raise SeedKeeperError("unsupported secret type %02x" % stype)
