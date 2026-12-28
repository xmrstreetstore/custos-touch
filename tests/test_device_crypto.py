# On-device crypto test vectors. Run: MPY_TIMEOUT=120 python3 tools/mpy.py run tests/test_device_crypto.py
import time
import hashlib, hmac, secp256k1
from binascii import hexlify, unhexlify

passed = 0


def check(name, got, want):
    global passed
    if isinstance(got, (bytes, bytearray)):
        got = hexlify(got).decode()
    if got != want:
        raise AssertionError("%s: got %s want %s" % (name, got, want))
    passed += 1


# FIPS 180 "abc"
check("sha256", hashlib.sha256(b"abc").digest(),
      "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad")
check("sha512", hashlib.sha512(b"abc").digest(),
      "ddaf35a193617abacc417349ae20413112e6fa4e89a97ea20a9eeee64b55d39a"
      "2192992a274fc1a836ba3c23a3feebbd454d4423643ce80e2a9ac94fa54ca49f")
check("ripemd160", hashlib.new("ripemd160", b"abc").digest(),
      "8eb208f7e05d987a9b044a8e98c6b087f15a0bfc")
h = hashlib.sha256(b"ab")
h.update(b"c")
check("sha256 repeat digest", h.digest(), hexlify(h.digest()).decode())

# RFC 4231 test case 2
check("hmac-sha256", hmac.new(b"Jefe", b"what do ya want for nothing?", digestmod="sha256").digest(),
      "5bdcc146bf60754e6a042426089575c75a003f089d2739839dec58b964ec3843")
check("hmac-sha512", hmac.new(b"Jefe", b"what do ya want for nothing?", digestmod="sha512").digest(),
      "164b7a7bfcf819e2e395fbe73b56e0a387bd64222e831fd610270cd7ea250554"
      "9758bf75c05a994a6d034f65f8f0e6fdcaeab1a34d4a6b4b636e070a38bce737")

# BIP39 vector (passphrase TREZOR)
from embit import bip39, bip32, script
from embit.networks import NETWORKS
t = time.ticks_ms()
seed = bip39.mnemonic_to_seed("abandon " * 11 + "about", "TREZOR")
pbkdf2_ms = time.ticks_diff(time.ticks_ms(), t)
check("bip39 seed", seed,
      "c55257c360c07c72029aebc1b53c05ed0362ada38ead3e3e9efa3708e5349553"
      "1f09a6987599d18264c1e1c92f2cf141630c7a3c4ab7c81b2f001698e7463b04")

# BIP32 test vector 1
root = bip32.HDKey.from_seed(unhexlify("000102030405060708090a0b0c0d0e0f"))
check("bip32 m xpub", root.to_public().to_base58(),
      "xpub661MyMwAqRbcFtXgS5sYJABqqG9YLmC4Q1Rdap9gSE8NqtwybGhePY2gZ29ESFjqJoCu1Rupje8YtGqsefD265TMg7usUDFdp6W1EGMcet8")
check("bip32 m/0h xpub", root.derive("m/0h").to_public().to_base58(),
      "xpub68Gmy5EdvgibQVfPdqkBBCHxA5htiqg55crXYuXoQRKfDBFA1WEjWgP6LHhwBZeNK1VTsfTFUHCdrfp1bgwQ9xv5ski8PX9rL2dZXvgGDnw")

# BIP84 vector: "abandon ... about", no passphrase
t = time.ticks_ms()
root = bip32.HDKey.from_seed(bip39.mnemonic_to_seed("abandon " * 11 + "about"))
check("fingerprint", root.my_fingerprint, "73c5da0a")
acct = root.derive("m/84h/0h/0h")
check("bip84 zpub", acct.to_public().to_base58(version=NETWORKS["main"]["zpub"]),
      "zpub6rFR7y4Q2AijBEqTUquhVz398htDFrtymD9xYYfG1m4wAcvPhXNfE3EfH1r1ADqtfSdVCToUG868RvUUkgDKf31mGDtKsAYz2oz2AGutZYs")
addr = script.p2wpkh(acct.derive("m/0/0")).address(NETWORKS["main"])
check("bip84 address 0", addr, "bc1qcr8te4kr609gcawutmrza0j4xv80jy8z306fyu")
wallet_ms = time.ticks_diff(time.ticks_ms(), t)

# BIP340 test vector 0
sig = secp256k1.schnorrsig_sign(bytes(32), unhexlify("00" * 31 + "03"), None, bytes(32))
check("bip340 sig", sig,
      "e907831f80848d1069a5371b402410364bdf1c5f8307b0084c55f1ce2dca8215"
      "25f66a4a85ea8b71e482a74f382d2ce5ebeee8fdb2172f477df4900d310536c0")
pub = secp256k1.ec_pubkey_create(unhexlify("00" * 31 + "03"))
xonly, _ = secp256k1.xonly_pubkey_from_pubkey(pub)
check("bip340 verify", secp256k1.schnorrsig_verify(sig, bytes(32), xonly), True)

# ECDSA round trip through embit
from embit.ec import PrivateKey
pk = PrivateKey(unhexlify("11" * 32))
msg = hashlib.sha256(b"test").digest()
t = time.ticks_ms()
s = pk.sign(msg)
sign_ms = time.ticks_diff(time.ticks_ms(), t)
check("ecdsa verify", pk.get_public_key().verify(s, msg), True)
check("ecdsa reject", pk.get_public_key().verify(s, bytes(32)), False)

# Bad input raises instead of crashing
try:
    secp256k1.ec_pubkey_parse(b"\x02" + b"\xff" * 32)
    raise AssertionError("invalid point accepted")
except ValueError:
    passed += 1

print("ALL %d CHECKS PASS | pbkdf2 %d ms, seed->address %d ms, ecdsa sign %d ms" % (passed, pbkdf2_ms, wallet_ms, sign_ms))
