# Start-up file for Custos Touch: copy it to the board's filesystem as main.py. The app itself (lib/ssapp,
# lib/sk) is frozen into the firmware.
import gc
gc.collect()
gc.threshold(16 * 1024)  # collect often: keeps long-lived objects packed (fragmentation)

# The QR decoder's 150KB image buffer doubles as the display canvas
import qrdecode
qr_decoder = qrdecode.Decoder(320, 480)
from PIL import Image
Image.reserve((320, 480), qr_decoder.buffer())  # portrait canvas
Image.reserve_scratch(16 * 1024)
from seedsigner.hardware import camera
camera.set_decoder(qr_decoder)

from seedsigner.gui.renderer import Renderer
Renderer.configure_instance()          # display first (it sets the peripheral clock)...
from seedsigner.hardware.buttons import HardwareButtons
hb = HardwareButtons.get_instance()    # ...then the touch panel's I2C bus
import seedsigner.gui.touch  # noqa: F401

import ssapp
gc.collect()
print("Free RAM %d" % gc.mem_free())
ssapp.main()
