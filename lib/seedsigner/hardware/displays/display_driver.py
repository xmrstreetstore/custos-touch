# rp2350: display driver factory for the Waveshare RP2350-Touch-LCD-3.5.
# Replaces SeedSigner's Raspberry Pi drivers (ST7789/ILI9341/ILI9486 over spidev).
DISPLAY_TYPE__ST7789 = "st7789"
DISPLAY_TYPE__ILI9341 = "ili9341"
DISPLAY_TYPE__ILI9486 = "ili9486"
DISPLAY_TYPE__ST7796 = "st7796"
ALL_DISPLAY_TYPES = [DISPLAY_TYPE__ST7789, DISPLAY_TYPE__ILI9341, DISPLAY_TYPE__ILI9486, DISPLAY_TYPE__ST7796]


class DisplayDriverFactory:
    @classmethod
    def instantiate_display_driver(cls, display_type=DISPLAY_TYPE__ST7796, width=320, height=480):
        import sys
        if sys.platform != "rp2":
            from .host import HostDisplay
            return HostDisplay(width, height)
        from .st7796 import ST7796
        return ST7796()
