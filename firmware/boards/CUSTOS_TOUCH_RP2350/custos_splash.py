# Custos Touch start-up screen (user, 2026-12-27): Custos emblem, name and version, credit line.
import time

from custos_logo import LOGO
from custos_product import CREDIT, PRODUCT, VERSION
from seedsigner.gui.components import Fonts, GUIConstants
from seedsigner.gui.screens.screen import BaseScreen


PILL_X = 54                     # centre of the large pill in the logo; the pill is centred, not the whole logo (user)


class SplashScreen(BaseScreen):
    def _render(self):
        from seedsigner_img import _Lazy4
        self.clear_screen()
        logo = _Lazy4(*LOGO)
        cx = self.canvas_width // 2
        self.renderer.canvas.paste(logo, (cx - PILL_X, 70))
        draw = self.renderer.draw
        draw.text(xy=(cx, 326), text=PRODUCT, font=Fonts.get_font("OpenSans-SemiBold", 26), fill="#fff", anchor="mt")
        draw.text(xy=(cx, 362), text="v" + VERSION, font=Fonts.get_font("OpenSans-Regular", 17), fill=GUIConstants.ACCENT_COLOR, anchor="mt")
        draw.text(xy=(cx, 410), text=CREDIT, font=Fonts.get_font("OpenSans-Regular", 15), fill="#ccc", anchor="mt")

    def _run(self):
        time.sleep(3)
