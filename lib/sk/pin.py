# Custos-Touch: SeedKeeper PIN entry (user, 2026-12-26) on ssapp's touch keyboard. Starts with the number
# pad; letters and symbols are there because a PIN may hold any printable character. display() returns
# the PIN (PIN_MIN..PIN_MAX characters) or BACK.
from seedsigner.gui.components import GUIConstants, Fonts
from seedsigner.gui.screens.screen import RET_CODE__BACK_BUTTON as BACK
from ssapp.keypad import GREY, KeypadScreen

PIN_MIN, PIN_MAX = 4, 16
DOTS_Y = 86


class PinScreen(KeypadScreen):
    MIN, MAX = PIN_MIN, PIN_MAX

    def _result(self):
        pin, self.text = self.text, ""
        return pin

    def _cancel(self):
        self.text = ""
        return BACK

    def _render_entry(self):
        """One dot per character, centred; the characters themselves are never shown."""
        d = self.image_draw
        d.rectangle((0, DOTS_Y - 14, self.canvas_width, DOTS_Y + 14), fill=GUIConstants.BACKGROUND_COLOR)
        cx, n = self.canvas_width // 2, len(self.text)
        if not n:
            d.text((cx, DOTS_Y), "%d to %d characters" % (PIN_MIN, PIN_MAX), fill=GREY,
                   font=Fonts.get_font("OpenSans-Regular", 17), anchor="mm")
            return
        pitch = 24 if n <= 12 else 18
        x = cx - (n - 1) * pitch // 2
        for i in range(n):
            d.ellipse((x + i * pitch - 6, DOTS_Y - 6, x + i * pitch + 6, DOTS_Y + 6),
                      fill=GUIConstants.ACCENT_COLOR)
