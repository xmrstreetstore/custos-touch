# Third-party code

| Path | Source and version | Licence |
|---|---|---|
| `deps/micropython` (submodule) | [micropython](https://github.com/micropython/micropython) v1.29.0 | MIT, and others for its libraries |
| `deps/secp256k1` (submodule) | [libsecp256k1](https://github.com/bitcoin-core/secp256k1) v0.8.0 | MIT |
| `deps/quirc` | [quirc](https://github.com/dlbeer/quirc) 927d680, changed (see `SOURCE.txt`) | ISC |
| `deps/zbar` | [ZBar](https://github.com/mchehab/zbar) 0.23.93, QR reader only, changed (see `SOURCE.txt`) | LGPL-2.1 |
| `firmware/cmodules/bitcoin_crypto/crypto` | trezor-crypto files, as used in [f469-disco](https://github.com/diybitcoinhardware/f469-disco) | MIT / BSD-3-Clause (see the file headers) |
| `lib/embit` | [embit](https://github.com/diybitcoinhardware/embit) v0.8.2 | MIT |
| `lib/seedsigner` | [SeedSigner](https://github.com/SeedSigner/seedsigner) 0.8.7, ported | MIT |
| `lib/seedsigner_img` | Images from SeedSigner | MIT |
| `lib/ur` | [foundation-ur-py](https://github.com/Foundation-Devices/foundation-ur-py) a371f63 | BSD-2-Clause Plus Patent |
| `lib/urtypes` | urtypes 1.0.1 | MIT |
| `lib/ssfonts` | Open Sans, Inconsolata and Font Awesome 6 Free, pre-rendered from SeedSigner's copies | SIL OFL 1.1 ([text](LICENSES/ofl-1.1.txt)) |
| `lib/sk` | Our code, ported from [libccid](https://github.com/LudovicRousseau/CCID) 1.7.1 and [pysatochip](https://github.com/3rdIteration/pysatochip) 0.6a | LGPL-2.1-or-later ([text](LICENSES/lgpl-2.1.txt)) |
| `lib/ov5640.py` | Camera register values from [Waveshare's example](https://github.com/waveshareteam/RP2350-Touch-LCD-3.5) | Apache-2.0 ([text](LICENSES/apache-2.0.txt)) |
| `lib/qr.py` | Structure and tables follow [Nayuki's QR generator](https://github.com/nayuki/QR-Code-generator) | MIT |

The firmware image contains LGPL code. This repository has the complete source and build script, so you can change
those parts and build your own image.
