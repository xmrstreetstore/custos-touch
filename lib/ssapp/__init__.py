# Lean SeedSigner for the Waveshare RP2350-Touch-LCD-3.5.
#
# SeedSigner 0.8.7's own screens draw everything (lib/seedsigner/gui, unchanged look);
# this package replaces SeedSigner's Controller/Views/models with small flow functions
# that call those screens with the same titles, texts and button lists as SeedSigner's
# views (copied from lib/seedsigner/views/*), on the earlier app's proven seed/PSBT/QR
# code. Heavy SeedSigner modules (QR encoders, settings definitions) are imported only
# while needed and dropped afterwards (`forget`), so the board keeps enough free RAM.
#
# TEST USE ONLY - not reviewed for real funds.
import gc
import sys
import time

from seedsigner.gui.screens.screen import (RET_CODE__BACK_BUTTON, RET_CODE__POWER_BUTTON, ButtonOption,
                                            ButtonListScreen, LargeButtonScreen, MainMenuScreen, WarningScreen,
                                            DireWarningScreen, ErrorScreen, LargeIconStatusScreen)
from seedsigner.gui.components import SeedSignerIconConstants as Icons, FontAwesomeIconConstants as FA
from seedsigner.models.settings import Settings, SettingsConstants as SC

BACK = RET_CODE__BACK_BUTTON


def forget(*prefixes):
    """Drop modules from sys.modules (and their RAM) once a flow is done with them."""
    for name in list(sys.modules):
        for p in prefixes:
            if name == p or name.startswith(p + "."):
                del sys.modules[name]
                break
    gc.collect()


class Home(Exception):
    """Raised to unwind straight back to the main menu (SeedSigner's clear_history)."""


# Product variant (2026-11-24): the same source builds two firmwares.
#   SeedSigner-Touch  stock (board WAVESHARE_RP2350_TOUCH_LCD_3_5)
#   Custos-Touch      + SeedKeeper import over the SEC1210 (board CUSTOS_TOUCH_RP2350, which freezes
#                     lib/sk and custos_product.py)
#   Shieldsigner Touch  + SeedKeeper and Shieldsigner's own features, lib/shsi (board
#                     SHIELDSIGNER_TOUCH_RP2350, which also freezes shieldsigner_product.py)
CUSTOS = SHIELD = False
try:
    from custos_product import PRODUCT, VERSION, NAME  # noqa: F401
    SEEDKEEPER = CUSTOS = True
except ImportError:
    try:
        from shieldsigner_product import PRODUCT, VERSION, NAME  # noqa: F401
        SEEDKEEPER = SHIELD = True
    except ImportError:
        PRODUCT = "SeedSigner-Touch"  # name and version shown on the splash screen
        VERSION = "0.2"
        NAME = "SeedSigner"           # home screen title
        SEEDKEEPER = False


