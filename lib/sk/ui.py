# Custos-Touch: "From SeedKeeper" (load) and "Save to SeedKeeper" (backup) screens (the flow of Custos OS's SeedKeeper views:
# insert card -> PIN -> choose seed -> optional passphrase). Returns the words to ssapp.seeds, which
# finalizes them like a scanned SeedQR. Nothing is written to the board.
import hashlib
import time

from machine import Pin

from seedsigner.gui.components import Fonts, GUIConstants, SeedSignerIconConstants as Icons
from seedsigner.gui.screens.screen import (RET_CODE__BACK_BUTTON as BACK, ButtonListScreen, ButtonOption,
                                            LargeIconStatusScreen, WarningScreen, DireWarningScreen, ErrorScreen)
from sk import t1
from sk.pin import PinScreen
from sk.sec1210 import ICC_ABSENT, SEC1210, ReaderError
from sk.seedkeeper import (PIN_TRIES, TYPE_BIP39, TYPE_MASTERSEED, SeedKeeper, SeedKeeperError, WrongPinError,
                           build_seed_secret, secret_size_on_card)

# Smart card plate: GPIO44 high -> 3V3 switch -> MT3608 5.1 V boost -> SEC1210 (power-on reset ~20 ms).
# The SeSi+ test board has its own supply; the pin is unconnected there.
READER_POWER_PIN = 44


