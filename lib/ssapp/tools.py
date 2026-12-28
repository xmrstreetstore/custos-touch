# Tools: SeedSigner's tools_views (camera and dice entropy, final word calculator).
# Address explorer and address verification show SeedSigner's "Work In Progress".
import gc
import hashlib
import time

from embit import bip39
from seedsigner.gui.screens.screen import ButtonOption, ButtonListScreen
from seedsigner.gui.components import FontAwesomeIconConstants as FA
from seedsigner.models.settings import SettingsConstants as SC
from ssapp import BACK, Home, forget, SHIELD


def tools_menu(app):
    IMAGE = ButtonOption("New seed", FA.CAMERA)
    DICE = ButtonOption("New seed", FA.DICE)
    KEYBOARD = ButtonOption("Calc 12th/24th word", FA.KEYBOARD)
    ADDRESS_EXPLORER = ButtonOption("Address explorer")
    VERIFY_ADDRESS = ButtonOption("Verify address")
    button_data = [IMAGE, DICE, KEYBOARD, ADDRESS_EXPLORER, VERIFY_ADDRESS]
    while True:
        n = app.run_screen(ButtonListScreen, title="Tools", is_button_text_centered=False, button_data=button_data)
        if n == BACK:
            return
        if n == 0:
            image_entropy(app)
        elif n == 1:
            dice_entropy(app)
        elif n == 2:
            calc_final_word(app)
        elif SHIELD and n == 3:
            from shsi import address
            address.explorer(app)
        elif SHIELD:
            from shsi import address, scan
            got = scan.scan_kind(app, scan.Decoder.ADDRESS, "Scan address", "an address")
            if got:
                address.verify(app, *got)
        else:
            app.not_yet_implemented()


def _new_seed(app, words):
    """Pending seed from a tool: SeedWordsWarning -> words -> backup test -> finalize."""
    from ssapp import seeds as SD
    seed = SD.Seed(words)
    words = None
    SD.show_words(app, seed, pending=True)
    s = SD.finalize(app, seed)
    SD.seed_options(app, s)


# -- camera entropy (ToolsImageEntropy*Views) ---------------------------------------------
def image_entropy(app):
    from seedsigner.gui.screens.tools_screens import (ToolsImageEntropyLivePreviewScreen,
                                                        ToolsImageEntropyFinalImageScreen)
    from seedsigner.gui.screens.screen import RET_CODE__BACK_BUTTON
    while True:
        preview = app.run_screen(ToolsImageEntropyLivePreviewScreen)
        if preview == RET_CODE__BACK_BUTTON:
            return
        from seedsigner.hardware.camera import Camera
        camera = Camera.get_instance()
        camera.start_single_frame_mode()
        time.sleep(0.25)
        final = camera.capture_frame()
        camera.stop_single_frame_mode()
        if app.run_screen(ToolsImageEntropyFinalImageScreen, final_image=final) == RET_CODE__BACK_BUTTON:
            continue
        break
    # ToolsImageEntropyMnemonicLengthView
    bd = [ButtonOption("12 words", return_data=12), ButtonOption("24 words", return_data=24)]
    n = app.run_screen(ButtonListScreen, title="Mnemonic Length", button_data=bd)
    if n == BACK:
        return
    import os
    h = hashlib.sha256(os.urandom(32) + str(time.ticks_us()).encode()).digest()
    for frame in preview:
        h = hashlib.sha256(h + frame.tobytes()).digest()
    final_hash = hashlib.sha256(h + final.tobytes()).digest()
    if bd[n].return_data == 12:
        final_hash = final_hash[:16]
    _new_seed(app, bip39.mnemonic_from_bytes(final_hash).split())


# -- dice entropy (ToolsDiceEntropy*Views) --------------------------------------------------
def dice_entropy(app):
    from seedsigner.helpers import mnemonic_generation as MG
    from seedsigner.gui.screens.tools_screens import ToolsDiceEntropyEntryScreen
    twelve = ButtonOption("12 words ({} rolls)".format(MG.DICE__NUM_ROLLS__12WORD), return_data=MG.DICE__NUM_ROLLS__12WORD)
    twenty_four = ButtonOption("24 words ({} rolls)".format(MG.DICE__NUM_ROLLS__24WORD), return_data=MG.DICE__NUM_ROLLS__24WORD)
    bd = [twelve, twenty_four]
    while True:
        n = app.run_screen(ButtonListScreen, title="Mnemonic Length", is_bottom_list=True,
                           is_button_text_centered=True, button_data=bd)
        if n == BACK:
            return
        ret = app.run_screen(ToolsDiceEntropyEntryScreen, return_after_n_chars=bd[n].return_data)
        if ret == BACK:
            continue
        words = MG.generate_mnemonic_from_dice(ret)
        ret = None
        forget("seedsigner.helpers.mnemonic_generation")
        _new_seed(app, words)
        return


