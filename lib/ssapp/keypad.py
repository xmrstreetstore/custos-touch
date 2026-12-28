# Keyboard for the touchscreen (user, 2026-12-26), in place of SeedSigner's joystick keyboard: a number
# pad, letters, capitals and symbols, centred and as large as the screen allows. KeypadScreen has the
# keys and the touch handling; TextScreen is text entry (BIP-39 passphrase, card label). Custos-Touch's
# PIN screen (sk/pin.py) is the other user.
import time

from seedsigner.gui.components import GUIConstants, Fonts, SeedSignerIconConstants as Icons
from seedsigner.gui.screens.screen import BaseTopNavScreen
from seedsigner.hardware.buttons import TouchReturn

FONT = "OpenSans-SemiBold"
KEY, KEY_PRESSED, KEY_SIDE = GUIConstants.BUTTON_BACKGROUND_COLOR, "#5A5A60", "#141416"
GREY = "#8E8E93"
M, GAP = 12, 8                  # side margin, gap between the rows
KEYS_Y, ROW_H, ROWS = 122, 62, 5

DEL, OK, SHIFT, ABC, NUM, SYM, SPACE = "del", "ok", "shift", "abc", "123", "#+=", "space"
_COMMANDS = (DEL, OK, SHIFT, ABC, NUM, SYM, SPACE)


def _rows(page):
    """Keys of a page: rows of (key, relative width); every row is centred."""
    if page == NUM:
        rows = [[(c, 1) for c in r] for r in ("123", "456", "789")]
        rows.append([(ABC, 1), ("0", 1), (DEL, 1)])
        per_row = 3
    elif page == SYM:
        rows = [[(c, 1) for c in r] for r in ("!@#$%&*?", "()[]{}<>", "+-=_/\\|~", ".,:;'\"`^")]
        rows.append([(NUM, 1.5), (ABC, 1.5), (SPACE, 1.5), (DEL, 1.5), (OK, 2)])
        return rows, 8
    else:
        rows = [[(c, 1) for c in r] for r in ("qwertyuiop", "asdfghjkl", "zxcvbnm")]
        if page == SHIFT:
            rows = [[(c.upper(), 1) for c, _w in r] for r in rows]
        rows[2] = [(SHIFT, 1.5)] + rows[2] + [(DEL, 1.5)]
        rows.append([(NUM, 3), (SYM, 3), (SPACE, 4)])
        per_row = 10
    rows.append([(OK, per_row)])
    return rows, per_row


