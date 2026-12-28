include("$(PORT_DIR)/boards/manifest.py")
freeze("modules")

# embit (Bitcoin library), frozen as bytecode. Excluded: liquid/, the ctypes and
# pure-Python secp256k1/ripemd160 fallbacks (the C modules replace them), and the
# uembit-backed wordlist shims.
_EMBIT_FILES = (
    "embit/base58.py",
    "embit/base.py",
    "embit/bech32.py",
    "embit/bip32.py",
    "embit/bip39.py",
    "embit/bip85.py",
    "embit/compact.py",
    "embit/descriptor/arguments.py",
    "embit/descriptor/base.py",
    "embit/descriptor/checksum.py",
    "embit/descriptor/descriptor.py",
    "embit/descriptor/errors.py",
    "embit/descriptor/__init__.py",
    "embit/descriptor/miniscript.py",
    "embit/descriptor/taptree.py",
    "embit/ec.py",
    "embit/finalizer.py",
    "embit/hashes.py",
    "embit/__init__.py",
    "embit/misc.py",
    "embit/networks.py",
    "embit/psbt.py",
    "embit/psbtview.py",
    "embit/script.py",
    "embit/slip39.py",
    "embit/transaction.py",
    "embit/util/__init__.py",
    "embit/util/secp256k1.py",
    "embit/wordlists/base.py",
    "embit/wordlists/bip39.py",
    "embit/wordlists/__init__.py",
    "embit/wordlists/slip39.py",
)
freeze("$(MPY_DIR)/../../lib", _EMBIT_FILES, opt=3)

# foundation-ur-py (BSD-2-Clause-Patent): UR / animated QR encode and decode
freeze("$(MPY_DIR)/../../lib", (
    "ur/__init__.py", "ur/bytewords.py", "ur/cbor_lite.py", "ur/constants.py",
    "ur/crc32.py", "ur/fountain_decoder.py", "ur/fountain_encoder.py",
    "ur/fountain_utils.py", "ur/random_sampler.py", "ur/ur.py", "ur/ur_decoder.py",
    "ur/ur_encoder.py", "ur/utils.py", "ur/xoshiro256.py",
), opt=3)

# --- SeedSigner UI port (rp2350) -------------------------------------------------
# SeedSigner 0.8.7 (MIT), patched for MicroPython; see lib/seedsigner/SOURCE.txt
package("seedsigner", base_path="$(MPY_DIR)/../../lib")
# Pillow stand-in (8-bit palette canvas) and SeedSigner's fonts/images, pre-rendered
package("PIL", base_path="$(MPY_DIR)/../../lib", opt=3)
package("ssfonts", base_path="$(MPY_DIR)/../../lib", opt=3)
package("seedsigner_img", base_path="$(MPY_DIR)/../../lib", opt=3)
# CPython stdlib stand-ins (dataclasses, typing, logging, threading, ...)
freeze("$(MPY_DIR)/../../lib/compat", opt=3)
# urtypes 1.0.1 (MIT): UR crypto-psbt / crypto-account / crypto-output types
package("urtypes", base_path="$(MPY_DIR)/../../lib", opt=3)
# OV5640 camera driver (from the earlier app) and the QR encoder
module("ov5640.py", base_path="$(MPY_DIR)/../../lib")
module("qr.py", base_path="$(MPY_DIR)/../../lib")
# Lean SeedSigner app (SeedSigner's screens + small flow code); see lib/ssapp/__init__.py
package("ssapp", base_path="$(MPY_DIR)/../../lib")
