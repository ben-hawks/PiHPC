"""Minimal QR Code encoder (byte mode) with SVG output.

Used to show otpauth:// enrollment URIs without any external library or
network access. Follows ISO/IEC 18004 (structure after Project Nayuki's
reference implementation, MIT licence). Supports versions 1-40, all four
error-correction levels, byte mode only.
"""

ECL_FORMAT_BITS = {"L": 1, "M": 0, "Q": 3, "H": 2}
ECL_INDEX = {"L": 0, "M": 1, "Q": 2, "H": 3}

ECC_CODEWORDS_PER_BLOCK = (
    (-1, 7, 10, 15, 20, 26, 18, 20, 24, 30, 18, 20, 24, 26, 30, 22, 24, 28, 30, 28, 28, 28, 28, 30, 30, 26, 28, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30),
    (-1, 10, 16, 26, 18, 24, 16, 18, 22, 22, 26, 30, 22, 22, 24, 24, 28, 28, 26, 26, 26, 26, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28),
    (-1, 13, 22, 18, 26, 18, 24, 18, 22, 20, 24, 28, 26, 24, 20, 30, 24, 28, 28, 26, 30, 28, 30, 30, 30, 30, 28, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30),
    (-1, 17, 28, 22, 16, 22, 28, 26, 26, 24, 28, 24, 28, 22, 24, 24, 30, 28, 28, 26, 28, 30, 24, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30),
)
NUM_ERROR_CORRECTION_BLOCKS = (
    (-1, 1, 1, 1, 1, 1, 2, 2, 2, 2, 4, 4, 4, 4, 4, 6, 6, 6, 6, 7, 8, 8, 9, 9, 10, 12, 12, 12, 13, 14, 15, 16, 17, 18, 19, 19, 20, 21, 22, 24, 25),
    (-1, 1, 1, 1, 2, 2, 4, 4, 4, 5, 5, 5, 8, 9, 9, 10, 10, 11, 13, 14, 16, 17, 17, 18, 20, 21, 23, 25, 26, 28, 29, 31, 33, 35, 37, 38, 40, 43, 45, 47, 49),
    (-1, 1, 1, 2, 2, 4, 4, 6, 6, 8, 8, 8, 10, 12, 16, 12, 17, 16, 18, 21, 20, 23, 23, 25, 27, 29, 34, 34, 35, 38, 40, 43, 45, 48, 51, 53, 56, 59, 62, 65, 68),
    (-1, 1, 1, 2, 4, 4, 4, 5, 6, 8, 8, 11, 11, 16, 16, 18, 16, 19, 21, 25, 25, 25, 34, 30, 32, 35, 37, 40, 42, 45, 48, 51, 54, 57, 60, 63, 66, 70, 74, 77, 81),
)


def _raw_data_modules(ver):
    result = (16 * ver + 128) * ver + 64
    if ver >= 2:
        numalign = ver // 7 + 2
        result -= (25 * numalign - 10) * numalign - 55
        if ver >= 7:
            result -= 36
    return result


def _data_codewords(ver, ecl):
    e = ECL_INDEX[ecl]
    return _raw_data_modules(ver) // 8 - ECC_CODEWORDS_PER_BLOCK[e][ver] * NUM_ERROR_CORRECTION_BLOCKS[e][ver]


def _gf_mul(x, y):
    z = 0
    for i in reversed(range(8)):
        z = (z << 1) ^ ((z >> 7) * 0x11D)
        z ^= ((y >> i) & 1) * x
    return z & 0xFF


def _rs_divisor(degree):
    result = [0] * (degree - 1) + [1]
    root = 1
    for _ in range(degree):
        for j in range(degree):
            result[j] = _gf_mul(result[j], root)
            if j + 1 < degree:
                result[j] ^= result[j + 1]
        root = _gf_mul(root, 0x02)
    return result


def _rs_remainder(data, divisor):
    result = [0] * len(divisor)
    for b in data:
        factor = b ^ result.pop(0)
        result.append(0)
        for i, coef in enumerate(divisor):
            result[i] ^= _gf_mul(coef, factor)
    return result


