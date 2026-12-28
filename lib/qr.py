# QR encoder (ISO/IEC 18004): versions 1-40, EC levels L and M, numeric /
# alphanumeric / byte mode. Runs on both MicroPython and CPython (for tests).
# Structure and tables follow Project Nayuki's reference QR generator (MIT).

# Per EC level, indexed by version (index 0 unused)
_ECC_PER_BLOCK = {
    "L": (0, 7, 10, 15, 20, 26, 18, 20, 24, 30, 18, 20, 24, 26, 30, 22, 24, 28, 30, 28, 28,
          28, 28, 30, 30, 26, 28, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30),
    "M": (0, 10, 16, 26, 18, 24, 16, 18, 22, 22, 26, 30, 22, 22, 24, 24, 28, 28, 26, 26, 26,
          26, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28),
}
_NUM_BLOCKS = {
    "L": (0, 1, 1, 1, 1, 1, 2, 2, 2, 2, 4, 4, 4, 4, 4, 6, 6, 6, 6, 7, 8,
          8, 9, 9, 10, 12, 12, 12, 13, 14, 15, 16, 17, 18, 19, 19, 20, 21, 22, 24, 25),
    "M": (0, 1, 1, 1, 2, 2, 4, 4, 4, 5, 5, 5, 8, 9, 9, 10, 10, 11, 13, 14, 16,
          17, 17, 18, 20, 21, 23, 25, 26, 28, 29, 31, 33, 35, 37, 38, 40, 43, 45, 47, 49),
}
_ECL_BITS = {"L": 1, "M": 0}


def _raw_modules(ver):
    r = (16 * ver + 128) * ver + 64
    if ver >= 2:
        na = ver // 7 + 2
        r -= (25 * na - 10) * na - 55
        if ver >= 7:
            r -= 36
    return r


def _blocks(ver, ecl):
    """(EC codewords per block, data codewords of each block)."""
    ecc = _ECC_PER_BLOCK[ecl][ver]
    nb = _NUM_BLOCKS[ecl][ver]
    total = _raw_modules(ver) // 8
    short_len = total // nb
    n_short = nb - total % nb
    return ecc, tuple((short_len - ecc) + (0 if i < n_short else 1) for i in range(nb))


class _Cap:
    """_CAP[ecl][version] -> (EC codewords per block, data codewords per block)."""
    def __init__(self, ecl):
        self.ecl = ecl

    def __getitem__(self, ver):
        if not 1 <= ver <= 40:
            raise KeyError(ver)
        return _blocks(ver, self.ecl)

    def __iter__(self):
        return iter(range(1, 41))


_CAP = {"L": _Cap("L"), "M": _Cap("M")}


def _align_positions(ver):
    if ver == 1:
        return ()
    na = ver // 7 + 2
    size = ver * 4 + 17
    step = (ver * 8 + na * 3 + 5) // (na * 4 - 4) * 2
    res = [size - 7 - i * step for i in range(na - 1)] + [6]
    return tuple(reversed(res))


class _Bits:
    def __init__(self):
        self.b = []

    def add(self, val, n):
        for i in range(n - 1, -1, -1):
            self.b.append((val >> i) & 1)


_ALNUM = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ $%*+-./:"


def _is_alnum(s):
    for ch in s:
        if ch not in _ALNUM:
            return False
    return True


def _segment(data, version=1):
    """Return bit list for one segment: a str is encoded in numeric mode if all
    digits, alphanumeric if it only uses that charset (uppercase UR strings), else
    byte mode (UTF-8); bytes use byte mode."""
    cls = 0 if version < 10 else (1 if version < 27 else 2)
    bb = _Bits()
    if isinstance(data, str) and data and not data.isdigit() and not _is_alnum(data):
        data = data.encode()
    if isinstance(data, str) and not data.isdigit():
        bb.add(0b0010, 4)
        bb.add(len(data), (9, 11, 13)[cls])
        for i in range(0, len(data) - 1, 2):
            bb.add(_ALNUM.index(data[i]) * 45 + _ALNUM.index(data[i + 1]), 11)
        if len(data) % 2:
            bb.add(_ALNUM.index(data[-1]), 6)
    elif isinstance(data, str):
        bb.add(0b0001, 4)
        bb.add(len(data), (10, 12, 14)[cls])
        for i in range(0, len(data), 3):
            chunk = data[i:i + 3]
            bb.add(int(chunk), len(chunk) * 3 + 1)
    else:
        bb.add(0b0100, 4)
        bb.add(len(data), (8, 16, 16)[cls])
        for c in data:
            bb.add(c, 8)
    return bb.b


