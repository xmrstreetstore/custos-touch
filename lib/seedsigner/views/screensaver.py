import logging
import os
import random
import time

from dataclasses import dataclass
from gettext import gettext as _

from seedsigner.gui.components import Fonts, GUIConstants, load_image
from seedsigner.gui.screens.screen import BaseScreen
from seedsigner.models.settings import Settings
from seedsigner.models.settings_definition import SettingsConstants
from seedsigner.views.view import View

logger = logging.getLogger(__name__)



# TODO: This early code is now outdated vis-a-vis Screen vs View distinctions
class LogoScreen(BaseScreen):
    def __init__(self):
        super().__init__()
        try:  # rp2350: Custos Touch has its own logo (screensaver; its splash is custos_splash.py)
            from custos_logo import LOGO
            from seedsigner_img import _Lazy4
            self.logo = _Lazy4(*LOGO)
        except ImportError:
            self.logo = load_image("logo_black_240.png")

        self.partners = [
            "hrf",
        ]

        self.partner_logos: dict = {}
        for partner in self.partners:
            logo_url = "partners/" + f"{partner}_logo.png"  # rp2350: no os.path
            self.partner_logos[partner] = load_image(logo_url)


    def _run(self):
        pass


    def get_random_partner(self) -> str:
        return self.partners[random.randrange(len(self.partners))]



@dataclass
class OpeningSplashView(View):
    force_partner_logos: bool|None = None

    def run(self):
        self.run_screen(
            OpeningSplashScreen,
            force_partner_logos=self.force_partner_logos
        )



class OpeningSplashScreen(LogoScreen):
    def __init__(self, force_partner_logos=None):
        self.force_partner_logos = force_partner_logos
        super().__init__()


    def _render(self):
        from PIL import Image
        # rp2350: show the port's own name and version (ssapp), not SeedSigner's 0.8.7;
        # Controller.get_instance() would start SeedSigner's whole controller
        try:
            from ssapp import PRODUCT, VERSION
            version = "%s v%s" % (PRODUCT, VERSION)
        except ImportError:
            version = "v0.8.7"

        # TODO: Fix for the screenshot generator. When generating screenshots for
        # multiple locales, there is a button still in the canvas from the previous
        # screenshot, even though the Renderer has been reconfigured and re-
        # instantiated. This is a hack to clear the screen for now.
        self.clear_screen()

        show_partner_logos = Settings.get_instance().get_value(SettingsConstants.SETTING__PARTNER_LOGOS) == SettingsConstants.OPTION__ENABLED
        if self.force_partner_logos is not None:
            show_partner_logos = self.force_partner_logos

        logo_offset_x = int((self.canvas_width - self.logo.width)/2)

        if show_partner_logos:
            logo_offset_y = -56
        else:
            logo_offset_y = 0

        if False:  # rp2350: no alpha channel on the 8-bit canvas; logo appears without the fade-in
            background = Image.new("RGBA", size=self.logo.size, color="black")
            # Fade in alpha
            for i in range(250, -1, -25):
                self.logo.putalpha(255 - i)
                self.renderer.canvas.paste(
                    Image.alpha_composite(background, self.logo),
                    (logo_offset_x, logo_offset_y)
                )
                self.renderer.show_image()
        else:
            # Skip animation for the screenshot generator
            self.renderer.canvas.paste(self.logo, (logo_offset_x, logo_offset_y))

        # Display version num below SeedSigner logo
        font = Fonts.get_font(GUIConstants.get_body_font_name(), GUIConstants.get_top_nav_title_font_size())

        # The logo png is 240x240, but the actual logo is 70px tall, vertically centered
        logo_height = 70
        version_x = int(self.renderer.canvas_width/2)
        version_y = int(self.canvas_height/2) + int(logo_height/2) + logo_offset_y + GUIConstants.COMPONENT_PADDING
        self.renderer.draw.text(xy=(version_x, version_y), text=version, font=font, fill=GUIConstants.ACCENT_COLOR, anchor="mt")

        if not self.renderer.is_screenshot_generator:
            self.renderer.show_image()

        if show_partner_logos:
            if not self.renderer.is_screenshot_generator:
                # Hold on the version num for a moment
                time.sleep(1)

            # Set up the partner logo
            partner_logo: Image.Image = self.partner_logos[self.get_random_partner()]
            font = Fonts.get_font(GUIConstants.get_top_nav_title_font_name(), GUIConstants.get_body_font_size())
            # TRANSLATOR_NOTE: This is on the opening splash screen, displayed above the HRF logo
            sponsor_text = _("With support from:")
            (left, top, tw, th) = font.getbbox(sponsor_text, anchor="lt")

            x = int((self.renderer.canvas_width) / 2)
            y = self.canvas_height - GUIConstants.COMPONENT_PADDING - partner_logo.height - int(GUIConstants.COMPONENT_PADDING/2) - th
            self.renderer.draw.text(xy=(x, y), text=sponsor_text, font=font, fill="#ccc", anchor="mt")
            self.renderer.canvas.paste(
                partner_logo,
                (
                    int((self.renderer.canvas_width - partner_logo.width) / 2),
                    y + th + int(GUIConstants.COMPONENT_PADDING/2)
                )
            )

            self.renderer.show_image()

        if not self.renderer.is_screenshot_generator:
            # Hold on the splash screen for a moment
            time.sleep(2)



