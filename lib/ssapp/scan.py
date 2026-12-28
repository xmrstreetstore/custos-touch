# Scanning: SeedSigner's ScanScreen with a lean decoder (instead of SeedSigner's
# DecodeQR) that understands what this signer uses: Standard/Compact SeedQR, PSBTs as
# animated UR (ur:crypto-psbt) or a single base64 QR. Routing follows ScanView /
# ScanPSBTView / ScanSeedQRView (lib/seedsigner/views/scan_views.py).
import gc
from binascii import a2b_base64

from seedsigner.gui.screens.screen import ButtonOption, WarningScreen, ErrorScreen
from seedsigner.gui.components import SeedSignerIconConstants as Icons
from seedsigner.models.qr_status import DecodeQRStatus as S
from seedsigner.models.settings import SettingsConstants as SC
from ssapp import BACK, Home, forget, SHIELD


def parse_seedqr(payload):
    """Words from a Standard (digits) or Compact (raw entropy) SeedQR payload, or None."""
    from embit import bip39
    wl = bip39.WORDLIST
    try:
        if len(payload) in (48, 96):
            digits = payload.decode()
            if all("0" <= c <= "9" for c in digits):
                words = [wl[int(digits[i:i + 4])] for i in range(0, len(digits), 4)]
                if bip39.mnemonic_is_valid(" ".join(words)):
                    return words
        if len(payload) in (16, 32):
            return bip39.mnemonic_from_bytes(bytes(payload)).split(" ")
    except (ValueError, IndexError, UnicodeError):
        pass
    return None


class Decoder:
    """Duck-types the parts of SeedSigner's DecodeQR that ScanScreen uses."""
    SEED, PSBT, INVALID = "seed", "psbt", "invalid"

    def __init__(self):
        self.kind = None
        self.result = None
        self._ur = None

    def get_percent_complete(self, weight_mixed_frames=False):
        if self._ur is None:
            return 0
        return int(self._ur.estimated_percent_complete() * 100)

    @property
    def is_complete(self):
        return self.kind in (self.SEED, self.PSBT)

    def add_image(self, frame):
        results = frame.qr_results
        if not results:
            return S.FALSE
        return self.add_data(results[0])

    def add_data(self, payload):
        if isinstance(payload, str):
            payload = payload.encode()
        try:
            text = payload.decode()
        except UnicodeError:
            text = ""
        if text[:3].lower() == "ur:":
            from ur.ur_decoder import URDecoder
            _speed_up_ur()
            if self._ur is None:
                self._ur = URDecoder()
            before = self._ur.processed_parts_count()
            self._ur.receive_part(text.lower())
            if self._ur.is_complete():
                r = self._ur.result_message()
                if isinstance(r, Exception) or r.type not in ("crypto-psbt", "psbt"):
                    self.kind = self.INVALID
                    return S.INVALID
                from ur.cbor_lite import CBORDecoder
                self.result = CBORDecoder(r.cbor).decodeBytes()[0]
                self.kind = self.PSBT
                return S.COMPLETE
            return S.PART_EXISTING if before == self._ur.processed_parts_count() else S.PART_COMPLETE
        if text.startswith("cHNidP8"):  # base64 "psbt\xff"
            self.result = a2b_base64(text)
            self.kind = self.PSBT
            return S.COMPLETE
        words = parse_seedqr(payload)
        if words:
            self.result = words
            self.kind = self.SEED
            return S.COMPLETE
        if self._ur is not None:
            return S.FALSE  # stray QR while collecting an animated one
        self.kind = self.INVALID
        return S.INVALID


_UR_FAST = False


def _speed_up_ur():
    """foundation-ur-py's per-byte Python loops -> C (firmware gfx module), as in the
    earlier app."""
    global _UR_FAST
    if _UR_FAST:
        return
    import gfx
    import ur.utils
    import ur.fountain_encoder
    import ur.crc32
    ur.utils.xor_into = gfx.xor_into

    def mix(self, indexes):
        result = bytearray(self.fragment_len)
        for index in indexes:
            gfx.xor_into(result, self.fragments[index])
        return result

    ur.fountain_encoder.FountainEncoder.mix = mix
    try:
        from binascii import crc32
        if crc32(b"123456789") & 0xFFFFFFFF == 0xCBF43926:
            fast = lambda buf: crc32(buf) & 0xFFFFFFFF
            ur.crc32.crc32 = fast
            ur.utils.crc32 = fast
    except ImportError:
        pass
    _UR_FAST = True


def run_scan(app, instructions_text):
    """ScanScreen with a fresh Decoder. Returns the decoder, or None if cancelled."""
    from seedsigner.gui.screens.scan_screens import ScanScreen
    from seedsigner.hardware.camera import CameraConnectionError
    if SHIELD:
        from shsi import scan as shield_scan
        dec = shield_scan.Decoder()
    else:
        dec = Decoder()
    try:
        r = app.run_screen(ScanScreen, instructions_text=instructions_text, decoder=dec)
    except CameraConnectionError:
        # SeedSigner's CameraConnectionErrorView
        app.run_screen(ErrorScreen, title="Hardware Error", status_headline="Cannot access camera",
                       text="Disconnect power and check for a loose camera connection.",
                       button_data=[ButtonOption("Back to Main Menu")])
        raise Home()
    app.reset_screensaver_timeout()
    if r is False:
        return None
    return dec


def invalid_qr(app):
    # SeedSigner's ScanInvalidQRTypeView
    app.run_screen(WarningScreen, title="Error", status_headline="Unknown QR Type",
                   text="QRCode is invalid or is a data format not yet supported.",
                   button_data=[ButtonOption("Back to Main Menu")])
    raise Home()


def wrong_type(app, message, got):
    # ScanView's "Wrong QR Type" ErrorView
    app.run_screen(ErrorScreen, title="Error", status_icon_name=Icons.ERROR, status_headline="Wrong QR Type",
                   text=message + ', received "{}" format'.format(got), button_data=[ButtonOption("Back")])


def scan(app, kind=None, seed=None):
    """ScanView (kind=None, any QR) or ScanPSBTView (kind="psbt")."""
    from ssapp import seeds as SD
    text = "Scan a QR code" if kind is None else "Scan Transaction"
    dec = run_scan(app, text)
    if dec is None:
        return
    if dec.kind == Decoder.INVALID:
        invalid_qr(app)
    if not dec.is_complete:
        return
    if kind == "psbt" and dec.kind != Decoder.PSBT:
        wrong_type(app, "Expected a transaction", "seed: seedqr")
        return
    if SHIELD and dec.kind not in (Decoder.SEED, Decoder.PSBT):
        from shsi import scan as shield_scan
        shield_scan.handle(app, dec)
        return
    if dec.kind == Decoder.SEED:
        s = SD.finalize(app, SD.Seed(dec.result))
        dec = None
        gc.collect()
        SD.seed_options(app, s)
    else:
        raw = dec.result
        dec = None
        gc.collect()
        from ssapp import psbt
        psbt.review_and_sign(app, raw, seed)


def scan_seedqr(app, instructions_text="Scan SeedQR", any_qr=False):
    """ScanSeedQRView. Returns the words; None for a non-SeedQR (any_qr: None instead of
    the error screen); False if cancelled."""
    dec = run_scan(app, instructions_text)
    if dec is None:
        return False
    if dec.kind == Decoder.SEED:
        return dec.result
    if any_qr:
        return None
    if dec.kind == Decoder.INVALID:
        invalid_qr(app)
    wrong_type(app, "Expected a SeedQR", "psbt")
    return None