def encode_codewords(data, version, ecl="L"):
    """Data codewords (with terminator and padding) for the given version."""
    ndata = sum(_CAP[ecl][version][1])
    cap = ndata * 8
    bits = _segment(data, version)
    if len(bits) > cap:
        raise ValueError("data too long")
    bits += [0] * min(4, cap - len(bits))
    bits += [0] * (-len(bits) % 8)
    out = bytearray()
    for i in range(0, len(bits), 8):
        v = 0
        for b in bits[i:i + 8]:
            v = (v << 1) | b
        out.append(v)
    pad = 0xEC
    while len(out) < ndata:
        out.append(pad)
        pad ^= 0xEC ^ 0x11
    return out


# GF(256) with polynomial 0x11D: exp/log tables make multiplication a lookup.
_EXP = bytearray(512)
_LOG = bytearray(256)
_v = 1
for _i in range(255):
    _EXP[_i] = _v
    _LOG[_v] = _i
    _v <<= 1
    if _v & 0x100:
        _v ^= 0x11D
for _i in range(255, 512):
    _EXP[_i] = _EXP[_i - 255]


def _gf_mul(x, y):
    if x == 0 or y == 0:
        return 0
    return _EXP[_LOG[x] + _LOG[y]]


def _rs_divisor(degree):
    div = [0] * (degree - 1) + [1]
    root = 1
    for _ in range(degree):
        for j in range(degree):
            div[j] = _gf_mul(div[j], root)
            if j + 1 < degree:
                div[j] ^= div[j + 1]
        root = _gf_mul(root, 0x02)
    return div


_DIVISORS = {}


def rs_ec(data, degree):
    """Reed-Solomon error-correction codewords over GF(256)/0x11D."""
    div = _DIVISORS.get(degree)
    if div is None:
        div = _DIVISORS[degree] = _rs_divisor(degree)
    logdiv = [_LOG[c] if c else -1 for c in div]
    exp = _EXP
    log = _LOG
    res = bytearray(degree)
    for b in data:
        f = b ^ res[0]
        res[:-1] = res[1:]
        res[-1] = 0
        if f:
            lf = log[f]
            for i in range(degree):
                ld = logdiv[i]
                if ld >= 0:
                    res[i] ^= exp[ld + lf]
    return bytes(res)


def format_bits(ecl, mask):
    d = (_ECL_BITS[ecl] << 3) | mask
    r = d
    for _ in range(10):
        r = (r << 1) ^ ((r >> 9) * 0x537)
    return ((d << 10) | r) ^ 0x5412


def _interleave(data, ec_len, block_lens):
    """Split data into RS blocks, add EC to each, and interleave (ISO 18004 7.6)."""
    blocks, ecs, i = [], [], 0
    for n in block_lens:
        blk = data[i:i + n]
        i += n
        blocks.append(blk)
        ecs.append(rs_ec(blk, ec_len))
    out = bytearray()
    for k in range(max(block_lens)):
        for b in blocks:
            if k < len(b):
                out.append(b[k])
    for k in range(ec_len):
        for e in ecs:
            out.append(e[k])
    return out