def _alignment_positions(ver, size):
    if ver == 1:
        return []
    numalign = ver // 7 + 2
    step = (ver * 8 + numalign * 3 + 5) // (numalign * 4 - 4) * 2
    result = [size - 7 - i * step for i in range(numalign - 1)] + [6]
    return list(reversed(result))


class QrCode:
    def __init__(self, data, ecl="M"):
        if isinstance(data, str):
            data = data.encode("utf-8")
        self.ecl = ecl
        for ver in range(1, 41):
            ccbits = 8 if ver <= 9 else 16
            if 4 + ccbits + 8 * len(data) <= _data_codewords(ver, ecl) * 8:
                break
        else:
            raise ValueError("data too long for a QR code")
        self.version = ver
        self.size = ver * 4 + 17
        bits = []

        def append(val, n):
            for i in reversed(range(n)):
                bits.append((val >> i) & 1)

        append(0x4, 4)
        append(len(data), ccbits)
        for b in data:
            append(b, 8)
        cap = _data_codewords(ver, ecl) * 8
        append(0, min(4, cap - len(bits)))
        append(0, -len(bits) % 8)
        pad = 0xEC
        while len(bits) < cap:
            append(pad, 8)
            pad ^= 0xEC ^ 0x11
        codewords = [int("".join(map(str, bits[i:i + 8])), 2) for i in range(0, len(bits), 8)]

        size = self.size
        self.modules = [[False] * size for _ in range(size)]
        self.isfunc = [[False] * size for _ in range(size)]
        self._draw_function_patterns()
        allcw = self._add_ecc_and_interleave(codewords)
        self._draw_codewords(allcw)
        best, best_pen = 0, None
        for mask in range(8):
            self._apply_mask(mask)
            self._draw_format_bits(mask)
            pen = self._penalty()
            if best_pen is None or pen < best_pen:
                best, best_pen = mask, pen
            self._apply_mask(mask)  # undo (XOR)
        self._apply_mask(best)
        self._draw_format_bits(best)
        self.mask = best

    # -- drawing ---------------------------------------------------------
    def _set_func(self, x, y, dark):
        self.modules[y][x] = dark
        self.isfunc[y][x] = True

    def _draw_function_patterns(self):
        size = self.size
        for i in range(size):
            self._set_func(6, i, i % 2 == 0)
            self._set_func(i, 6, i % 2 == 0)
        for cx, cy in ((3, 3), (size - 4, 3), (3, size - 4)):
            for dy in range(-4, 5):
                for dx in range(-4, 5):
                    xx, yy = cx + dx, cy + dy
                    if 0 <= xx < size and 0 <= yy < size:
                        self._set_func(xx, yy, max(abs(dx), abs(dy)) not in (2, 4))
        pos = _alignment_positions(self.version, size)
        n = len(pos)
        for i in range(n):
            for j in range(n):
                if (i == 0 and j == 0) or (i == 0 and j == n - 1) or (i == n - 1 and j == 0):
                    continue
                for dy in range(-2, 3):
                    for dx in range(-2, 3):
                        self._set_func(pos[i] + dx, pos[j] + dy, max(abs(dx), abs(dy)) != 1)
        self._draw_format_bits(0)
        self._draw_version()

    def _draw_format_bits(self, mask):
        data = ECL_FORMAT_BITS[self.ecl] << 3 | mask
        rem = data
        for _ in range(10):
            rem = (rem << 1) ^ ((rem >> 9) * 0x537)
        bits = (data << 10 | rem) ^ 0x5412
        bit = lambda i: ((bits >> i) & 1) != 0
        size = self.size
        for i in range(0, 6):
            self._set_func(8, i, bit(i))
        self._set_func(8, 7, bit(6))
        self._set_func(8, 8, bit(7))
        self._set_func(7, 8, bit(8))
        for i in range(9, 15):
            self._set_func(14 - i, 8, bit(i))
        for i in range(0, 8):
            self._set_func(size - 1 - i, 8, bit(i))
        for i in range(8, 15):
            self._set_func(8, size - 15 + i, bit(i))
        self._set_func(8, size - 8, True)

    def _draw_version(self):
        if self.version < 7:
            return
        rem = self.version
        for _ in range(12):
            rem = (rem << 1) ^ ((rem >> 11) * 0x1F25)
        bits = self.version << 12 | rem
        for i in range(18):
            dark = ((bits >> i) & 1) != 0
            a = self.size - 11 + i % 3
            b = i // 3
            self._set_func(a, b, dark)
            self._set_func(b, a, dark)

    def _add_ecc_and_interleave(self, data):
        ver, e = self.version, ECL_INDEX[self.ecl]
        numblocks = NUM_ERROR_CORRECTION_BLOCKS[e][ver]
        blockecclen = ECC_CODEWORDS_PER_BLOCK[e][ver]
        rawcodewords = _raw_data_modules(ver) // 8
        numshort = numblocks - rawcodewords % numblocks
        shortlen = rawcodewords // numblocks
        divisor = _rs_divisor(blockecclen)
        blocks = []
        k = 0
        for i in range(numblocks):
            dat = data[k:k + shortlen - blockecclen + (0 if i < numshort else 1)]
            k += len(dat)
            ecc = _rs_remainder(dat, divisor)
            if i < numshort:
                dat = dat + [0]
            blocks.append(dat + ecc)
        result = []
        for i in range(len(blocks[0])):
            for j, blk in enumerate(blocks):
                if i != shortlen - blockecclen or j >= numshort:
                    result.append(blk[i])
        return result

    def _draw_codewords(self, data):
        size = self.size
        i = 0
        right = size - 1
        total = len(data) * 8
        while right >= 1:
            if right == 6:
                right = 5
            for vert in range(size):
                for j in range(2):
                    x = right - j
                    upward = ((right + 1) & 2) == 0
                    y = size - 1 - vert if upward else vert
                    if not self.isfunc[y][x] and i < total:
                        self.modules[y][x] = ((data[i >> 3] >> (7 - (i & 7))) & 1) != 0
                        i += 1
            right -= 2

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

    def _apply_mask(self, mask):
        fn = self._MASKS[mask]
        for y in range(self.size):
            row, frow = self.modules[y], self.isfunc[y]
            for x in range(self.size):
                if not frow[x] and fn(x, y):
                    row[x] = not row[x]

    def _penalty(self):
        """Simplified penalty (rules 1, 2 and 4). Any mask yields a valid
        symbol; the penalty only improves scan robustness."""
        size, mods = self.size, self.modules
        pen = 0
        for lines in (mods, list(zip(*mods))):
            for line in lines:
                run, prev = 0, None
                for v in line:
                    if v == prev:
                        run += 1
                    else:
                        if run >= 5:
                            pen += run - 2
                        run, prev = 1, v
                if run >= 5:
                    pen += run - 2
        for y in range(size - 1):
            for x in range(size - 1):
                c = mods[y][x]
                if c == mods[y][x + 1] == mods[y + 1][x] == mods[y + 1][x + 1]:
                    pen += 3
        dark = sum(sum(1 for v in row if v) for row in mods)
        total = size * size
        k = (abs(dark * 20 - total * 10) + total - 1) // total - 1
        pen += max(0, k) * 10
        return pen

    def to_svg(self, border=4, css_class="qr"):
        dim = self.size + border * 2
        parts = []
        for y in range(self.size):
            for x in range(self.size):
                if self.modules[y][x]:
                    parts.append("M%d %dh1v1h-1z" % (x + border, y + border))
        return ('<svg xmlns="http://www.w3.org/2000/svg" class="%s" viewBox="0 0 %d %d" '
                'shape-rendering="crispEdges" role="img" aria-label="QR code">'
                '<rect width="100%%" height="100%%" fill="#fff"/>'
                '<path d="%s" fill="#000"/></svg>') % (css_class, dim, dim, "".join(parts))


def svg(data, ecl="M"):
    return QrCode(data, ecl).to_svg()
