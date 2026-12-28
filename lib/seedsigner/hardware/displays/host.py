# rp2350: stand-in display for host-side tests (MicroPython unix port).


class HostDisplay:
    def __init__(self, width=320, height=480):
        self.width = width
        self.height = height
        self.frames = 0
        self.on_show = None  # optional callback(image) set by tests

    def show_image(self, image, x=0, y=0, region=None):
        self.frames += 1
        if self.on_show:
            self.on_show(image)

    def show_portrait_gray(self, x, y, w, h, src, src_w=320):
        self.frames += 1

    def fill_rect(self, x, y, w, h, color565=0):
        pass

    def invert(self, enabled=True):
        pass

    def cleanup(self):
        pass