class ScreensaverScreen(LogoScreen):
    # rp2350: same bouncing logo, but drawn straight to the display. Upstream builds a
    # (canvas + logo)-sized image (400KB) and copies the canvas (150KB) to restore it
    # afterwards; neither fits in the board's RAM. The canvas is left untouched instead
    # and simply re-sent to the display when the screensaver ends.
    def __init__(self, buttons):
        try:
            super().__init__()
        except MemoryError:
            BaseScreen.__init__(self)
            self.logo = None
        self.partner_logos = {}  # not needed here; free the RAM

        self.buttons = buttons

        self.min_coords = (0, 0)
        self.max_coords = (self.renderer.canvas_width, self.renderer.canvas_height)

        # Update our first rendering position so we're centered
        self.cur_x = int(self.logo.width / 2) if self.logo else 0
        self.cur_y = int(self.logo.height / 2) if self.logo else 0

        self.increment_x = self.rand_increment()
        self.increment_y = self.rand_increment()

        self._is_running = False
        self.last_screen = None


    @property
    def is_running(self):
        return self._is_running
    

    def rand_increment(self):
        max_increment = 10.0
        min_increment = 1.0
        increment = random.uniform(min_increment, max_increment)
        if random.uniform(-1.0, 1.0) < 0.0:
            return -1.0 * increment
        return increment


    def _logo_pos(self):
        # Upstream crops the big image at (cur_x, cur_y); the logo sits at its centre
        return (self.renderer.canvas_width // 2 - int(self.cur_x),
                self.renderer.canvas_height // 2 - int(self.cur_y))


    def _draw_logo(self, x, y, prev):
        disp, W, H = self.renderer.disp, self.renderer.canvas_width, self.renderer.canvas_height
        lw, lh = self.logo.width, self.logo.height
        x0, y0 = max(0, -x), max(0, -y)
        x1, y1 = min(lw, W - x), min(lh, H - y)
        if x1 > x0 and y1 > y0:
            disp.show_image(self.logo, x, y, region=(x0, y0, x1, y1))
        if prev:
            # Erase what the previous position covered and the new one doesn't
            px, py = prev
            for rx, ry, rw, rh in (
                    (px, py, lw, y - py),                    # above (moving down)
                    (px, y + lh, lw, py + lh - (y + lh)),    # below (moving up)
                    (px, py, x - px, lh),                    # left (moving right)
                    (x + lw, py, px + lw - (x + lw), lh)):   # right (moving left)
                if rw > 0 and rh > 0:
                    disp.fill_rect(rx, ry, rw, rh, 0)


    def start(self):
        if self.is_running:
            return

        self._is_running = True

        # Screensaver must block any attempts to use the Renderer in another thread so it
        # never gives up the lock until it returns.
        with self.renderer.lock:
            try:
                disp = self.renderer.disp
                disp.fill_rect(0, 0, self.renderer.canvas_width, self.renderer.canvas_height, 0)
                prev = None
                while self._is_running:
                    if self.buttons.has_any_input() or self.buttons.override_ind:
                        break

                    if self.logo is not None:
                        pos = self._logo_pos()
                        try:
                            self._draw_logo(pos[0], pos[1], prev)
                        except MemoryError:
                            self.logo = None  # plain black screensaver instead
                        prev = pos
                    time.sleep(0.03)

                    self.cur_x += self.increment_x
                    self.cur_y += self.increment_y

                    # At each edge bump, calculate a new random rate of change for that axis
                    if self.cur_x < self.min_coords[0]:
                        self.cur_x = self.min_coords[0]
                        self.increment_x = self.rand_increment()
                        if self.increment_x < 0.0:
                            self.increment_x *= -1.0
                    elif self.cur_x > self.max_coords[0]:
                        self.cur_x = self.max_coords[0]
                        self.increment_x = self.rand_increment()
                        if self.increment_x > 0.0:
                            self.increment_x *= -1.0

                    if self.cur_y < self.min_coords[1]:
                        self.cur_y = self.min_coords[1]
                        self.increment_y = self.rand_increment()
                        if self.increment_y < 0.0:
                            self.increment_y *= -1.0
                    elif self.cur_y > self.max_coords[1]:
                        self.cur_y = self.max_coords[1]
                        self.increment_y = self.rand_increment()
                        if self.increment_y > 0.0:
                            self.increment_y *= -1.0

            except KeyboardInterrupt as e:
                # Exit triggered; close gracefully
                logger.info("Shutting down Screensaver")

                # Have to let the interrupt bubble up to exit the main app
                raise e

            finally:
                self._is_running = False

                # Restore the original screen (the canvas was never touched)
                self.renderer.show_image()



    def stop(self):
        self._is_running = False


