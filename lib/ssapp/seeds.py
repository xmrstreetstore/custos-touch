# Seed flows: SeedSigner's seed_views (menus, entry, finalize, passphrase, options,
# backup words + verification, SeedQR export/transcription, xpub export, discard).
# Titles, texts and buttons are copied from lib/seedsigner/views/seed_views.py.
import gc
import random
from binascii import hexlify

from embit import bip39, bip32
from embit.networks import NETWORKS
from seedsigner.gui.screens.screen import (ButtonOption, ButtonListScreen, WarningScreen, DireWarningScreen,
                                            LargeIconStatusScreen)
from seedsigner.gui.components import SeedSignerIconConstants as Icons, FontAwesomeIconConstants as FA
from seedsigner.models.settings import SettingsConstants as SC
from ssapp import BACK, Home, forget, SHIELD

_NET = {SC.MAINNET: "main", SC.TESTNET: "test", SC.REGTEST: "regtest"}


class Seed:
    """BIP-39 seed (English wordlist; ASCII passphrase from the on-screen keyboard, which
    BIP-39's NFKD normalisation leaves unchanged). Provides what SeedSigner's screens and
    QR encoders read from a seedsigner.models.seed.Seed."""
    passphrase_label = SC.LABEL__BIP39_PASSPHRASE
    seedqr_supported = True
    bip85_supported = True
    script_override = None

    def __init__(self, words, passphrase=""):
        self.mnemonic_list = list(words)
        self._passphrase = passphrase
        self._seed_bytes = None
        self._fp = None

    @property
    def passphrase(self):
        return self._passphrase

    def set_passphrase(self, passphrase):
        self._passphrase = passphrase
        self._seed_bytes = None
        self._fp = None

    @property
    def mnemonic_display_list(self):
        return self.mnemonic_list

    @property
    def seed_bytes(self):
        if self._seed_bytes is None:
            self._seed_bytes = bip39.mnemonic_to_seed(" ".join(self.mnemonic_list), self._passphrase)
        return self._seed_bytes

    def root(self, network=SC.MAINNET):
        return bip32.HDKey.from_seed(self.seed_bytes, version=NETWORKS[_NET[network]]["xprv"])

    get_root = root   # SeedSigner's name for it

    def get_fingerprint(self, network=SC.MAINNET):
        if self._fp is None:
            self._fp = hexlify(self.root().my_fingerprint).decode()
        return self._fp

    def detect_version(self, derivation_path, network=SC.MAINNET, sig_type=SC.SINGLE_SIG):
        return bip32.detect_version(derivation_path, default="xpub", network=NETWORKS[_NET[network]])

    def derivation_override(self, sig_type):
        return None


def wordlist():
    return bip39.WORDLIST


# -- SeedsMenuView / LoadSeedView -----------------------------------------------------
def seeds_menu(app):
    while True:
        if not app.seeds:
            seed = load_seed(app)
            if seed is None:
                return
            seed_options(app, seed)
            continue
        net = app.setting(SC.SETTING__NETWORK)
        button_data = [ButtonOption(s.get_fingerprint(net), Icons.FINGERPRINT) for s in app.seeds]
        button_data.append(ButtonOption("Load a seed"))
        n = app.run_screen(ButtonListScreen, title="In-Memory Seeds", is_button_text_centered=False,
                           button_data=button_data)
        if n == BACK:
            return
        if n < len(app.seeds):
            seed_options(app, app.seeds[n])
        else:
            seed = load_seed(app)
            if seed:
                seed_options(app, seed)


