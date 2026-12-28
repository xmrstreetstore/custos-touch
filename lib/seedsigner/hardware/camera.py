# rp2350: camera for the SeedSigner UI port. Replaces the Raspberry Pi picamera
# version. The OV5640 (lib/ov5640.py) captures 320x480 greyscale straight into the
# quirc QR decoder's image buffer, which is also the display canvas's buffer (the
# board can't hold two 150KB buffers; the scan screen redraws everything after).
import time

from gettext import gettext as _
from PIL import Image

from seedsigner.models.settings import Settings, SettingsConstants
from seedsigner.models.singleton import Singleton

# The quirc decoder (firmware module `qrdecode`), created at boot (main.py) so its
# buffer can be the canvas. Host tests leave it None.
DECODER = None


def set_decoder(decoder):
    global DECODER
    DECODER = decoder


class CameraConnectionError(Exception):
    pass


class Frame:
    """One captured frame. `buf` is the 320x480 greyscale image (portrait, as the
    sensor delivers it); `qr_results` runs the decoder (quirc or ZBar, see qrdecode) on it the
    first time it's read."""
    width = 320
    height = 480

    def __init__(self, buf):
        self.buf = buf
        self._results = None
        self.grids = 0

    def tobytes(self):
        """rp2350: SHA-256 of the pixels (taken at capture time) instead of the 150KB
        of pixels themselves; image entropy hashes this."""
        return self.digest

    @property
    def qr_results(self):
        if self._results is None:
            res = DECODER.decode()
            self.grids = DECODER.count()
            self._results = [payload for payload, mirrored in res]
        return self._results


class Camera(Singleton):
    _video_stream = None
    _picamera = None
    _camera_rotation = None
    _ov = None

    @classmethod
    def get_instance(cls):
        if cls._instance is None:
            cls._instance = cls.__new__(cls)
        cls._instance._camera_rotation = int(Settings.get_instance().get_value(SettingsConstants.SETTING__CAMERA_ROTATION))
        return cls._instance

    def _open(self):
        if self._ov is not None:
            return
        if DECODER is None:
            raise CameraConnectionError()
        try:
            import ov5640
            from seedsigner.hardware.buttons import HardwareButtons
            panel = HardwareButtons.get_instance().panel
            self._ov = ov5640.Camera(panel.i2c if panel else None)
        except (ImportError, OSError):
            raise CameraConnectionError()

    def _close(self):
        if self._ov is not None:
            self._ov.close()
            self._ov = None

    def start_video_stream_mode(self, resolution=(512, 384), framerate=12, format="bgr"):
        self._open()
        self._video_stream = True

    def read_video_stream(self, as_image=False, poll=None):
        if not self._video_stream:
            raise Exception("Must call start_video_stream first.")
        # buffer() also runs quirc_begin(), resetting quirc's per-frame state
        buf = DECODER.buffer()
        if not self._ov.capture(buf, poll=poll):  # rp2350: poll = touch check while the frame transfers
            return None
        return Frame(buf)

    def stop_video_stream_mode(self):
        self._video_stream = None
        self._close()
        if DECODER is not None:
            DECODER.release()  # rp2350: ZBar's 40 KB working memory is only needed while scanning

    def start_single_frame_mode(self, resolution=(720, 480)):
        self._open()

    def capture_frame(self):
        import hashlib
        buf = DECODER.buffer()
        for _ in range(3):
            if self._ov.capture(buf):
                f = Frame(buf)
                f.digest = hashlib.sha256(buf).digest()
                return f
        return None

    def stop_single_frame_mode(self):
        self._close()