class App:
    VERSION = VERSION
    UPSTREAM_VERSION = "0.8.7"  # SeedSigner version whose UI this is built on

    def __init__(self):
        from seedsigner.hardware.buttons import HardwareButtons
        self.settings = Settings.get_instance()
        if SHIELD:
            from shsi import settings as shield_settings
            shield_settings.install()
        self.hw = HardwareButtons.get_instance()
        self.hw.controller = self          # screensaver timing (see buttons.wait_for)
        self.seeds = []                    # in-memory seeds (ssapp.seeds.Seed)
        self.psbt = None                   # embit PSBT being signed
        self.psbt_seed = None
        self.descriptor = None             # Shieldsigner: loaded multisig wallet descriptor
        self.screensaver_activation_ms = 2 * 60 * 1000
        self.is_screensaver_start_allowed = True

    # -- SeedSigner Controller bits the screens rely on ------------------------------
    def start_screensaver(self):
        from seedsigner.views.screensaver import ScreensaverScreen
        ScreensaverScreen(self.hw).start()
        forget("seedsigner.views")

    def reset_screensaver_timeout(self):
        self.hw.update_last_input_time()

    # -- helpers ------------------------------------------------------------------------
    def run_screen(self, cls, **kw):
        gc.collect()
        screen = cls(**kw)
        try:
            return screen.display()
        finally:
            screen = None
            gc.collect()

    def setting(self, attr):
        return self.settings.get_value(attr)

    def not_yet_implemented(self, text="This is still on our to-do list!"):
        # SeedSigner's NotYetImplementedView
        self.run_screen(WarningScreen, title="Work In Progress", status_headline="Not Yet Implemented",
                        text=text, button_data=[ButtonOption("Back to main menu")])
        raise Home()

    def error(self, title="Error", status_headline=None, text=None, button_text="Back to Main Menu",
              show_back_button=True, home=True):
        # SeedSigner's ErrorView
        self.run_screen(ErrorScreen, title=title, status_icon_name=Icons.ERROR, status_headline=status_headline,
                        text=text, button_data=[ButtonOption(button_text)], show_back_button=show_back_button)
        if home:
            raise Home()

    # -- main loop ----------------------------------------------------------------------
    def start(self):
        try:
            if CUSTOS:
                from custos_splash import SplashScreen
            else:
                from seedsigner.views.screensaver import OpeningSplashScreen as SplashScreen
            self.run_screen(SplashScreen)
            SplashScreen = None
        except Exception as e:  # cosmetic; never block start-up
            sys.print_exception(e)
        forget("seedsigner.views")
        forget("custos_splash")
        forget("custos_logo")
        while True:
            try:
                self.main_menu()
            except Home:
                pass
            except Exception as e:
                if type(e).__name__ == "StopFlowBasedTest":  # host tests
                    raise
                sys.print_exception(e)
                gc.collect()
                self.unhandled_exception(e)

    def unhandled_exception(self, e):
        # SeedSigner's UnhandledExceptionView (System Error)
        try:
            self.run_screen(ErrorScreen, title="System Error", status_headline=type(e).__name__,
                            text=str(e)[:120] or " ", button_data=[ButtonOption("Back to Main Menu")])
        except Exception as e2:
            sys.print_exception(e2)

    def main_menu(self):
        # Portrait home screen (ssapp/home.py) in place of SeedSigner's MainMenuView grid
        from ssapp.home import HomeScreen
        self.psbt = None
        self.psbt_seed = None
        while True:
            n = self.run_screen(HomeScreen)
            if n == RET_CODE__POWER_BUTTON:
                self.power_options()
            elif n == 0:
                from ssapp import scan
                scan.scan(self)
            elif n == 1:
                from ssapp import seeds
                seeds.seeds_menu(self)
            elif n == 2:
                from ssapp import tools
                tools.tools_menu(self)
            elif n == 3:
                from ssapp import settings
                settings.settings_menu(self)

    def power_options(self):
        # SeedSigner's PowerOptionsView / RestartView / PowerOffView
        RESET = ButtonOption("Restart", Icons.RESTART)
        POWER_OFF = ButtonOption("Power off", Icons.POWER)
        n = self.run_screen(LargeButtonScreen, title="Reset / Power", show_back_button=True,
                            button_data=[RESET, POWER_OFF])
        if n == 0:
            from seedsigner.gui.screens.screen import ResetScreen
            screen = ResetScreen()
            screen._render()
            screen.renderer.show_image()
            time.sleep(0.25)
            import machine
            machine.reset()
        elif n == 1 and SEEDKEEPER:  # Custos and Shieldsigner Touch: really off (user, 2026-12-27)
            self.power_off()
        elif n == 1:
            from seedsigner.gui.screens.screen import PowerOffNotRequiredScreen
            self.run_screen(PowerOffNotRequiredScreen)

    def power_off(self):
        from seedsigner.gui.components import TextArea
        from seedsigner.gui.screens.screen import BaseTopNavScreen
        from ssapp import battery
        screen = BaseTopNavScreen(title="Powering Off", show_back_button=False)
        screen.components.append(TextArea(
            text="All in-memory data will be wiped.\n\nPress the PWR button to turn it on again.",
            screen_y=screen.top_nav.height, height=screen.canvas_height - screen.top_nav.height))
        screen._render()
        screen.renderer.show_image()
        time.sleep(2)
        battery.power_off()
        # still running: the power chip didn't answer
        self.error(title="Power Off", status_headline="Still on",
                   text="Hold the PWR button for 6 seconds to turn it off.", button_text="OK", show_back_button=False)


def main():
    App().start()