def load_seed(app):
    """SeedSigner's LoadSeedView. Returns the finalized Seed, or None."""
    if SHIELD:
        from shsi import seeds as shield
        return shield.load_seed(app)
    SEED_QR = ButtonOption("Scan a SeedQR", Icons.QRCODE)
    TYPE_12WORD = ButtonOption("Enter 12-word seed", FA.KEYBOARD)
    TYPE_24WORD = ButtonOption("Enter 24-word seed", FA.KEYBOARD)
    TYPE_ELECTRUM = ButtonOption("Enter Electrum seed", FA.KEYBOARD)
    CREATE = ButtonOption("Create a seed", Icons.PLUS)
    SEEDKEEPER = ButtonOption("From SeedKeeper", Icons.PASSPHRASE)   # Custos-Touch only
    from ssapp import SEEDKEEPER as HAS_SEEDKEEPER
    while True:
        button_data = ([SEEDKEEPER] if HAS_SEEDKEEPER else []) + [SEED_QR, TYPE_12WORD, TYPE_24WORD]
        if app.setting(SC.SETTING__ELECTRUM_SEEDS) == SC.OPTION__ENABLED:
            button_data.append(TYPE_ELECTRUM)
        button_data.append(CREATE)
        n = app.run_screen(ButtonListScreen, title="Load a Seed", is_button_text_centered=False,
                           button_data=button_data)
        if n == BACK:
            return None
        choice = button_data[n]
        if choice is SEEDKEEPER:
            seed = _from_seedkeeper(app)
            if seed:
                return finalize(app, seed)
        elif choice is SEED_QR:
            from ssapp import scan
            words = scan.scan_seedqr(app)
            if words:
                return finalize(app, Seed(words))
        elif choice in (TYPE_12WORD, TYPE_24WORD):
            words = enter_mnemonic(app, 12 if choice is TYPE_12WORD else 24)
            if words:
                return finalize(app, Seed(words))
        elif choice is TYPE_ELECTRUM:
            app.not_yet_implemented()
        else:
            from ssapp import tools
            tools.tools_menu(app)
            return None


def select_seed(app, title, text=None, psbt=None):
    """SeedSigner's PSBTSelectSeedView / SeedSelectSeedView: pick a loaded seed or load
    one. Returns the Seed or None."""
    if SHIELD:
        from shsi import seeds as shield
        return shield.select_seed(app, title, text, psbt)
    from seedsigner.gui.screens.seed_screens import SeedSelectSeedScreen
    SCAN_SEED = ButtonOption("Scan a seed", Icons.QRCODE)
    TYPE_12WORD = ButtonOption("Enter 12-word seed", FA.KEYBOARD)
    TYPE_24WORD = ButtonOption("Enter 24-word seed", FA.KEYBOARD)
    SEEDKEEPER = ButtonOption("From SeedKeeper", Icons.PASSPHRASE)   # Custos-Touch only
    from ssapp import SEEDKEEPER as HAS_SEEDKEEPER
    net = app.setting(SC.SETTING__NETWORK)
    button_data = []
    for s in app.seeds:
        label = s.get_fingerprint(net)
        if psbt is not None:
            from ssapp import psbt as P
            if not P.has_matching_input_fingerprint(psbt, s):
                label = "{} (?)".format(label)
        button_data.append(ButtonOption(label, Icons.FINGERPRINT))
    if HAS_SEEDKEEPER:
        button_data.append(SEEDKEEPER)
    button_data += [SCAN_SEED, TYPE_12WORD, TYPE_24WORD]
    if text is None:
        n = app.run_screen(ButtonListScreen, title=title, is_button_text_centered=False, button_data=button_data)
    else:
        n = app.run_screen(SeedSelectSeedScreen, title=title, text=text, is_button_text_centered=False,
                           button_data=button_data)
    if n == BACK:
        return None
    if n < len(app.seeds):
        return app.seeds[n]
    choice = button_data[n]
    if choice is SEEDKEEPER:
        seed = _from_seedkeeper(app)
        return finalize(app, seed) if seed else None
    if choice is SCAN_SEED:
        from ssapp import scan
        words = scan.scan_seedqr(app)
    else:
        words = enter_mnemonic(app, 12 if choice is TYPE_12WORD else 24)
    return finalize(app, Seed(words)) if words else None


def _from_seedkeeper(app):
    """Custos-Touch: a Seed read from a SeedKeeper card (sk/ui.py), or None."""
    from sk import ui
    got = ui.import_seed(app)
    from ssapp import forget
    forget("sk")
    if not got:
        return None
    words, passphrase = got
    return Seed(words, passphrase)


