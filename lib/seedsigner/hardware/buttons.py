# rp2350: touch input for the SeedSigner UI port. Replaces the Raspberry Pi
# joystick/keys (RPi.GPIO). The API (HardwareButtons, HardwareButtonsConstants,
# wait_for, check_for_low, ...) is unchanged so SeedSigner's screens run as-is.
#
# A tap is offered to the current screen's `touch(x, y)` handler (see
# seedsigner/gui/touch.py). The handler either injects a joystick key into the
# screen's own input loop, or ends the screen with a return value (raised as
# TouchReturn and caught in BaseScreen.display()).
import logging
import time

from seedsigner.hardware import gcpause  # rp2350

from seedsigner.models.singleton import Singleton

logger = logging.getLogger(__name__)


class TouchReturn(Exception):
    """Raised from wait_for() to end the current screen with `value`."""
    def __init__(self, value):
        super().__init__()
        self.value = value


class HardwareButtonsConstants:
    KEY_UP = 31
    KEY_DOWN = 35
    KEY_LEFT = 29
    KEY_RIGHT = 37
    KEY_PRESS = 33

    KEY1 = 40
    KEY2 = 38
    KEY3 = 36

    OVERRIDE = 1000

    ALL_KEYS = [
        KEY_UP,
        KEY_DOWN,
        KEY_LEFT,
        KEY_RIGHT,
        KEY_PRESS,
        KEY1,
        KEY2,
        KEY3,
    ]

    KEYS__LEFT_RIGHT_UP_DOWN = [KEY_LEFT, KEY_RIGHT, KEY_UP, KEY_DOWN]
    KEYS__ANYCLICK = [KEY_PRESS, KEY1, KEY2, KEY3]


# Touch panel (FT6336U) -> screen coordinates. The panel reports portrait
# coordinates (0..319, 0..479) matching MADCTL 0x48, which is also the UI's
# orientation (native portrait, card reader at the bottom), so no mapping is needed.


class _FT6336U:
    ADDR = 0x38

    def __init__(self):
        from machine import Pin, I2C
        self.i2c = I2C(1, sda=Pin(34), scl=Pin(35), freq=400_000)
        self.rst = Pin(24, Pin.OUT, value=1)
        self.rst(0)
        time.sleep_ms(20)
        self.rst(1)
        time.sleep_ms(300)
        self.i2c.writeto_mem(self.ADDR, 0xD0, b"\x00")  # point mode, gestures off
        self._buf = bytearray(5)

    def read(self):
        """(x, y) in screen coordinates while touched, else None."""
        try:
            self.i2c.readfrom_mem_into(self.ADDR, 0x02, self._buf)
        except OSError:
            return None
        b = self._buf
        if not (b[0] & 0x0F):
            return None
        x = ((b[1] & 0x0F) << 8) | b[2]
        y = ((b[3] & 0x0F) << 8) | b[4]
        return max(0, min(319, x)), max(0, min(479, y))