# -- final word calculator (ToolsCalcFinalWord*Views) -----------------------------------------
def calc_final_word(app):
    from seedsigner.gui.screens import tools_screens as T
    from ssapp import seeds as SD
    bd = [ButtonOption("12 words", return_data=12), ButtonOption("24 words", return_data=24)]
    n = app.run_screen(ButtonListScreen, title="Mnemonic Length", is_bottom_list=True,
                       is_button_text_centered=True, button_data=bd)
    if n == BACK:
        return
    length = bd[n].return_data
    words = _enter_words(app, length - 1)
    if words is None:
        return
    wl = bip39.WORDLIST
    num_entropy_bits = 7 if length == 12 else 3
    while True:
        COIN_FLIPS = ButtonOption("Coin flip entropy")
        SELECT_WORD = ButtonOption("Word selection entropy")
        ZEROS = ButtonOption("Finalize with zeros")
        n = app.run_screen(T.ToolsCalcFinalWordFinalizePromptScreen, mnemonic_length=length,
                           num_entropy_bits=num_entropy_bits, button_data=[COIN_FLIPS, SELECT_WORD, ZEROS])
        if n == BACK:
            return
        selected_word = None
        if n == 0:
            flips = app.run_screen(T.ToolsCoinFlipEntryScreen, return_after_n_chars=num_entropy_bits)
            if flips == BACK:
                continue
            bits = flips
        elif n == 1:
            w = _enter_words(app, 1, start=length - 1)
            if w is None:
                continue
            selected_word = w[0]
            bits = None
        else:
            bits = "0" * num_entropy_bits
        if bits is not None:
            last = wl[int(bits + "0" * (11 - len(bits)), 2)]
        else:
            last = selected_word
            bits = "{:011b}".format(wl.index(last))
        final = _with_checksum(words + [last])
        actual = final[-1]
        num_checksum_bits = 4 if length == 12 else 8
        checksum_bits = "{:011b}".format(wl.index(actual))[-num_checksum_bits:]
        if app.run_screen(T.ToolsCalcFinalWordScreen, title="Final Word Calc", button_data=[ButtonOption("Next")],
                          selected_final_word=selected_word, selected_final_bits=bits, checksum_bits=checksum_bits,
                          actual_final_word=actual) == BACK:
            continue
        seed = SD.Seed(final)
        n = app.run_screen(T.ToolsCalcFinalWordDoneScreen, final_word=actual, mnemonic_word_length=length,
                           fingerprint=seed.get_fingerprint(app.setting(SC.SETTING__NETWORK)),
                           button_data=[ButtonOption("Load seed"), ButtonOption("Discard", button_label_color="red")])
        if n == BACK:
            continue
        if n == 0:
            s = SD.finalize(app, seed)
            SD.seed_options(app, s)
        raise Home()


def _enter_words(app, count, start=0):
    from seedsigner.gui.screens.seed_screens import SeedMnemonicEntryScreen
    words = [None] * count
    i = 0
    while i < count:
        ret = app.run_screen(SeedMnemonicEntryScreen, title="Seed Word #{}".format(start + i + 1),
                             initial_letters=list(words[i]) if words[i] else ["a"], wordlist=bip39.WORDLIST)
        if ret == BACK:
            if i == 0:
                return None
            i -= 1
            continue
        words[i] = ret
        i += 1
    return words


def _with_checksum(words):
    """Replace the last word's checksum bits so the mnemonic is valid (SeedSigner's
    mnemonic_generation.calculate_checksum)."""
    wl = bip39.WORDLIST
    n = len(words)
    total_bits = n * 11
    cs_bits = n // 3
    ent_bits = total_bits - cs_bits
    v = 0
    for w in words:
        v = (v << 11) | wl.index(w)
    ent = v >> cs_bits
    ent_bytes = ent.to_bytes(ent_bits // 8, "big")
    return bip39.mnemonic_from_bytes(ent_bytes).split()