def _to_seedkeeper(app, seed):
    """Custos-Touch: save a loaded seed to a SeedKeeper card (sk/ui.py). True when saved."""
    from seedsigner.gui.components import GUIConstants
    from ssapp.keypad import enter_text
    stored, note = seed, None
    if seed.passphrase:
        n = app.run_screen(LargeIconStatusScreen, title="Save to card", status_icon_name=Icons.PASSPHRASE,
                           status_color=GUIConstants.ACCENT_COLOR, status_headline="Passphrase",
                           text="Save the passphrase on the card too?",
                           button_data=[ButtonOption("Words only"), ButtonOption("Words + passphrase")])
        if n == BACK:
            return False
        if n == 0:
            stored = Seed(seed.mnemonic_list)   # a separate Seed: the loaded one keeps its passphrase
            note = "Words only, without the passphrase."
        else:
            note = "The passphrase is saved with it."
    label = stored.get_fingerprint(app.setting(SC.SETTING__NETWORK))
    ret = enter_text(app, "Card label", label, max_len=127)   # the card's limit
    if "is_back_button" in ret:
        return False
    label = ret["passphrase"].strip() or label
    from sk import ui
    try:
        return ui.save_seed(app, stored.mnemonic_list, stored.passphrase, stored.seed_bytes, label, note)
    finally:
        ui = None
        forget("sk")


# -- SeedMnemonicEntryView / SeedMnemonicInvalidView -----------------------------------
def enter_mnemonic(app, num_words, words=None):
    """Word-by-word entry. Returns the words (valid checksum) or None (backed out /
    discarded)."""
    from seedsigner.gui.screens.seed_screens import SeedMnemonicEntryScreen
    words = list(words) if words else [None] * num_words
    i = 0
    while True:
        while i < num_words:
            cur = words[i]
            ret = app.run_screen(SeedMnemonicEntryScreen, title="Seed Word #{}".format(i + 1),
                                 initial_letters=list(cur) if cur else ["a"], wordlist=wordlist())
            if ret == BACK:
                if i == 0:
                    return None
                i -= 1
                continue
            words[i] = ret
            i += 1
        if bip39.mnemonic_is_valid(" ".join(words)):
            return words
        # SeedMnemonicInvalidView
        EDIT = ButtonOption("Review & edit")
        DISCARD = ButtonOption("Discard", button_label_color="red")
        n = app.run_screen(DireWarningScreen, title="Invalid Mnemonic!", status_icon_name=Icons.ERROR,
                           status_headline=None, text="Checksum failure; not a valid seed phrase.",
                           show_back_button=False, button_data=[EDIT, DISCARD])
        if n == 1:
            raise Home()
        i = 0


# -- SeedFinalizeView + passphrase views ------------------------------------------------
def finalize(app, seed, passphrase_required=None):
    """SeedSigner's SeedFinalizeView (+ SeedAddPassphrase/ExitDialog/Review views).
    Adds the seed to app.seeds (once per fingerprint) and returns it."""
    from seedsigner.gui.screens.seed_screens import SeedFinalizeScreen
    FINALIZE = ButtonOption("Done")
    PASSPHRASE = ButtonOption(seed.passphrase_label)
    if app.setting(SC.SETTING__PASSPHRASE) == SC.OPTION__REQUIRED and add_passphrase(app, seed):
        return _store(app, seed)
    while True:
        passphrase = seed.passphrase
        seed.set_passphrase("")
        fingerprint = seed.get_fingerprint(app.setting(SC.SETTING__NETWORK))
        seed.set_passphrase(passphrase)
        button_data = [FINALIZE]
        if app.setting(SC.SETTING__PASSPHRASE) != SC.OPTION__DISABLED:
            button_data.append(PASSPHRASE)
        n = app.run_screen(SeedFinalizeScreen, fingerprint=fingerprint, button_data=button_data)
        if n == 0:
            return _store(app, seed)
        if add_passphrase(app, seed):
            return _store(app, seed)


def _store(app, seed):
    for s in app.seeds:
        if s.get_fingerprint() == seed.get_fingerprint() and s.mnemonic_list == seed.mnemonic_list:
            return s
    app.seeds.append(seed)
    return seed


