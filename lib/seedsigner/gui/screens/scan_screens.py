import time

from dataclasses import dataclass
from gettext import gettext as _
from PIL import Image, ImageDraw

from seedsigner.gui import renderer
from seedsigner.gui.components import GUIConstants, Fonts, resize_image_to_fill
# rp2350: DecodeQR only used as a type annotation upstream; not imported (memory)
DecodeQR = None
from seedsigner.models.threads import BaseThread, ThreadsafeCounter

from .screen import BaseScreen




@dataclass
class ScanScreen(BaseScreen):
    _rp2_no_initial_show = True  # rp2350: the canvas holds camera pixels here
    """
    Live preview has to balance three competing threads:
    * Camera capturing frames and making them available to read.
    * Decoder analyzing frames for QR codes.
    * Live preview display writing frames to the screen.

    All of this would ideally be rewritten as in C/C++/Rust with python bindings for
    vastly improved performance.

    Until then, we have to balance the resources the Pi Zero has to work with. Thus, we
    set a modest fps target for the camera: 5fps. At this pace, the decoder and the live
    display can more or less keep up with the flow of frames without much wasted effort
    in any of the threads.

    Note: performance tuning was targeted for the Pi Zero.

    The resolution (480x480) has not been tweaked in order to guarantee that our
    decoding abilities remain as-is. It's possible that more optimizations could be made
    here (e.g. higher res w/no performance impact? Lower res w/same decoding but faster
    performance? etc).

    Note: This is quite a lot of important tasks for a Screen to be managing; much of
    this should probably be refactored into the Controller.
    """
    decoder: DecodeQR = None
    instructions_text: str = None
    resolution: tuple[int,int] = (480, 480)
    framerate: int = 6  # TODO: alternate optimization for Pi Zero 2W?
    render_rect: tuple[int,int,int,int] = None

    FRAME__ADDED_PART = 1
    FRAME__REPEATED_PART = 2
    FRAME__MISS = 3

    def __post_init__(self):
        # rp2350: no threads; _run() captures, previews, overlays and decodes in one loop.
        from seedsigner.hardware.camera import Camera
        super().__post_init__()

        self.instructions_text = "< " + _("back") + "  |  " + _(self.instructions_text)

        self.camera = Camera.get_instance()
        self.camera.start_video_stream_mode(resolution=self.resolution, framerate=self.framerate, format="rgb")

        self.frames_decode_status = ThreadsafeCounter()

        # Camera preview above, SeedSigner's instructions / progress overlay in a strip below
        self.strip_height = GUIConstants.BUTTON_HEIGHT + 2 * GUIConstants.EDGE_PADDING
        self.preview_height = self.canvas_height - self.strip_height
        self.instructions_font = Fonts.get_font(GUIConstants.get_body_font_name(), GUIConstants.get_button_font_size())
        (left, top, right, bottom) = self.instructions_font.getbbox("100%")
        self.progress_text_width = right - left


    def _render(self):
        # Nothing to draw up front: the first camera frame fills the screen
        pass


    def _render_overlay(self):
        """SeedSigner's LivePreviewThread overlay, drawn into the bottom strip."""
        # Drawn into the canvas's bottom rows, i.e. the camera frame buffer, AFTER the
        # frame was decoded (the next capture overwrites it): no extra 23KB buffer.
        from PIL.Image import _Window
        W = self.canvas_width
        strip = _Window.of(self.canvas, 0, self.preview_height, W, self.strip_height)
        draw = ImageDraw.Draw(strip)
        draw.rectangle((0, 0, W, self.strip_height), fill=GUIConstants.BACKGROUND_COLOR)
        progress_percentage = self.decoder.get_percent_complete()
        if progress_percentage == 0:
            draw.text(xy=(int(W/2), self.strip_height - GUIConstants.EDGE_PADDING),
                      text=self.instructions_text,
                      fill=GUIConstants.BODY_FONT_COLOR,
                      font=self.instructions_font,
                      anchor="ms")
        else:
            indicator_size = 10
            rect_w = W - 2*GUIConstants.EDGE_PADDING - indicator_size - GUIConstants.COMPONENT_PADDING
            rect_x, rect_y = GUIConstants.EDGE_PADDING, GUIConstants.EDGE_PADDING
            rect_h = GUIConstants.BUTTON_HEIGHT
            progress_bar_thickness = 4
            progress_bar_width = rect_w - 2*GUIConstants.EDGE_PADDING - self.progress_text_width - int(GUIConstants.EDGE_PADDING/2)
            bar_y0 = rect_y + int((rect_h - progress_bar_thickness) / 2)
            bar_y1 = rect_y + int((rect_h + progress_bar_thickness) / 2)
            bar_x0 = rect_x + GUIConstants.EDGE_PADDING
            draw.rounded_rectangle((bar_x0, bar_y0, bar_x0 + progress_bar_width, bar_y1),
                                   fill=GUIConstants.INACTIVE_COLOR, radius=8)
            progress_percentage = self.decoder.get_percent_complete(weight_mixed_frames=True)
            draw.rounded_rectangle((bar_x0, bar_y0, bar_x0 + int(progress_percentage * progress_bar_width / 100.0), bar_y1),
                                   fill=GUIConstants.GREEN_INDICATOR_COLOR, radius=8)
            draw.text(xy=(rect_x + rect_w - GUIConstants.EDGE_PADDING, rect_y + int(rect_h / 2)),
                      text=_("{}%").format(progress_percentage),
                      fill=GUIConstants.BODY_FONT_COLOR,
                      font=self.instructions_font,
                      anchor="rm")
            status_color = {
                ScanScreen.FRAME__ADDED_PART: GUIConstants.SUCCESS_COLOR,
                ScanScreen.FRAME__REPEATED_PART: GUIConstants.INACTIVE_COLOR,
            }.get(self.frames_decode_status.cur_count)
            if status_color:
                x1 = W - GUIConstants.EDGE_PADDING
                y0 = rect_y + int((rect_h - indicator_size) / 2)
                draw.ellipse((x1 - indicator_size, y0, x1, y0 + indicator_size),
                             fill=status_color, outline="black", width=1)
        self.renderer.disp.show_image(self.canvas, region=(0, self.preview_height, W, self.canvas_height))


    def _cancel_requested(self):
        if not self.hw_inputs.has_any_input():
            return False
        # Wait for the finger to lift so the tap doesn't land on the next screen
        while self.hw_inputs.has_any_input():
            time.sleep(0.02)
        return True


    def _run(self):
        """
            rp2350: single loop instead of SeedSigner's camera/preview/decoder threads.
            Per-frame timings go to the USB console for diagnostics.
        """
        from seedsigner.models.qr_status import DecodeQRStatus  # rp2350

        disp = self.renderer.disp
        num_frames = 0
        try:
            while True:
                t0 = time.ticks_ms()
                frame = self.camera.read_video_stream()
                if frame is None:
                    continue
                t1 = time.ticks_ms()
                disp.show_portrait_gray(0, 0, self.canvas_width, self.preview_height, frame.buf)
                if self._cancel_requested():
                    return False
                t2 = time.ticks_ms()

                status = self.decoder.add_image(frame)
                t3 = time.ticks_ms()
                self._render_overlay()  # after decoding: it draws into the frame buffer
                num_frames += 1
                print("scan %d: capture %d, preview %d, decode %d ms, grids %d, codes %d, status %s, %d%%" % (
                    num_frames, time.ticks_diff(t1, t0), time.ticks_diff(t2, t1), time.ticks_diff(t3, t2),
                    frame.grids, len(frame.qr_results), status, self.decoder.get_percent_complete()))

                if status in (DecodeQRStatus.COMPLETE, DecodeQRStatus.INVALID):
                    break

                if status == DecodeQRStatus.FALSE:
                    self.frames_decode_status.set_value(self.FRAME__MISS)
                elif status == DecodeQRStatus.PART_COMPLETE:
                    self.frames_decode_status.set_value(self.FRAME__ADDED_PART)
                elif status == DecodeQRStatus.PART_EXISTING:
                    self.frames_decode_status.set_value(self.FRAME__REPEATED_PART)

                if self._cancel_requested():
                    return False
        finally:
            self.camera.stop_video_stream_mode()
