# rp2350: pause the frequent automatic garbage collection while the UI builds or redraws a screen.
#
# main.py sets gc.threshold(16 KB): collecting often keeps long-lived objects packed (heap fragmentation is
# the board's main memory problem), but every collection scans the whole ~470 KB heap (~9 ms at 360 MHz).
# Drawing makes lots of short-lived objects, so at 16 KB a screen paid for dozens of collections: the
# home screen drew in 279 ms with it, 60 ms without (2026-11-24). Screens pause it while they are built
# and drawn and after a tap; it is restored with one collection when the screen is drawn, closes, or the
# UI is idle again (buttons.wait_for), so flows between screens (signing, decoding) run as before.
import gc

_saved = None


def pause():
    global _saved
    if _saved is None:
        t = gc.threshold()
        if t != -1:
            _saved = t
            gc.threshold(-1)


def resume():
    global _saved
    if _saved is not None:
        gc.collect()
        gc.threshold(_saved)
        _saved = None