def add_passphrase(app, seed):
    """Passphrase entry + review. True when done with a passphrase; False to go back
    to the finalize screen (passphrase skipped/discarded)."""
    from seedsigner.gui.screens.seed_screens import SeedReviewPassphraseScreen
    from ssapp.keypad import enter_text   # touch keyboard in place of SeedAddPassphraseScreen
    while True:
        ret = enter_text(app, seed.passphrase_label, seed.passphrase)
        seed.set_passphrase(ret["passphrase"])
        if "is_back_button" in ret or len(seed.passphrase) == 0:
            # SeedAddPassphraseExitDialogView
            EDIT = ButtonOption("Edit passphrase")
            if seed.passphrase:
                title, message = "Discard passphrase?", "Your current passphrase entry will be erased."
                other = ButtonOption("Discard passphrase", button_label_color="red")
            else:
                title, message = "Skip passphrase?", "You have not entered a passphrase yet."
                other = ButtonOption("Skip passphrase")
            n = app.run_screen(WarningScreen, title=title, status_headline=None, text=message,
                               show_back_button=False, button_data=[EDIT, other])
            if n == 0:
                continue
            seed.set_passphrase("")
            return False
        # SeedReviewPassphraseView
        net = app.setting(SC.SETTING__NETWORK)
        passphrase = seed.passphrase
        fingerprint_with = seed.get_fingerprint(net)
        seed.set_passphrase("")
        fingerprint_without = seed.get_fingerprint(net)
        seed.set_passphrase(passphrase)
        n = app.run_screen(SeedReviewPassphraseScreen, fingerprint_without=fingerprint_without,
                           fingerprint_with=fingerprint_with, passphrase=seed.passphrase,
                           button_data=[ButtonOption("Edit passphrase"), ButtonOption("Done")],
                           show_back_button=False)
        if n == 1:
            return True


# -- SeedOptionsView --------------------------------------------------------------------
def seed_options(app, seed):
    if SHIELD:
        from shsi import seeds as shield
        return shield.seed_options(app, seed)
    from seedsigner.gui.screens.seed_screens import SeedOptionsScreen
    SCAN_PSBT = ButtonOption("Scan transaction", Icons.QRCODE)
    EXPORT_XPUB = ButtonOption("Export xpub")
    EXPLORER = ButtonOption("Address explorer")
    SIGN_MESSAGE = ButtonOption("Sign message")
    BACKUP = ButtonOption("Backup seed", right_icon_name=Icons.CHEVRON_RIGHT)
    BIP85_CHILD_SEED = ButtonOption("BIP-85 child seed")
    DISCARD = ButtonOption("Discard seed", button_label_color="red")
    while seed in app.seeds:
        button_data = [SCAN_PSBT, EXPORT_XPUB, EXPLORER, BACKUP]
        if app.setting(SC.SETTING__MESSAGE_SIGNING) == SC.OPTION__ENABLED:
            button_data.append(SIGN_MESSAGE)
        if app.setting(SC.SETTING__BIP85_CHILD_SEEDS) == SC.OPTION__ENABLED:
            button_data.append(BIP85_CHILD_SEED)
        button_data.append(DISCARD)
        n = app.run_screen(SeedOptionsScreen, button_data=button_data,
                           fingerprint=seed.get_fingerprint(app.setting(SC.SETTING__NETWORK)))
        if n == BACK:
            raise Home()
        choice = button_data[n]
        if choice is SCAN_PSBT:
            from ssapp import scan
            scan.scan(app, kind="psbt", seed=seed)
        elif choice is EXPORT_XPUB:
            export_xpub(app, seed)
        elif choice is BACKUP:
            backup_seed(app, seed)
        elif choice is DISCARD:
            discard_seed(app, seed)
        else:
            app.not_yet_implemented()


def discard_seed(app, seed):
    # SeedSigner's SeedDiscardView
    text = "Wipe seed {} from the device?".format(seed.get_fingerprint(app.setting(SC.SETTING__NETWORK)))
    n = app.run_screen(WarningScreen, title="Discard Seed?", status_headline=None, text=text,
                       show_back_button=False,
                       button_data=[ButtonOption("Keep seed"), ButtonOption("Discard", button_label_color="red")])
    if n == 1:
        if seed in app.seeds:
            app.seeds.remove(seed)
        gc.collect()
        raise Home()