def _busy(text):
    """A plain 'working' screen while the card is busy (no input)."""
    from seedsigner.gui.renderer import Renderer
    r = Renderer.get_instance()
    d = r.draw
    d.rectangle((0, 0, r.canvas_width, r.canvas_height), fill=GUIConstants.BACKGROUND_COLOR)
    font = Fonts.get_font(GUIConstants.get_body_font_name(), GUIConstants.get_body_font_size() + 2)
    d.text((r.canvas_width // 2, r.canvas_height // 2), text, fill=GUIConstants.BODY_FONT_COLOR, font=font, anchor="mm")
    r.show_image(full=True)


def _error(app, headline, text):
    app.run_screen(ErrorScreen, title="SeedKeeper", status_headline=headline, text=text,
                   button_data=[ButtonOption("OK")])


def _wait_for_card(app, reader):
    """True once a card is in the reader, False if the user backs out."""
    for _ in range(5):                       # the reader may still be starting after power-on
        try:
            reader.slot_status()
            break
        except ReaderError:
            time.sleep_ms(100)
    while True:
        try:
            if reader.slot_status() != ICC_ABSENT:
                return True
            n = app.run_screen(LargeIconStatusScreen, title="SeedKeeper", status_icon_name=Icons.INFO,
                               status_color=GUIConstants.ACCENT_COLOR, status_headline="Insert your card",
                               text="Put the SeedKeeper card in the reader, chip side down.",
                               button_data=[ButtonOption("Continue")])
        except ReaderError:
            n = app.run_screen(WarningScreen, title="SeedKeeper", status_headline="No card reader",
                               text="The smart card reader does not answer.",
                               button_data=[ButtonOption("Try again")])
        if n == BACK:
            return False


def _unlock(app, sk, tries):
    """PIN entry until the card accepts it. False if the user backs out or the card is locked."""
    while True:
        if tries == 0:
            _error(app, "Card locked", "Too many wrong PINs. This card's PIN is blocked.")
            return False
        pin = app.run_screen(PinScreen, title="SeedKeeper PIN")
        if pin == BACK:
            return False
        _busy("Checking PIN...")
        try:
            sk.verify_pin(pin)
            return True
        except WrongPinError as e:
            tries = e.tries_left
            if tries:
                text = "%d attempt%s left." % (tries, "" if tries == 1 else "s")
                if tries == 1:
                    text += "\nThe next wrong PIN locks the card."
                app.run_screen(WarningScreen, title="SeedKeeper", status_headline="Incorrect PIN", text=text,
                               button_data=[ButtonOption("Try again")])
        finally:
            pin = None


def _choose(app, seeds):
    if len(seeds) == 1:
        return seeds[0]
    labels = []
    for h in seeds:
        labels.append(ButtonOption(h["label"] or "Seed %d" % h["id"], Icons.FINGERPRINT))
    n = app.run_screen(ButtonListScreen, title="Choose a seed", is_button_text_centered=False, button_data=labels)
    return None if n == BACK else seeds[n]


def _with_card(app, fn):
    """Power the reader, wait for a card, open the applet and return fn(sk, status). None if the user
    backs out or something fails (shown on screen)."""
    power = Pin(READER_POWER_PIN, Pin.OUT, value=1)
    time.sleep_ms(30)
    reader = None
    try:
        reader = SEC1210()
        if not _wait_for_card(app, reader):
            return None
        _busy("Reading card...")
        transport, _atr = t1.connect(reader)
        sk = SeedKeeper(transport)
        return fn(sk, sk.open())
    except (ReaderError, SeedKeeperError) as e:
        _error(app, "Card error", str(e) or type(e).__name__)
        return None
    finally:
        if reader is not None:
            reader.power_off()
        power.value(0)


def import_seed(app):
    """Read a seed from a SeedKeeper card. Returns (words, passphrase) or None."""
    def run(sk, status):
        if not status.get("setup_done"):
            _error(app, "Card not set up", "This SeedKeeper has no PIN yet, so it holds no seeds.")
            return None
        if not _unlock(app, sk, status.get("pin_tries")):
            return None
        _busy("Reading seeds...")
        seeds = [h for h in sk.list_importable() if h["type"] in (TYPE_BIP39, TYPE_MASTERSEED)]
        if not seeds:
            _error(app, "No seed found", "This card holds no BIP-39 seed that may be exported in plain text.")
            return None
        h = _choose(app, seeds)
        if h is None:
            return None
        _busy("Loading seed...")
        mnemonic, passphrase = sk.export_mnemonic(h)
        words = mnemonic.split()
        mnemonic = None
        from embit import bip39
        if not bip39.mnemonic_is_valid(" ".join(words)):
            words = passphrase = None
            _error(app, "Invalid seed", "The seed on the card failed its checksum.")
            return None
        if passphrase:
            n = app.run_screen(WarningScreen, title="Passphrase", status_icon_name=Icons.PASSPHRASE,
                               status_color=GUIConstants.ACCENT_COLOR, status_headline="Passphrase on card",
                               text="This seed has a BIP-39 passphrase stored with it.",
                               button_data=[ButtonOption("Use passphrase"), ButtonOption("Without passphrase")])
            if n == BACK:
                return None
            if n == 1:
                passphrase = ""
        return words, passphrase or ""
    return _with_card(app, run)


# -- Save a seed (Custos OS's ExportSeedToCardView) --------------------------------------------
SAVE_TITLE = "Save to card"


def _short(label):
    return label if len(label) <= 20 else label[:18] + ".."


def _set_up_card(app, sk):
    """A new card has no PIN: ask for one twice, set it and log in. False if the user backs out."""
    if app.run_screen(WarningScreen, title=SAVE_TITLE, status_headline="New card",
                      text="This card has no PIN yet. Set one now, then save the seed.",
                      button_data=[ButtonOption("Set up card")]) == BACK:
        return False
    while True:
        pins = []
        for title in ("New PIN", "Repeat PIN"):
            pin = app.run_screen(PinScreen, title=title)
            if pin == BACK:
                return False
            pins.append(pin)
        if pins[0] == pins[1]:
            break
        if app.run_screen(WarningScreen, title=SAVE_TITLE, status_headline="Check the PIN",
                          text="The two PINs are not the same.", button_data=[ButtonOption("Try again")]) == BACK:
            return False
    if app.run_screen(DireWarningScreen, title=SAVE_TITLE, status_headline="No recovery!",
                      text="%d wrong PINs lock the card for good. A forgotten PIN can't be reset." % PIN_TRIES,
                      button_data=[ButtonOption("Set this PIN")]) == BACK:
        return False
    _busy("Setting up card...")
    sk.setup(pins[0])
    sk.verify_pin(pins[0])
    return True


def save_seed(app, words, passphrase, seed_bytes, label, note=None):
    """Write a seed to a SeedKeeper card and read it back. True when it is on the card and checked.
    seed_bytes must be the master seed of these words with this passphrase."""
    def run(sk, status):
        if not status.get("setup_done"):
            if not _set_up_card(app, sk):
                return False
            status = sk.status
        elif not _unlock(app, sk, status.get("pin_tries")):
            return False
        _busy("Reading card...")
        header, secret = build_seed_secret(status["protocol"][1], " ".join(words), passphrase, label, seed_bytes)
        needed, free = secret_size_on_card(header, secret), sk.free_memory()
        if needed > free:
            _error(app, "Card is full", "The seed needs %d bytes, the card has %d left." % (needed, free))
            return False
        fingerprint = hashlib.sha256(secret).digest()[:4].hex()
        for h in sk.list_headers():
            if h["fingerprint"] == fingerprint:
                if app.run_screen(WarningScreen, title=SAVE_TITLE, status_headline="Already saved",
                                  text='This seed is on the card as "%s".' % _short(h["label"]),
                                  button_data=[ButtonOption("Save another copy")]) == BACK:
                    return False
                break
        if app.run_screen(DireWarningScreen, title=SAVE_TITLE, status_headline="Save this seed?",
                          text='"%s"\n%s' % (_short(label), note or "Anyone with the card and its PIN can read it."),
                          button_data=[ButtonOption("Save")]) == BACK:
            return False
        _busy("Saving, keep card in...")
        try:
            sid = sk.import_secret(header, secret)
            _busy("Checking the copy...")
            sk.verify_saved(sid, header, secret)
        except (ReaderError, SeedKeeperError) as e:
            _error(app, "Not saved safely", "Do not rely on this card copy: %s." % (str(e) or type(e).__name__))
            return False
        app.run_screen(LargeIconStatusScreen, title=SAVE_TITLE, status_headline="Success!", show_back_button=False,
                       text='Saved as "%s" and read back correctly.' % _short(label),
                       button_data=[ButtonOption("OK")])
        return True
    return bool(_with_card(app, run))
