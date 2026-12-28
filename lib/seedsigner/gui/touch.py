# rp2350: touch handlers for SeedSigner's screens (the board has a touchscreen
# instead of a joystick). Importing this module installs a `touch(x, y)` method on
# the screen classes; HardwareButtons.wait_for() calls it for every tap.
#
# Handlers move SeedSigner's own selection to the tapped item (so it lights up in
# the accent colour exactly as with the joystick) and then inject KEY_PRESS, so each
# screen's input loop decides what a "click" means (exit, toggle a checkbox, ...).
from seedsigner.gui.components import GUIConstants
from seedsigner.hardware.buttons import HardwareButtonsConstants as K

# Extra margin around small targets (the 32px top-nav buttons) for fingers
TOP_NAV_SLOP = GUIConstants.EDGE_PADDING


def _hit(c, x, y, pad_x=0, pad_y=0):
    sx = c.screen_x
    sy = c.screen_y - getattr(c, "scroll_y", 0)
    return sx - pad_x <= x < sx + c.width + pad_x and sy - pad_y <= y < sy + c.height + pad_y


def _top_nav_touch(screen, x, y):
    tn = getattr(screen, "top_nav", None)
    if tn is None:
        return None
    for show, attr in ((tn.show_back_button, "left_button"), (tn.show_power_button, "right_button")):
        if show and _hit(getattr(tn, attr), x, y, TOP_NAV_SLOP, TOP_NAV_SLOP):
            # Move selection to the top nav (as joystick UP would), then click
            buttons = getattr(screen, "buttons", None)
            sel = getattr(screen, "selected_button", None)
            if buttons and sel is not None and 0 <= sel < len(buttons) and buttons[sel].is_selected:
                buttons[sel].is_selected = False
                buttons[sel].render()
            tn.is_selected = True
            tn.render_buttons()
            screen.renderer.show_image()
            return ("key", K.KEY_PRESS)
    return None


def _select_button(screen, i):
    buttons = screen.buttons
    if screen.top_nav.is_selected:
        screen.top_nav.is_selected = False
        screen.top_nav.render_buttons()
    if i != screen.selected_button or not buttons[i].is_selected:
        old = buttons[screen.selected_button]
        old.is_selected = False
        old.render()
        screen.selected_button = i
        buttons[i].is_selected = True
        buttons[i].render()
    screen.renderer.show_image()


def button_list_touch(self, x, y):
    r = _top_nav_touch(self, x, y)
    if r:
        return r
    pad = GUIConstants.LIST_BUTTON_GAP // 2 + 1
    for i, b in enumerate(self.buttons):
        if not _hit(b, x, y, 0, pad):
            continue
        top = b.screen_y - b.scroll_y
        if top + b.height <= self.top_nav.height:
            continue  # scrolled up under the top nav
        _select_button(self, i)
        return ("key", K.KEY_PRESS)
    return None


# -- long lists: scroll bar + swipe (2026-11-24) -------------------------------------------------
# A touch that starts in the right-hand strip of a scrolling list drives the scroll bar: the thumb
# follows the finger (grab it anywhere, or touch the track to jump there); it never selects a row.
# A swipe on the rows scrolls the list with the finger (one row per row height of travel).
SCROLL_ZONE = 30   # px from the right edge


def list_touch_down(self, x, y):
    if not getattr(self, "has_scroll_arrows", False) or x < self.canvas_width - SCROLL_ZONE or y < self.top_nav.height:
        return False
    thumb_top, thumb_len = self.scroll_geometry()[5:7]
    self._sb_grab = y - thumb_top if thumb_top - 8 <= y < thumb_top + thumb_len + 8 else thumb_len // 2
    self.scrollbar_active = True
    list_touch_move(self, x, y, force=True)
    return True