# -- Backup: words + verification -------------------------------------------------------
def backup_seed(app, seed, _shared=False):
    if SHIELD and not _shared:
        from shsi import seeds as shield
        return shield.backup_seed(app, seed)
    VIEW_WORDS = ButtonOption("View seed words")
    EXPORT_SEEDQR = ButtonOption("Export as SeedQR")
    SEEDKEEPER = ButtonOption("Save to SeedKeeper")   # Custos-Touch only
    from ssapp import SEEDKEEPER as HAS_SEEDKEEPER
    while True:
        button_data = [VIEW_WORDS, EXPORT_SEEDQR] + ([SEEDKEEPER] if HAS_SEEDKEEPER else [])
        n = app.run_screen(ButtonListScreen, title="Backup Seed", button_data=button_data, is_bottom_list=True)
        if n == BACK:
            return
        if n == 0:
            if show_words(app, seed) == "done":
                return
        elif button_data[n] is SEEDKEEPER:
            if _to_seedkeeper(app, seed):
                return
        else:
            if transcribe_seedqr(app, seed) == "done":
                return


def words_warning(app):
    """SeedWordsWarningView. False if the user backed out."""
    if app.setting(SC.SETTING__DIRE_WARNINGS) == SC.OPTION__DISABLED:
        return True
    return app.run_screen(DireWarningScreen,
                          text="You must keep your seed words private & away from all online devices.") == 0


def show_words(app, seed, pending=False, title="Seed Words"):
    """SeedWordsView pages, then the backup test prompt. Returns "done" when the flow
    finished (back to seed options), None if backed out."""
    from seedsigner.gui.screens.seed_screens import SeedWordsScreen
    if not words_warning(app):
        return None
    mnemonic = seed.mnemonic_display_list
    words_per_page = 4
    num_pages = (len(mnemonic) + words_per_page - 1) // words_per_page   # 15, 18 and 21 words don't fill the last page
    page = 0
    while True:
        words = mnemonic[page * words_per_page:(page + 1) * words_per_page]
        last = page == num_pages - 1
        button = ButtonOption("Next") if (not last or pending) else ButtonOption("Done")
        n = app.run_screen(SeedWordsScreen, title="{}: {}/{}".format(title, page + 1, num_pages), heading=title,
                           words=words, page_index=page, num_pages=num_pages, button_data=[button])
        if n == BACK:
            if page == 0:
                return None
            page -= 1
            continue
        if not last:
            page += 1
            continue
        r = backup_test(app, seed)
        if r == "review":
            page = 0
            continue
        return "done"


def backup_test(app, seed):
    """SeedWordsBackupTestPromptView + test/mistake/success views."""
    from seedsigner.gui.screens.seed_screens import SeedWordsBackupTestPromptScreen
    n = app.run_screen(SeedWordsBackupTestPromptScreen, button_data=[ButtonOption("Verify"), ButtonOption("Skip")])
    if n != 0:
        return "skip"
    mnemonic = seed.mnemonic_display_list
    confirmed = []
    cur = None
    wl = wordlist()
    while len(confirmed) < len(mnemonic):
        if cur is None:
            cur = int(random.random() * len(mnemonic))
            while cur in confirmed:
                cur = int(random.random() * len(mnemonic))
        options = [mnemonic[cur]] + [wl[int(random.random() * 2047)] for _ in range(3)]
        _shuffle(options)
        button_data = [ButtonOption(w) for w in options]
        n = app.run_screen(ButtonListScreen, title="Verify Word #{}".format(cur + 1), show_back_button=False,
                           button_data=button_data, is_bottom_list=True, is_button_text_centered=True)
        if options[n] == mnemonic[cur]:
            confirmed.append(cur)
            cur = None
            continue
        # SeedWordsBackupTestMistakeView
        m = app.run_screen(DireWarningScreen, title="Verification Error", show_back_button=False,
                           status_icon_name=Icons.ERROR, status_headline="Wrong Word!",
                           button_data=[ButtonOption("Review seed words"), ButtonOption("Try again")],
                           text="Word #{} is not \"{}\"!".format(cur + 1, options[n]))
        if m == 0:
            return "review"
    app.run_screen(LargeIconStatusScreen, title="Backup Verified", show_back_button=False,
                   status_headline="Success!", text="All mnemonic backup words were successfully verified!",
                   button_data=[ButtonOption("OK")])
    return "verified"


