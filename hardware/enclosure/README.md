# Case

A 3D-printable case for the Waveshare board with the [smartcard board](../smartcard-plate) on its back. About
99.9 x 66.3 x 25.2 mm.

<p>
  <img src="images/preview-front.png" width="45%" alt="Front of the case">
  <img src="images/preview-back.png" width="45%" alt="Back of the case">
</p>

## Print

| File | How |
|---|---|
| `enclosure-tray.stl` | Front face down, no supports |
| `enclosure-cover.stl` | As in the file (outer face down) |
| `enclosure-button-strip.stl` | As in the file (outer face down) |
| `enclosure-buttons.stl` | 3 buttons. No supports; use a brim |
| `enclosure-camera-cap.stl` | Flat side down |
| `enclosure-button-fit-test.stl` | Optional: a small piece of the tray, to test the strip and buttons first. Use a brim |

The `.step` files are for editing or viewing in a CAD program. `enclosure.py` generates everything
(`pip install cadquery`, then `python enclosure.py`).

You also need four countersunk M2x12 screws, and 5 mm standoffs on the Waveshare board instead of the 4 mm ones.

## Assemble

1. With the tray empty, run an M2 screw into its two corner holes once, to cut the thread.
2. Lay the Waveshare board glass down on a flat, soft surface. Lower the tray over it, front down, until both rest on the
   surface. That makes the glass flush. Keep it lying like this until the screws are in.
3. Put the buttons into the strip from the inside and hold them with tape over the caps. Pull the caps fully outwards: the
   switches' small grey plungers bend easily. Slide the strip into the grooves until it is level with the rim.
4. Connect the battery, after checking its polarity, and fix it between the boards with double-sided tape.
5. Press the smartcard board onto the header. Leave its two screw holes empty; the case screws use them.
6. Push the camera into the socket in the cover, lens outwards, with the cable through the slot. Press the camera cap over
   it and connect the cable.
7. Hold the cover tilted, with the card end up. Put its two hooks into the far wall, then lower the card end.
8. Put all four screws in loosely, the two far from the card slot first. Then tighten them gently and remove the tape.
