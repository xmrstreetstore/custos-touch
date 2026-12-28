# `unicodedata` stand-in. SeedSigner only normalises BIP-39 mnemonics and
# passphrases; the board's keyboards and English wordlist are ASCII-only, for which
# NFC/NFKD normalisation is the identity. Refuse anything else rather than produce
# a wrong seed.


def normalize(form, s):
    for ch in s:
        if ord(ch) > 127:
            raise ValueError("unicodedata.normalize: non-ASCII text is not supported on this device")
    return s