def _shuffle(items):
    for i in range(len(items) - 1, 0, -1):
        j = int(random.random() * (i + 1))
        items[i], items[j] = items[j], items[i]


# -- SeedQR export / transcription -------------------------------------------------------
def seedqr_data(seed, compact):
    if compact:
        return bytes(bip39.mnemonic_to_bytes(" ".join(seed.mnemonic_list)))
    wl = wordlist()
    return "".join("%04d" % wl.index(w) for w in seed.mnemonic_list)


def transcribe_seedqr(app, seed):
    from seedsigner.gui.screens import seed_screens as S
    if app.setting(SC.SETTING__COMPACT_SEEDQR) != SC.OPTION__ENABLED:
        compact, num_modules = False, 25 if len(seed.mnemonic_list) <= 18 else 29
    else:
        if len(seed.mnemonic_list) == 12:
            button_data = [ButtonOption("Standard: 25x25"), ButtonOption("Compact: 21x21")]
            sizes = (25, 21)
        elif len(seed.mnemonic_list) <= 18:   # 15 and 18 words
            button_data = [ButtonOption("Standard: 25x25"), ButtonOption("Compact: 25x25")]
            sizes = (25, 25)
        else:
            button_data = [ButtonOption("Standard: 29x29"), ButtonOption("Compact: 25x25")]
            sizes = (29, 25)
        n = app.run_screen(S.SeedTranscribeSeedQRFormatScreen, title="SeedQR Format", button_data=button_data)
        if n == BACK:
            return None
        compact, num_modules = n == 1, sizes[n]
    # SeedTranscribeSeedQRWarningView
    if app.setting(SC.SETTING__DIRE_WARNINGS) != SC.OPTION__DISABLED:
        if app.run_screen(DireWarningScreen, status_headline="SeedQR is your private key!",
                          text="Never photograph or scan it into a device that connects to the internet.") == BACK:
            return None
    data = seedqr_data(seed, compact)
    while True:
        if app.run_screen(S.SeedTranscribeSeedQRWholeQRScreen, qr_data=data, num_modules=num_modules) == BACK:
            return None
        while True:
            app.run_screen(S.SeedTranscribeSeedQRZoomedInScreen, qr_data=data, num_modules=num_modules,
                           initial_zone_x=0, initial_zone_y=0)
            # SeedTranscribeSeedQRConfirmQRPromptView
            n = app.run_screen(S.SeedTranscribeSeedQRConfirmQRPromptScreen, title="Confirm SeedQR?",
                               button_data=[ButtonOption("Confirm SeedQR", Icons.QRCODE), ButtonOption("Done")])
            if n == BACK:
                break
            if n == 1:
                return "done"
            from ssapp import scan
            words = scan.scan_seedqr(app, instructions_text="Scan your SeedQR", any_qr=True)
            if words is False:  # cancelled
                continue
            if words == seed.mnemonic_list:
                app.run_screen(LargeIconStatusScreen, title="Confirm SeedQR", status_headline="Success!",
                               text="Your transcribed SeedQR successfully scanned and yielded the same seed.",
                               show_back_button=False, button_data=[ButtonOption("OK")])
                return "done"
            text = ("Your transcribed SeedQR does not match your original seed!" if words
                    else "Your transcribed SeedQR could not be read!")
            app.run_screen(DireWarningScreen, title="Confirm SeedQR", status_headline="Error!", text=text,
                           show_back_button=False, button_data=[ButtonOption("Review SeedQR")])


# -- Export xpub ------------------------------------------------------------------------
def standard_derivation_path(network, sig_type, script_type):
    coin = "0'" if network == SC.MAINNET else "1'"
    if sig_type == SC.SINGLE_SIG:
        purpose = {SC.LEGACY_P2PKH: "44'", SC.NESTED_SEGWIT: "49'", SC.NATIVE_SEGWIT: "84'", SC.TAPROOT: "86'"}[script_type]
        return "m/{}/{}/0'".format(purpose, coin)
    if script_type == SC.LEGACY_P2PKH:
        return "m/45'"
    if script_type == SC.NESTED_SEGWIT:
        return "m/48'/{}/0'/1'".format(coin)
    if script_type == SC.NATIVE_SEGWIT:
        return "m/48'/{}/0'/2'".format(coin)
    raise ValueError("Taproot multisig not yet supported")


