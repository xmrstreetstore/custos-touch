# Custos Touch

**A DIY, air-gapped Bitcoin signing device with a full touchscreen and a smartcard reader, built around an
off-the-shelf Waveshare RP2350 board.** Around $50-60 in parts.

<p align="center">
  <img src="docs/device.jpg" height="380" alt="The finished device showing the Custos home screen: Scan, Seeds, Tools, Settings">
  &nbsp;
  <img src="docs/smartcard-board.jpg" height="380" alt="The smartcard board that plugs onto the back of the Waveshare board">
</p>

It works much like [SeedSigner](https://seedsigner.com) and Shieldsigner: load a seed, scan a transaction as a QR code,
check it on the screen, and show the signed transaction as a QR code. The focus is on loading the seed from a
PIN-protected SeedKeeper smartcard. It is the touchscreen sibling of [Custos OS](https://github.com/xmrstreetstore/custos-os).

> [!WARNING]
> **Version 0.1 is for testing.** Nobody has independently reviewed this code. Use throwaway or testnet seeds, not
> real funds. Please read [Security](#security) first.

## Video

The parts, the assembly and a full demo, including the import into Sparrow Wallet:

<p align="center">
  <a href="https://youtu.be/TJtTZ1miQLw"><img src="docs/video.jpg" width="640" alt="Watch the video on YouTube: DIY Bitcoin signer with a full touchscreen"></a>
</p>
<p align="center"><b><a href="https://youtu.be/TJtTZ1miQLw">▶ Watch on YouTube</a></b></p>

## What it does

- Scan a SeedQR, type 12 or 24 words, or load a seed from a SeedKeeper card
- Save a seed to a SeedKeeper card, with or without its passphrase
- Create a seed from a camera photo or dice rolls, or calculate the last word
- BIP-39 passphrases, on a keyboard made for the touchscreen
- Export the xpub as a QR code (tested with Sparrow Wallet)
- Review and sign PSBTs by QR code
- Seeds are only kept in memory, and are gone when the power is off

**Not in v0.1:** Electrum seeds, address explorer, verify address, sign message and BIP-85. Their menu items show
"Work In Progress". Settings are not kept after a restart.

## Parts

| Part | Notes |
|---|---|
| [Waveshare RP2350-Touch-LCD-3.5](https://www.waveshare.com/rp2350-touch-lcd-3.5.htm), **camera version** | 3.5" 320x480 touch display, RP2350B, about $30-35 |
| Smartcard board | Our own design: [`hardware/smartcard-plate`](hardware/smartcard-plate). Full-size cards |
| [OV5640 camera module](https://www.aliexpress.com/item/1005007298394579.html) | Choose the **FF-80 degrees** version (fixed focus), which is the one used here. It has the longer ribbon cable. See the [note on orientation](#camera-orientation) |
| 3.7 V LiPo battery | 800 mAh used here. It has to fit between the two boards. **Check the connector's polarity before plugging it in** |
| 3D-printed case | [`hardware/enclosure`](hardware/enclosure) |
| 4 x M2x12 countersunk screws | They hold the case together |
| 2 x M2 standoffs, 5 mm | In place of the 4 mm ones on the Waveshare board |
| SeedKeeper smartcard | A JavaCard with the SeedKeeper applet |

Assembled devices, DIY kits and the smartcard board: [xmrstreet.store](https://xmrstreet.store/product/custos-touch/)

## Build it

1. Order the smartcard board: [instructions](hardware/smartcard-plate/README.md).
2. Print the case: [instructions](hardware/enclosure/README.md).
3. Install the firmware (below) before closing the case.
4. Fix the battery between the boards with double-sided tape, and assemble.

## Firmware

### Install

Download `custos-touch-v0.1.uf2` and `main.py` from the
[latest release](https://github.com/xmrstreetstore/custos-touch/releases/latest), or build the firmware yourself (below).
To check the download, compare `sha256sum custos-touch-v0.1.uf2` with `SHA256SUMS` in the release.

1. Hold **BOOT**, tap **RESET**, and release BOOT. The board shows up as a USB drive called `RP2350`.
2. Copy the `.uf2` file to that drive. The board restarts.
3. Copy the start-up file with [mpremote](https://docs.micropython.org/en/latest/reference/mpremote.html)
   (`pip install mpremote`). This is only needed the first time. If you
   built it yourself, the file is `board/main.py`:

   ```sh
   mpremote cp main.py :main.py
   mpremote reset
   ```

### Build from source

You need Git and Docker, on Linux or macOS:

```sh
git clone https://github.com/xmrstreetstore/custos-touch.git
cd custos-touch
./build.sh
```

This fetches the pinned versions of MicroPython and libsecp256k1 and writes `out/custos-touch.uf2`.

### Camera orientation

OV5640 modules come with the sensor either way up. The firmware is set for the standard module used in the current build.
If your picture is upside down, open [`lib/ov5640.py`](lib/ov5640.py), add `0x06` to both `flip` values and remove it from
both `mirror` values (so `0x07`/`0x06` and `0x01`/`0x00`), and build again.

## Security

What to know before you trust it with anything:

- **No wireless.** The board has no Wi-Fi or Bluetooth.
- **USB is not locked.** MicroPython's USB console is active, so a computer connected by USB can read the device's
  memory and change its files. Never connect it to a computer while a seed is loaded; charge it from a wall adapter.
- **No secure boot.** The device does not check its own firmware. Someone with physical access can replace it.
- **The chip is overclocked** to 360 MHz at 1.30 V (rated: 150 MHz at 1.10 V). It ran a 3-minute stress test without
  errors on our board, but other boards can differ.
- **Keep a second backup** of any seed you put on a card.

Found a problem? Please open an issue. For something sensitive, mail info@xmrstreet.store instead.

## What's where

| Path | What |
|---|---|
| `lib/ssapp` | The app: home screen, seeds, scanning, signing, tools |
| `lib/sk` | Smartcard reader driver and SeedKeeper support |
| `lib/seedsigner` | SeedSigner 0.8.7's screens, ported to MicroPython (changes marked `rp2350`) |
| `lib/PIL`, `lib/compat` | Small stand-ins for Pillow and Python's standard library |
| `firmware/boards` | Board definitions. `CUSTOS_TOUCH_RP2350` is this device; the other is its shared base |
| `firmware/cmodules` | C modules: crypto, secp256k1, QR decoding, drawing |
| `board/main.py` | Start-up file for the board |
| `tests` | Tests for a PC and for the board ([how to run them](tests/README.md)) |
| `hardware` | Smartcard board and case |

## Licences

- **Firmware and software:** [MIT](LICENSE), except for the third-party parts and `lib/sk`, which is LGPL-2.1-or-later
  because it is ported from libccid and pysatochip. See [THIRD_PARTY.md](THIRD_PARTY.md).
- **Hardware** (`hardware/`): [CERN-OHL-S-2.0](hardware/LICENSE).

Built on the work of [SeedSigner](https://github.com/SeedSigner/seedsigner), Shieldsigner
([3rdIteration](https://github.com/3rdIteration/seedsigner)) and [Satochip](https://github.com/Toporin). This is an
independent project, not affiliated with SeedSigner, Satochip, Waveshare or Sparrow Wallet.
