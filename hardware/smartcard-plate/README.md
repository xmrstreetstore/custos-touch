# Smartcard board v1.0

A 92.4 x 61 mm board that plugs onto the 2x16 header (J8) on the back of the Waveshare RP2350-Touch-LCD-3.5. It adds a
reader for full-size smartcards.

![Top](render_top.png)

- **Reader:** Microchip SEC1210/PV-UR2, on UART0 (GPIO32 = board TX, GPIO33 = board RX)
- **Card slot:** Amphenol 7712P0225A25LF. The card goes in **chip side down**
- **Power:** GPIO44 high turns the reader on (3.3 V switch and a 5 V boost converter)
- The opening in the middle is for the camera

## Order (JLCPCB)

1. Upload `production/rp2350-smartcard-plate-gerbers.zip`: 2 layers, 1.6 mm.
2. Choose assembly on **both sides**, and upload `production/bom-jlcpcb.csv` and `production/cpl-jlcpcb.csv`.
3. **U1 (SEC1210/PV-UR2) has no LCSC number.** Buy it elsewhere, for example Digi-Key SEC1210/PV-UR2-ND, and send it in
   or solder it yourself.
4. In the placement preview, check the rotation of U1, U2, Q1, Q2, D1, D2 and J1. J1 is on the bottom.
5. Solder the card slot J2 (7712P0225A25LF, Digi-Key 609-7712P0225A25LF-ND) by hand, on the top.

`production/bom-full.csv` has every part. To check the fit first, print `production/fit-check-1to1.pdf` at 100 % or 3D-print
`production/fit-check-plate.stl`.

## Files

Open `rp2350-smartcard-plate.kicad_pro` in KiCad 9 or later. The Python files are the scripts that generated the design,
for reference; `../enclosure/enclosure.py` also reads the board's dimensions from them.