class KeypadScreen(BaseTopNavScreen):
    """Subclasses set FIRST_PAGE, MIN and MAX (length), draw self.text in _render_entry() and return
    their results from _result() (OK) and _cancel() (back button)."""
    FIRST_PAGE = NUM
    MIN, MAX = 0, 255
    initial_text = ""

    def __post_init__(self):
        super().__post_init__()
        self.text = self.initial_text
        self.cursor = len(self.text)
        self.down = None
        self.caps = False                   # caps lock (shift tapped twice)
        self._set_page(self.FIRST_PAGE)

    def _page_rows(self, page):
        return _rows(page)

    def _set_page(self, page):
        self.page = page
        rows, per_row = self._page_rows(page)
        gap = GAP if per_row == 3 else 4
        side = M if per_row == 3 else 4
        unit = (self.canvas_width - 2 * side + gap) / per_row     # key + gap
        self.keys = []                      # (key, x0, y0, x1, y1), drawn size
        self.gap = gap
        for i, row in enumerate(rows):
            x = (self.canvas_width + gap - unit * sum([w for _k, w in row])) / 2
            y = KEYS_Y + i * (ROW_H + GAP)
            for k, w in row:
                self.keys.append((k, int(x), y, int(x + unit * w) - gap, y + ROW_H - 1))
                x += unit * w

    # -- drawing --------------------------------------------------------------------
    def _render_key(self, key, pressed=False):
        d = self.image_draw
        k, x0, y0, x1, y1 = key
        ready = len(self.text) >= self.MIN
        fill, ink = KEY, GUIConstants.BUTTON_FONT_COLOR
        if k == OK:
            fill, ink = (GUIConstants.ACCENT_COLOR, "#000000") if ready else (KEY_SIDE, "#5A5A60")
        elif k in _COMMANDS:
            fill = KEY_SIDE
            if k == SHIFT and self.page == SHIFT:
                ink = GUIConstants.ACCENT_COLOR
                if self.caps:
                    fill, ink = ink, "#000000"
        if pressed and (k != OK or ready):
            fill = "#FFD25A" if k == OK else KEY_PRESSED
        d.rounded_rectangle((x0, y0, x1, y1), radius=12 if x1 - x0 > 50 else 7, fill=fill)
        icon = {DEL: Icons.DELETE, SHIFT: Icons.CHEVRON_UP, SPACE: Icons.SPACE}.get(k)
        if icon:
            font, text = Fonts.get_font(GUIConstants.ICON_FONT_NAME__SEEDSIGNER, 26), icon
        else:
            text = "OK" if k == OK else k
            font = Fonts.get_font(FONT, 20 if k in _COMMANDS else 34 if self.page == NUM else 26)
        d.text(((x0 + x1) // 2, (y0 + y1) // 2), text, fill=ink, font=font, anchor="mm")

    def _render_keys(self):
        self.image_draw.rectangle((0, KEYS_Y - 4, self.canvas_width, self.canvas_height),
                                  fill=GUIConstants.BACKGROUND_COLOR)
        for key in self.keys:
            self._render_key(key)

    def _render_entry(self):
        raise NotImplementedError()

    def _render(self):
        super()._render()
        self._render_entry()
        self._render_keys()

    # -- input ----------------------------------------------------------------------
    def _key_at(self, x, y):
        """The key under the finger; the gaps between keys count as half of each neighbour."""
        gx, gy = self.gap // 2 + 1, GAP // 2
        for key in self.keys:
            if key[1] - gx <= x < key[3] + gx and key[2] - gy <= y <= key[4] + gy:
                return key
        return None

    def _type(self, ch):
        """Insert ch at the cursor, or delete before it (None). Redraws the entry, and OK when it
        becomes usable or stops being so."""
        t, c = self.text, self.cursor
        if ch is None:
            if not c:
                return
            t, c = t[:c - 1] + t[c:], c - 1
        else:
            if len(t) >= self.MAX:
                return
            t, c = t[:c] + ch + t[c:], c + 1
        was = len(self.text) >= self.MIN
        self.text, self.cursor = t, c
        self._render_entry()
        if (len(t) >= self.MIN) != was:
            for key in self.keys:
                if key[0] == OK:
                    self._render_key(key)

    def touch_down(self, x, y):
        """Characters and delete act at once, so typing feels direct; the rest acts on release."""
        key = self._key_at(x, y)
        if key is None:
            return False                    # top bar: the normal tap handling (back button)
        with self.renderer.lock:
            self.down = key
            k = key[0]
            if k == DEL:
                self._type(None)
                self.repeat_at = time.ticks_add(time.ticks_ms(), 500)
            elif k == SPACE or k not in _COMMANDS:
                self._type(" " if k == SPACE else k)
            self._render_key(key, pressed=True)
            self.renderer.show_image()
        return True

    def touch_move(self, x, y):
        """Sliding off a key before letting go cancels OK and the page keys."""
        if self.down is not None and self._key_at(x, y) is not self.down:
            with self.renderer.lock:
                self._render_key(self.down)
                self.renderer.show_image()
            self.down = None

    def touch_hold(self):
        """Called while the finger stays down: holding delete keeps deleting."""
        if self.down is not None and self.down[0] == DEL and time.ticks_diff(time.ticks_ms(), self.repeat_at) >= 0:
            self.repeat_at = time.ticks_add(time.ticks_ms(), 90)
            with self.renderer.lock:
                self._type(None)
                self.renderer.show_image()

    def touch_up(self):
        key, self.down = self.down, None
        if key is None:
            return
        k = key[0]
        if k == OK and len(self.text) >= self.MIN:
            self.hw_inputs.update_last_input_time()
            raise TouchReturn(self._result())
        with self.renderer.lock:
            if k in (ABC, NUM, SYM, SHIFT):
                if k == SHIFT and self.page == SHIFT:   # capital -> caps lock -> small letters
                    self.caps = not self.caps
                    k = SHIFT if self.caps else ABC
                else:
                    self.caps = False
                self._set_page(k)
                self._render_keys()
            else:
                self._render_key(key)
                if k not in _COMMANDS and self.page == SHIFT and not self.caps:   # one capital, then small letters again
                    self._set_page(ABC)
                    self._render_keys()
            self.renderer.show_image()

    def touch(self, x, y):
        """A complete tap: the back button, or any key in the host tests."""
        b = self.top_nav.left_button
        if x < b.screen_x + b.width + 14 and y < self.top_nav.height + 2:
            return ("return", self._cancel())
        if self.touch_down(x, y):
            self.touch_up()
        return None

    def drag(self, x, y, steps):
        return None

    def _run(self):
        while True:
            self.hw_inputs.wait_for([])     # taps arrive in touch*(); OK and back end the screen


class TextScreen(KeypadScreen):
    """Visible text entry. Returns what SeedSigner's SeedAddPassphraseScreen does: dict(passphrase=...),
    with is_back_button=True for the back button. A tap in the text moves the cursor."""
    FIRST_PAGE = ABC
    MAX = 255
    CHAR_W, LINE_H, LINES, BOX = 11, 28, 2, (6, 50, 313, 113)

    def _result(self):
        return dict(passphrase=self.text)

    def _cancel(self):
        return dict(passphrase=self.text, is_back_button=True)

    def _layout(self):
        """(characters per line, first visible line): the line with the cursor is always visible."""
        per = (self.BOX[2] - self.BOX[0] - 12) // self.CHAR_W
        line, first = self.cursor // per, getattr(self, "first_line", 0)
        self.first_line = first = max(min(first, line), line - self.LINES + 1)
        return per, first

    def _render_entry(self):
        d = self.image_draw
        x0, y0, x1, y1 = self.BOX
        d.rounded_rectangle(self.BOX, radius=8, fill=KEY_SIDE)
        per, first = self._layout()
        font = Fonts.get_font("Inconsolata-SemiBold", 22)
        if not self.text:
            d.text(((x0 + x1) // 2, (y0 + y1) // 2), "Type here", fill="#5A5A60",
                   font=Fonts.get_font("OpenSans-Regular", 17), anchor="mm")
        for n in range(self.LINES):
            line = self.text[(first + n) * per:(first + n + 1) * per]
            base = y0 + 24 + n * self.LINE_H
            for i, ch in enumerate(line):           # one by one: keeps the grid the cursor uses
                x = x0 + 6 + i * self.CHAR_W
                if ch == " ":                       # a small dot, so spaces can be seen and counted
                    d.rectangle((x + 4, base - 7, x + 6, base - 5), fill=GREY)
                else:
                    d.text((x, base), ch, fill=GUIConstants.ACCENT_COLOR, font=font, anchor="ls")
        line, col = divmod(self.cursor, per)
        x, y = x0 + 5 + col * self.CHAR_W, y0 + 5 + (line - first) * self.LINE_H
        d.rectangle((x, y, x + 1, y + 23), fill=GUIConstants.BODY_FONT_COLOR)

    def touch(self, x, y):
        x0, y0, x1, y1 = self.BOX
        if y0 <= y <= y1 + 4:
            per, first = self._layout()
            row = min(self.LINES - 1, max(0, y - y0 - 4) // self.LINE_H)
            col = min(per - 1, max(0, x - x0 - 6 + self.CHAR_W // 2) // self.CHAR_W)
            with self.renderer.lock:
                self.cursor = min(len(self.text), (first + row) * per + col)
                self._render_entry()
                self.renderer.show_image()
            return None
        return super().touch(x, y)


def enter_text(app, title, text="", max_len=255):
    """Run a TextScreen with text already filled in."""
    TextScreen.initial_text, TextScreen.MAX = text, max_len
    try:
        return app.run_screen(TextScreen, title=title)
    finally:
        TextScreen.initial_text = ""