def list_touch_move(self, x, y, force=False):
    pitch, row, max_row, track_top, track_len, thumb_top, thumb_len = self.scroll_geometry()
    span = max(1, track_len - thumb_len)
    pos = max(0, min(span, y - self._sb_grab - track_top))
    if self.scroll_to_row((pos * max_row + span // 2) // span) or force:
        self._render_scrollbar()
        self.renderer.show_image()


def list_touch_up(self):
    self.scrollbar_active = False
    self._render_scrollbar()
    self.renderer.show_image()


def button_list_drag(self, x, y, steps):
    if getattr(self, "has_scroll_arrows", False) and self.scroll_to_row(self.scroll_geometry()[1] + steps):
        self.renderer.show_image()
    return None


def large_button_touch(self, x, y):
    r = _top_nav_touch(self, x, y)
    if r:
        return r
    for i, b in enumerate(self.buttons):
        if _hit(b, x, y, GUIConstants.COMPONENT_PADDING // 2, GUIConstants.COMPONENT_PADDING // 2):
            _select_button(self, i)
            return ("key", K.KEY_PRESS)
    return None


def top_nav_only_touch(self, x, y):
    r = _top_nav_touch(self, x, y)
    if r:
        return r
    # Elsewhere on the screen: a tap is the joystick click
    return ("key", K.KEY_PRESS)


# -- keyboards -------------------------------------------------------------------
def _key_at(kb, x, y):
    for row in kb.keys:
        for k in row:
            w = kb.key_width * k.size + kb.x_gap * (k.size - 1)
            if k.screen_x - kb.x_gap // 2 <= x < k.screen_x + w + (kb.x_gap + 1) // 2 and \
                    k.screen_y - kb.y_gap // 2 <= y < k.screen_y + kb.key_height + (kb.y_gap + 1) // 2:
                return k
    return None


def _select_key(kb, k):
    old = kb.get_selected_key()
    if old is not None and old is not k:
        old.is_selected = False
        old.render_key()
    kb.selected_key = {"x": k.index_x, "y": k.index_y}
    k.is_selected = True
    k.render_key()


def _unselect_top_nav(screen):
    if screen.top_nav.is_selected:
        screen.top_nav.is_selected = False
        screen.top_nav.render_buttons()


def keyboard_screen_touch(self, x, y):
    """KeyboardScreen (dice rolls, coin flips, custom derivation, ...)."""
    r = _top_nav_touch(self, x, y)
    if r:
        return r
    if getattr(self, "show_save_button", False) and _hit(self.save_button, x, y, 4, 4):
        return ("key", K.KEY3)
    k = _key_at(self.keyboard, x, y)
    if k is None or not k.is_active:
        return None
    _unselect_top_nav(self)
    _select_key(self.keyboard, k)
    self.renderer.show_image()
    return ("key", K.KEY_PRESS)


def passphrase_screen_touch(self, x, y):
    """SeedAddPassphraseScreen: keyboard + the three right-hand buttons."""
    r = _top_nav_touch(self, x, y)
    if r:
        return r
    for btn, key in ((self.hw_button1, K.KEY1), (self.hw_button2, K.KEY2), (self.hw_button3, K.KEY3)):
        if _hit(btn, x, y, 4, GUIConstants.COMPONENT_PADDING):
            return ("key", key)
    kb = getattr(self, "_rp2_cur_keyboard", None) or self.keyboard_abc
    k = _key_at(kb, x, y)
    if k is None or not k.is_active:
        return None
    _unselect_top_nav(self)
    _select_key(kb, k)
    self.renderer.show_image()
    return ("key", K.KEY_PRESS)


def mnemonic_entry_touch(self, x, y):
    """SeedMnemonicEntryScreen: letter keyboard + the word matches list on the right.
    SeedSigner shows the joystick's current letter as a live "hover" letter before
    KEY_PRESS locks it in, so a tap sets that hover letter first."""
    tn = self.top_nav
    if _hit(tn.left_button, x, y, TOP_NAV_SLOP, TOP_NAV_SLOP):
        self.is_input_in_top_nav = True
        tn.left_button.is_selected = True
        tn.left_button.render()
        self.renderer.show_image()
        return ("key", K.KEY_PRESS)
    if x >= self.matches_list_x:
        if not self.possible_words:
            return None
        hb = self.matches_list_highlight_button
        if hb.screen_y - 4 <= y < hb.screen_y + hb.height + 4:
            return ("key", K.KEY2)  # select the highlighted word
        return ("key", K.KEY1 if y < hb.screen_y else K.KEY3)  # scroll the list
    k = _key_at(self.keyboard, x, y)
    if k is None or not k.is_active:
        return None
    if self.is_input_in_top_nav:
        self.is_input_in_top_nav = False
        tn.left_button.is_selected = False
        tn.left_button.render()
    _select_key(self.keyboard, k)
    # Hover state as if the joystick had moved here
    self.letters = self.letters[:-1]
    self.letters.append(k.code if k.code in self.possible_alphabet else " ")
    self.renderer.show_image()
    return ("key", K.KEY_PRESS)


def keyboard_drag(self, x, y, steps):
    """Swipes on keyboard screens do nothing (no joystick moves from a swipe)."""
    return None


def mnemonic_entry_drag(self, x, y, steps):
    """Swipe the word suggestions on the right: finger up shows later words."""
    if x < self.matches_list_x or not self.possible_words:
        return None
    return [K.KEY3 if steps > 0 else K.KEY1] * abs(steps)


def install():
    from seedsigner.gui.screens import screen as S
    S.BaseTopNavScreen.touch = top_nav_only_touch
    S.ButtonListScreen.touch = button_list_touch
    S.ButtonListScreen.touch_down = list_touch_down
    S.ButtonListScreen.touch_move = list_touch_move
    S.ButtonListScreen.touch_up = list_touch_up
    S.ButtonListScreen.drag = button_list_drag
    S.ButtonListScreen.drag_step = GUIConstants.LIST_BUTTON_HEIGHT + GUIConstants.LIST_BUTTON_GAP  # one row per row of travel
    S.LargeButtonScreen.touch = large_button_touch
    S.KeyboardScreen.touch = keyboard_screen_touch
    from seedsigner.gui.screens import seed_screens as SS
    SS.SeedMnemonicEntryScreen.touch = mnemonic_entry_touch
    SS.SeedMnemonicEntryScreen.drag = mnemonic_entry_drag
    SS.SeedMnemonicEntryScreen.drag_step = property(lambda self: self.matches_list_row_height)  # one word per row of travel
    SS.SeedAddPassphraseScreen.touch = passphrase_screen_touch
    SS.SeedAddPassphraseScreen.drag = keyboard_drag
    S.KeyboardScreen.drag = keyboard_drag


install()
