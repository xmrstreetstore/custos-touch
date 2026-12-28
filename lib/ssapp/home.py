# Home screen (portrait, card reader at the bottom): a large amber Scan tile
# and rounded rows for Seeds / Tools / Settings, after the user's mockup (2026-11-23).
# Returns 0 = Scan, 1 = Seeds, 2 = Tools, 3 = Settings, RET_CODE__POWER_BUTTON when the
# battery icon (top right) or, on Custos Touch, the power icon (top left) is tapped.
from seedsigner.gui.components import GUIConstants, Fonts, SeedSignerIconConstants
from seedsigner.gui.screens.screen import BaseScreen, RET_CODE__POWER_BUTTON
from ssapp import battery

from ssapp import NAME, SEEDKEEPER  # "SeedSigner" or "Custos" (product variant)
POWER_ICON = SEEDKEEPER          # Custos Touch only (user, 2026-12-27)
TILE_COLOR = GUIConstants.ACCENT_COLOR
TILE_INK = "#2A1E00"            # dark brown text/icon on the amber tile
ROW_COLOR = "#232326"
ROW_PRESSED = "#3A3A3F"
CHEVRON = "#8E8E93"
TITLE_COLOR = "#C7C7CC"
FONT = "OpenSans-SemiBold"

M = 12                          # side margin
TOP = 46                        # status bar height
TILE = (M, TOP + 6, 320 - M, TOP + 6 + 182)
ROW_H, ROW_GAP = 64, 12
ROWS_Y = TILE[3] + 16


class HomeScreen(BaseScreen):
    items = ("Seeds", "Tools", "Settings")

    def __post_init__(self):
        super().__post_init__()
        w = self.canvas_width
        self.tile = (M, TILE[1], w - M, TILE[3])
        self.rows = [(M, ROWS_Y + i * (ROW_H + ROW_GAP), w - M, ROWS_Y + i * (ROW_H + ROW_GAP) + ROW_H)
                     for i in range(len(self.items))]
        self.battery_box = (w - 70, 0, w, TOP)
        self.power_box = (0, 0, 56, TOP)
        self.battery_state = battery.read()

    # -- drawing --------------------------------------------------------------------
    def _scan_icon(self, d, cx, cy, ink):
        """QR viewfinder corners, 64x52, centred on cx, cy."""
        hw, hh, arm, t = 32, 26, 18, 5
        for sx in (-1, 1):
            for sy in (-1, 1):
                x, y = cx + sx * hw, cy + sy * hh       # outer corner
                xa, xb = sorted((x, x - sx * arm))
                ya, yb = sorted((y, y - sy * arm))
                hy = y if sy < 0 else y - t + 1         # horizontal arm, top row
                vx = x if sx < 0 else x - t + 1         # vertical arm, left column
                d.rectangle((xa, hy, xb, hy + t - 1), fill=ink)
                d.rectangle((vx, ya, vx + t - 1, yb), fill=ink)

    def _chevron(self, d, x, cy, color):
        for k in range(3):  # 3 px thick
            d.line(((x - 6 + k, cy - 7), (x + k, cy), (x - 6 + k, cy + 7)), fill=color)

    def _render_tile(self, pressed=False):
        d = self.image_draw
        x0, y0, x1, y1 = self.tile
        d.rounded_rectangle(self.tile, radius=18, fill="#FFD25A" if pressed else TILE_COLOR)
        cx = (x0 + x1) // 2
        self._scan_icon(d, cx, y0 + 66, TILE_INK)
        d.text((cx, y1 - 34), "Scan", fill=TILE_INK, font=Fonts.get_font(FONT, 34), anchor="ms")

    def _render_row(self, i, pressed=False):
        d = self.image_draw
        x0, y0, x1, y1 = self.rows[i]
        d.rounded_rectangle(self.rows[i], radius=14, fill=ROW_PRESSED if pressed else ROW_COLOR)
        cy = (y0 + y1) // 2
        d.text((x0 + 18, cy), self.items[i], fill=GUIConstants.BUTTON_FONT_COLOR,
               font=Fonts.get_font(FONT, 20), anchor="lm")
        self._chevron(d, x1 - 18, cy, CHEVRON)

    def _render_status(self):
        d = self.image_draw
        d.rectangle((0, 0, self.canvas_width, TOP - 1), fill=GUIConstants.BACKGROUND_COLOR)
        x = M + 4
        if POWER_ICON:
            d.text((x + 11, TOP // 2), SeedSignerIconConstants.POWER, fill=GUIConstants.BUTTON_FONT_COLOR,
                   font=Fonts.get_font(GUIConstants.ICON_FONT_NAME__SEEDSIGNER, 24), anchor="mm")
            x += 36
        d.text((x, TOP // 2), NAME, fill=TITLE_COLOR, font=Fonts.get_font(FONT, 17), anchor="lm")
        battery.draw_icon(d, self.canvas_width - M - 2, TOP // 2, self.battery_state)

    def _render(self):
        super()._render()
        self._render_status()
        self._render_tile()
        for i in range(len(self.items)):
            self._render_row(i)

    # -- input ----------------------------------------------------------------------
    def _press(self, draw_fn, *args):
        """Brief pressed-state flash before leaving the screen."""
        with self.renderer.lock:
            draw_fn(*args, pressed=True)
            self.renderer.show_image()

    def touch(self, x, y):
        def inside(b, pad=0):
            return b[0] - pad <= x < b[2] + pad and b[1] - pad <= y < b[3] + pad
        if inside(self.tile, ROW_GAP // 2):
            self._press(self._render_tile)
            return ("return", 0)
        for i, r in enumerate(self.rows):
            if inside(r, ROW_GAP // 2):
                self._press(self._render_row, i)
                return ("return", i + 1)
        if inside(self.battery_box) or (POWER_ICON and inside(self.power_box)):
            return ("return", RET_CODE__POWER_BUTTON)
        return None

    def _run(self):
        while True:
            # wait_for() hands taps to touch(); a hit ends the screen via TouchReturn
            self.hw_inputs.wait_for([])