def export_xpub(app, seed):
    """SeedExportXpub SigType / ScriptType / QRFormat / Warning / Details / QRDisplay."""
    from seedsigner.gui.screens.seed_screens import SeedExportXpubDetailsScreen
    settings = app.settings
    sig_types = app.setting(SC.SETTING__SIG_TYPES)
    while True:
        if len(sig_types) == 1:
            sig_type = sig_types[0]
        else:
            bd = [ButtonOption("Single Sig", return_data=SC.SINGLE_SIG), ButtonOption("Multisig", return_data=SC.MULTISIG)]
            n = app.run_screen(ButtonListScreen, title="Export Xpub", button_data=bd)
            if n == BACK:
                return
            sig_type = bd[n].return_data
        script_types = app.setting(SC.SETTING__SCRIPT_TYPES)
        if len(script_types) == 1:
            script_type = script_types[0]
        else:
            bd = [ButtonOption(name, return_data=st) for st, name in SC.ALL_SCRIPT_TYPES if st in script_types]
            n = app.run_screen(ButtonListScreen, title="Export Xpub", is_button_text_centered=False,
                               button_data=bd, is_bottom_list=True)
            if n == BACK:
                if len(sig_types) == 1:
                    return
                continue
            script_type = bd[n].return_data
        if script_type == SC.CUSTOM_DERIVATION:
            app.not_yet_implemented()
        formats = app.setting(SC.SETTING__XPUB_QR_FORMAT)
        if len(formats) == 1:
            xpub_qr_format = formats[0]
        else:
            names = settings.get_multiselect_value_display_names(SC.SETTING__XPUB_QR_FORMAT)
            bd = [ButtonOption(name, return_data=f) for name, f in zip(names, formats)]
            n = app.run_screen(ButtonListScreen, title="Xpub QR Format", is_button_text_centered=False,
                               button_data=bd, is_bottom_list=True)
            if n == BACK:
                continue
            xpub_qr_format = bd[n].return_data
        if app.setting(SC.SETTING__PRIVACY_WARNINGS) != SC.OPTION__DISABLED:
            if app.run_screen(WarningScreen, status_headline="Privacy Leak!",
                              text="Xpub can be used to view all future transactions.") == BACK:
                continue
        network = app.setting(SC.SETTING__NETWORK)
        derivation_path = standard_derivation_path(network, sig_type, script_type)
        if app.setting(SC.SETTING__XPUB_DETAILS) != SC.OPTION__DISABLED:
            root = seed.root(network)
            fingerprint = hexlify(root.child(0).fingerprint).decode()
            xpub = root.derive(derivation_path).to_public()
            xpub_base58 = xpub.to_string(version=seed.detect_version(derivation_path, network, sig_type))
            root = xpub = None
            gc.collect()
            if app.run_screen(SeedExportXpubDetailsScreen, fingerprint=fingerprint, derivation_path=derivation_path,
                              xpub=xpub_base58) == BACK:
                continue
        show_xpub_qr(app, seed, xpub_qr_format, derivation_path, sig_type)
        raise Home()


def show_xpub_qr(app, seed, xpub_qr_format, derivation_path, sig_type):
    """SeedExportXpubQRDisplayView with SeedSigner's own encoders (loaded just for this)."""
    from seedsigner.gui.screens.screen import QRDisplayScreen
    from seedsigner.models import encode_qr as E
    args = dict(seed=seed, derivation=derivation_path, network=app.setting(SC.SETTING__NETWORK),
                qr_density=app.setting(SC.SETTING__QR_DENSITY), sig_type=sig_type)
    try:
        if xpub_qr_format == SC.XPUB_QR_FORMAT__STATIC:
            enc = E.StaticXpubQrEncoder(**args)
        elif xpub_qr_format == SC.XPUB_QR_FORMAT__SPECTER_LEGACY:
            enc = E.SpecterLegacyXPubQrEncoder(**args)
        else:
            enc = E.UrXpubQrEncoder(**args)
        app.run_screen(QRDisplayScreen, qr_encoder=enc)
    finally:
        enc = E = None
        forget("seedsigner.models.encode_qr", "urtypes", "seedsigner.helpers.ur2")