_MASKS = (
    lambda x, y: (x + y) % 2 == 0,
    lambda x, y: y % 2 == 0,
    lambda x, y: x % 3 == 0,
    lambda x, y: (x + y) % 3 == 0,
    lambda x, y: (x // 3 + y // 2) % 2 == 0,
    lambda x, y: x * y % 2 + x * y % 3 == 0,
    lambda x, y: (x * y % 2 + x * y % 3) % 2 == 0,
    lambda x, y: ((x + y) % 2 + x * y % 3) % 2 == 0,
)


try:
    from gfx import qr_mask as _qr_mask, qr_penalty as _qr_penalty  # firmware C helpers
except ImportError:
    _qr_mask = _qr_penalty = None


class QR:
    """QR symbol. `modules[y][x]` is 1 for dark."""

    def __init__(self, data, version=None, ecl="L", mask=None):
        if version is None:
            for v in range(1, 41):
                try:
                    encode_codewords(data, v, ecl)
                    version = v
                    break
                except ValueError:
                    pass
            else:
                raise ValueError("data too long for supported versions")
        self.version = version
        self.size = n = version * 4 + 17
        self.ecl = ecl
        cw = _interleave(encode_codewords(data, version, ecl), *_CAP[ecl][version])
        # Flat n*n buffers; rows are memoryview slices (modules[y][x] still works)
        self._mod = bytearray(n * n)
        self._funcbuf = bytearray(n * n)
        mv, fv = memoryview(self._mod), memoryview(self._funcbuf)
        self.modules = [mv[y * n:(y + 1) * n] for y in range(n)]
        self._func = [fv[y * n:(y + 1) * n] for y in range(n)]
        self._draw_function_patterns()
        self._draw_codewords(cw)
        if mask is None:
            best = None
            for m in range(8):
                self._apply_mask(m)
                self._draw_format(m)
                p = self.penalty()
                if best is None or p < best[0]:
                    best = (p, m)
                self._apply_mask(m)  # XOR again to undo
            mask = best[1]
        self._apply_mask(mask)
        self._draw_format(mask)
        self.mask = mask
        self._func = None

    def _set(self, x, y, dark):
        self.modules[y][x] = 1 if dark else 0
        self._func[y][x] = 1

    def _draw_function_patterns(self):
        n = self.size
        for i in range(n):
            self._set(6, i, i % 2 == 0)
            self._set(i, 6, i % 2 == 0)
        for cx, cy in ((3, 3), (n - 4, 3), (3, n - 4)):
            for dy in range(-4, 5):
                for dx in range(-4, 5):
                    x, y = cx + dx, cy + dy
                    if 0 <= x < n and 0 <= y < n:
                        d = max(abs(dx), abs(dy))
                        self._set(x, y, d not in (2, 4))
        pos = _align_positions(self.version)
        for i in pos:
            for j in pos:
                if (i == 6 and j == 6) or (i == 6 and j == pos[-1]) or (i == pos[-1] and j == 6):
                    continue
                for dy in range(-2, 3):
                    for dx in range(-2, 3):
                        self._set(i + dx, j + dy, max(abs(dx), abs(dy)) != 1)
        self._draw_format(0)  # reserve format areas (overwritten later)
        if self.version >= 7:
            rem = self.version
            for _ in range(12):
                rem = (rem << 1) ^ ((rem >> 11) * 0x1F25)
            bits = (self.version << 12) | rem
            for i in range(18):
                bit = (bits >> i) & 1
                a, b = n - 11 + i % 3, i // 3
                self._set(a, b, bit)
                self._set(b, a, bit)

    def _draw_format(self, mask):
        n = self.size
        bits = format_bits(self.ecl, mask)
        g = lambda i: (bits >> i) & 1
        for i in range(6):
            self._set(8, i, g(i))
        self._set(8, 7, g(6))
        self._set(8, 8, g(7))
        self._set(7, 8, g(8))
        for i in range(9, 15):
            self._set(14 - i, 8, g(i))
        for i in range(8):
            self._set(n - 1 - i, 8, g(i))
        for i in range(8, 15):
            self._set(8, n - 15 + i, g(i))
        self._set(8, n - 8, 1)  # dark module

    def _draw_codewords(self, cw):
        n = self.size
        i = 0
        total = len(cw) * 8
        right = n - 1
        while right >= 1:
            if right == 6:
                right = 5
            upward = ((right + 1) & 2) == 0
            for vert in range(n):
                y = n - 1 - vert if upward else vert
                for j in range(2):
                    x = right - j
                    if not self._func[y][x] and i < total:
                        self.modules[y][x] = (cw[i >> 3] >> (7 - (i & 7))) & 1
                        i += 1
            right -= 2

    def _apply_mask(self, m):
        if _qr_mask is not None:
            _qr_mask(self._mod, self._funcbuf, self.size, m)
            return
        f = _MASKS[m]
        n = self.size
        for y in range(n):
            row, fr = self.modules[y], self._func[y]
            for x in range(n):
                if not fr[x] and f(x, y):
                    row[x] ^= 1

    def penalty(self):
        if _qr_penalty is not None:
            return _qr_penalty(self._mod, self.size)
        n = self.size
        mod = self.modules
        p = 0
        cols = [bytearray(mod[y][x] for y in range(n)) for x in range(n)]
        for line in list(mod) + cols:
            # Rule 1: runs of 5+ same colour
            run = 1
            for i in range(1, n):
                if line[i] == line[i - 1]:
                    run += 1
                else:
                    if run >= 5:
                        p += run - 2
                    run = 1
            if run >= 5:
                p += run - 2
            # Rule 3: finder-like 1:1:3:1:1 with 4 light modules on either side
            s = bytes(line)
            for pat in (b"\x01\x00\x01\x01\x01\x00\x01\x00\x00\x00\x00",
                        b"\x00\x00\x00\x00\x01\x00\x01\x01\x01\x00\x01"):
                k = s.find(pat)
                while k >= 0:
                    p += 40
                    k = s.find(pat, k + 1)
        # Rule 2: 2x2 blocks
        for y in range(n - 1):
            a, b = mod[y], mod[y + 1]
            for x in range(n - 1):
                c = a[x]
                if c == a[x + 1] == b[x] == b[x + 1]:
                    p += 3
        # Rule 4: dark/light balance
        dark = sum(sum(r) for r in mod)
        k = (abs(dark * 20 - n * n * 10) + n * n - 1) // (n * n) - 1
        p += k * 10
        return p