class HardwareButtons(Singleton):
    # Drag distance (px) that counts as one joystick step when swiping lists
    DRAG_STEP = 36
    TAP_SLOP = 12

    @classmethod
    def get_instance(cls):
        if cls._instance is None:
            self = cls.__new__(cls)
            cls._instance = self
            try:
                self.panel = _FT6336U()
            except ImportError:
                self.panel = None  # host tests: feed taps with inject_tap()
            self.override_ind = False
            self.screen = None       # set by BaseScreen.display()
            self._queue = []         # keys waiting to be returned
            self._taps = []          # host tests: scripted (x, y) taps
            self.cur_input = None
            self.cur_input_started = None
            self.last_input_time = int(time.time() * 1000)
            self.first_repeat_threshold = 225
            self.next_repeat_threshold = 250
        return cls._instance

    # -- touch ---------------------------------------------------------------------
    def inject_tap(self, x, y):
        """Host tests: queue a tap."""
        self._taps.append((x, y))

    def _read_gesture(self):
        """Wait for a finger-down/up; returns ("tap", x, y) or ("drag", x, y, dy_steps)."""
        if self.panel is None:
            if self._taps:
                x, y = self._taps.pop(0)
                return ("tap", x, y)
            return None
        p = self.panel.read()
        if p is None:
            return None
        x0, y0 = p
        # rp2350: a screen can take the whole touch itself (the list scroll bar): touch_down() says
        # yes, then it gets every finger move and the release, and nothing else happens.
        down = getattr(self.screen, "touch_down", None)
        if down is not None:
            gcpause.pause()
            if down(x0, y0):
                last_y = y0
                released = 0
                hold = getattr(self.screen, "touch_hold", None)  # rp2350: repeat while held (keypad delete)
                while released < 3:
                    q = self.panel.read()
                    if q is None:
                        released += 1
                    else:
                        released = 0
                        if hold is not None:
                            hold()
                        if abs(q[1] - last_y) >= 2:
                            last_y = q[1]
                            self.screen.touch_move(q[0], q[1])
                    time.sleep_ms(10)
                self.screen.touch_up()
                self.update_last_input_time()
                return None
        last = p
        steps_sent = 0
        step_px = getattr(self.screen, "drag_step", None) or self.DRAG_STEP
        released = 0
        while released < 3:
            q = self.panel.read()
            if q is None:
                released += 1
            else:
                released = 0
                last = q
                steps = int((y0 - q[1]) / step_px)
                if steps != steps_sent and abs(q[1] - y0) > self.TAP_SLOP:
                    # Live list scrolling while the finger moves
                    delta = steps - steps_sent
                    steps_sent = steps
                    return ("drag", x0, y0, delta)
            time.sleep_ms(10) if hasattr(time, "sleep_ms") else time.sleep(0.01)
        if steps_sent or abs(last[0] - x0) > 3 * self.TAP_SLOP or abs(last[1] - y0) > 2 * self.TAP_SLOP:
            return None  # end of a drag (rp2350: also a short vertical swipe): not a tap
        return ("tap", x0, y0)

    def _handle_gesture(self, g, keys):
        screen = self.screen
        if g[0] == "drag":
            drag = getattr(screen, "drag", None) if screen is not None else None
            if drag is not None:
                # Screen-specific swipe handling (e.g. ignore swipes on keyboards)
                r = drag(g[1], g[2], g[3])
                if r:
                    self._queue.extend(k for k in r if k in keys)
                return
            key = HardwareButtonsConstants.KEY_DOWN if g[3] > 0 else HardwareButtonsConstants.KEY_UP
            for _ in range(abs(g[3])):
                if key in keys:
                    self._queue.append(key)
            return
        x, y = g[1], g[2]
        handler = getattr(screen, "touch", None) if screen is not None else None
        if handler is None:
            # No handler: any tap acts as the joystick click
            if HardwareButtonsConstants.KEY_PRESS in keys:
                self._queue.append(HardwareButtonsConstants.KEY_PRESS)
            return
        result = handler(x, y)
        if result is None:
            return
        kind, value = result
        if kind == "return":
            raise TouchReturn(value)
        if kind == "key":
            self._queue.append(value)
        elif kind == "keys":
            self._queue.extend(value)

    # -- SeedSigner API ------------------------------------------------------------
    def wait_for(self, keys=[]) -> int:
        # rp2350: the lean app sets hb.controller (screensaver timing); else SeedSigner's
        controller = getattr(self, "controller", None)
        if controller is None:
            from seedsigner.controller import Controller
            controller = Controller.get_instance()
        self.override_ind = False

        while True:
            if self.override_ind:
                self.override_ind = False
                return HardwareButtonsConstants.OVERRIDE

            while self._queue:
                k = self._queue.pop(0)
                if k in keys:
                    self.update_last_input_time()
                    return k

            cur_time = int(time.time() * 1000)
            if cur_time - self.last_input_time > controller.screensaver_activation_ms and controller.is_screensaver_start_allowed:
                controller.start_screensaver()
                self.update_last_input_time()
                time.sleep(self.next_repeat_threshold / 1000.0)
                continue

            g = self._read_gesture()
            if g is not None:
                self.update_last_input_time()
                gcpause.pause()  # rp2350: the screen redraws after a tap; GC resumes when idle again
                self._handle_gesture(g, keys)
                continue
            gcpause.resume()

            if self.panel is None and not self._taps and not self._queue:
                # Host tests: nothing scripted left; stop the Controller loop
                from seedsigner.controller import StopFlowBasedTest
                raise StopFlowBasedTest()

            time.sleep(0.01)

    def update_last_input_time(self):
        self.last_input_time = int(time.time() * 1000)

    def trigger_override(self) -> bool:
        self.override_ind = True

    def check_for_low(self, key: int = None, keys=None) -> bool:
        """True if one of the keys was triggered by a pending tap (non-blocking)."""
        if key:
            keys = [key]
        if self._queue and self._queue[0] in keys:
            self._queue.pop(0)
            self.update_last_input_time()
            return True
        return False

    def has_any_input(self) -> bool:
        if self.panel is None:
            return bool(self._taps)
        return self.panel.read() is not None
