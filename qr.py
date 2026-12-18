"""A minimal QR code encoder, written by hand -- zero dependencies.

Scope is deliberately narrow, because the only payloads the directory needs
are the BTC and XMR donation addresses:

- byte mode only, QR versions 1-6, error correction level L
- output is a self-contained inline <svg> (no image library, no files)

Standards bits implemented: mode/length indicators, pad bytes 0xEC 0x11,
Reed-Solomon EC over GF(256) with the generator polynomial computed at
runtime, block interleaving (version 6 uses two blocks), the full module
matrix (finders, separators, timing, alignment, dark module), both format
info copies with BCH masking, all 8 mask patterns scored with the four
penalty rules from ISO/IEC 18004, and the zigzag data placement.
"""

import urllib.parse

# version -> (total data codewords, ec codewords per block, block count)
# error correction level L
CAPACITY = {
    1: (19, 7, 1),
    2: (34, 10, 1),
    3: (55, 15, 1),
    4: (80, 20, 1),
    5: (108, 26, 1),
    6: (136, 18, 2),
}

LEVEL_L_BITS = 0b01

# ---------------------------------------------------------------- GF(256)

_EXP = [0] * 512
_LOG = [0] * 256
_x = 1
for _i in range(255):
    _EXP[_i] = _x
    _LOG[_x] = _i
    _x <<= 1
    if _x & 0x100:
        _x ^= 0x11D
for _i in range(255, 512):
    _EXP[_i] = _EXP[_i - 255]


def _gmul(a, b):
    if a == 0 or b == 0:
        return 0
    return _EXP[_LOG[a] + _LOG[b]]


def _rs_generator(degree):
    """Generator polynomial g(x) = prod (x - alpha^i), coefficients by power."""
    g = [1]
    for i in range(degree):
        ng = [0] * (len(g) + 1)
        for j, c in enumerate(g):
            ng[j] ^= _gmul(c, _EXP[i])
            ng[j + 1] ^= c
        g = ng
    return g


def _rs_encode(data, degree):
    """Reed-Solomon remainder of `data` divided by the degree-`degree` generator."""
    gen = _rs_generator(degree)[::-1]  # highest power first
    rem = [0] * degree
    for byte in data:
        factor = byte ^ rem[0]
        rem = rem[1:] + [0]
        for j in range(degree):
            rem[j] ^= _gmul(gen[j + 1], factor)
    return rem


# ---------------------------------------------------------------- payload

def _bits_into_codewords(data, capacity_codewords):
    bits = []

    def put(val, n):
        for i in range(n - 1, -1, -1):
            bits.append((val >> i) & 1)

    put(0b0100, 4)            # byte mode
    put(len(data), 8)         # character count (versions 1-9)
    for b in data:
        put(b, 8)
    bits += [0] * min(4, capacity_codewords * 8 - len(bits))  # terminator
    while len(bits) % 8:
        bits.append(0)        # pad to a byte boundary
    while len(bits) // 8 < capacity_codewords:
        put((0xEC, 0x11)[(len(bits) // 8) % 2], 8)
    out = []
    for i in range(0, len(bits), 8):
        v = 0
        for b in bits[i:i + 8]:
            v = (v << 1) | b
        out.append(v)
    return out


def _encode_payload(data, version):
    data_words, ec_per_block, blocks = CAPACITY[version]
    codewords = _bits_into_codewords(data, data_words)
    per_block = data_words // blocks
    chunks = [codewords[i * per_block:(i + 1) * per_block] for i in range(blocks)]
    ecs = [_rs_encode(chunk, ec_per_block) for chunk in chunks]
    if blocks == 1:
        return chunks[0] + ecs[0]
    # interleave data codewords across blocks, then the ec codewords
    out = []
    for i in range(per_block):
        for ch in chunks:
            out.append(ch[i])
    for i in range(ec_per_block):
        for ec in ecs:
            out.append(ec[i])
    return out


def pick_version(nbytes):
    """Smallest version whose data capacity fits `nbytes` bytes of payload."""
    for version, (data_words, _, _) in CAPACITY.items():
        # 4 bits mode + 8 bits count + payload + 4 bits terminator, rounded up
        need = (4 + 8 + 8 * nbytes + 4 + 7) // 8
        if need <= data_words:
            return version
    raise ValueError("payload too long for versions 1-6 (max 134 bytes)")


# ---------------------------------------------------------------- matrix

def _format_bits(mask):
    """15 format-info bits (MSB first): level L + mask, BCH-coded, mask 0x5412."""
    data = (LEVEL_L_BITS << 3) | mask
    rem = data
    for _ in range(10):
        rem <<= 1
        if rem & 0x400:
            rem ^= 0x537
    value = ((data << 10) | rem) ^ 0x5412
    return [(value >> (14 - i)) & 1 for i in range(15)]


def _mask_fn(k, r, c):
    if k == 0:
        return (r + c) % 2 == 0
    if k == 1:
        return r % 2 == 0
    if k == 2:
        return c % 3 == 0
    if k == 3:
        return (r + c) % 3 == 0
    if k == 4:
        return (r // 2 + c // 3) % 2 == 0
    if k == 5:
        return (r * c) % 2 + (r * c) % 3 == 0
    if k == 6:
        return ((r * c) % 2 + (r * c) % 3) % 2 == 0
    return ((r + c) % 2 + (r * c) % 3) % 2 == 0


def _build(version, mask, codewords):
    """Module matrix for one mask: 1 dark, 0 light."""
    size = 17 + 4 * version
    m = [[None] * size for _ in range(size)]
    reserved = [[False] * size for _ in range(size)]

    def set_fn(r, c, v):
        m[r][c] = v
        reserved[r][c] = True

    def finder(r0, c0):
        for r in range(-1, 8):
            for c in range(-1, 8):
                rr, cc = r0 + r, c0 + c
                if 0 <= rr < size and 0 <= cc < size:
                    dark = (0 <= r <= 6 and 0 <= c <= 6
                            and (r in (0, 6) or c in (0, 6)
                                 or (2 <= r <= 4 and 2 <= c <= 4)))
                    set_fn(rr, cc, 1 if dark else 0)

    finder(0, 0)
    finder(0, size - 7)
    finder(size - 7, 0)

    for i in range(8, size - 8):
        v = 1 if i % 2 == 0 else 0
        if m[6][i] is None:
            set_fn(6, i, v)
        if m[i][6] is None:
            set_fn(i, 6, v)

    if version >= 2:
        centers = [6, 4 * version + 10]
        for r in centers:
            for c in centers:
                if ((r <= 8 and c <= 8) or (r <= 8 and c >= size - 9)
                        or (r >= size - 9 and c <= 8)):
                    continue  # would overlap the finder patterns
                for dr in range(-2, 3):
                    for dc in range(-2, 3):
                        dark = 1 if (dr in (-2, 2) or dc in (-2, 2)
                                     or (dr == 0 and dc == 0)) else 0
                        set_fn(r + dr, c + dc, dark)

    set_fn(4 * version + 9, 8, 1)  # the always-dark module

    fmt = _format_bits(mask)
    copy1 = [(8, 0), (8, 1), (8, 2), (8, 3), (8, 4), (8, 5), (8, 7), (8, 8),
             (7, 8), (5, 8), (4, 8), (3, 8), (2, 8), (1, 8), (0, 8)]
    copy2 = [(size - 1, 8), (size - 2, 8), (size - 3, 8), (size - 4, 8),
             (size - 5, 8), (size - 6, 8), (size - 7, 8), (8, size - 8),
             (8, size - 7), (8, size - 6), (8, size - 5), (8, size - 4),
             (8, size - 3), (8, size - 2), (8, size - 1)]
    for idx, (r, c) in enumerate(copy1):
        set_fn(r, c, fmt[idx])
    for idx, (r, c) in enumerate(copy2):
        set_fn(r, c, fmt[idx])

    bitlist = []
    for cw in codewords:
        for i in range(7, -1, -1):
            bitlist.append((cw >> i) & 1)

    idx = 0
    col = size - 1
    upward = True
    while col > 0:
        if col == 6:
            col -= 1  # the timing column carries no data
        rows = range(size - 1, -1, -1) if upward else range(size)
        for r in rows:
            for c in (col, col - 1):
                if reserved[r][c]:
                    continue
                bit = bitlist[idx] if idx < len(bitlist) else 0
                idx += 1
                if _mask_fn(mask, r, c):
                    bit ^= 1
                m[r][c] = bit
        upward = not upward
        col -= 2
    return m


def _penalty(m):
    size = len(m)
    score = 0
    for rows in (m, list(zip(*m))):
        for row in rows:
            run = 1
            for i in range(1, size):
                if row[i] == row[i - 1]:
                    run += 1
                else:
                    if run >= 5:
                        score += 3 + run - 5
                    run = 1
            if run >= 5:
                score += 3 + run - 5
    for r in range(size - 1):
        for c in range(size - 1):
            v = m[r][c]
            if m[r][c + 1] == v and m[r + 1][c] == v and m[r + 1][c + 1] == v:
                score += 3
    pat1 = [1, 0, 1, 1, 1, 0, 1, 0, 0, 0, 0]
    pat2 = [0, 0, 0, 0, 1, 0, 1, 1, 1, 0, 1]
    for row in m:
        for i in range(size - 10):
            w = row[i:i + 11]
            if w == pat1 or w == pat2:
                score += 40
    for col in zip(*m):
        col = list(col)
        for i in range(size - 10):
            w = col[i:i + 11]
            if w == pat1 or w == pat2:
                score += 40
    dark = sum(sum(row) for row in m)
    score += abs(dark * 100 // (size * size) - 50) // 5 * 10
    return score


def encode(data):
    """bytes -> module matrix (list of rows of 0/1)."""
    if isinstance(data, str):
        data = data.encode("utf-8")
    version = pick_version(len(data))
    codewords = _encode_payload(data, version)
    best, best_score = None, None
    for mask in range(8):
        m = _build(version, mask, codewords)
        score = _penalty(m)
        if best_score is None or score < best_score:
            best, best_score = m, score
    return best


# ---------------------------------------------------------------- svg

def svg(matrix, quiet=4, fg="#16211c", bg="#eef3f0"):
    """Matrix -> inline <svg> string (scannable dark-on-light, 4-module quiet zone)."""
    size = len(matrix)
    dim = size + 2 * quiet
    d = []
    for r, row in enumerate(matrix):
        c = 0
        while c < size:
            if row[c] == 1:
                start = c
                while c < size and row[c] == 1:
                    c += 1
                d.append("M%d %dh%dv1h-%dz"
                         % (quiet + start, quiet + r, c - start, c - start))
            else:
                c += 1
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %d %d" '
            'width="%d" height="%d" role="img" aria-label="QR code" '
            'shape-rendering="crispEdges">'
            '<rect width="%d" height="%d" fill="%s"/>'
            '<path d="%s" fill="%s"/></svg>'
            % (dim, dim, dim, dim, dim, dim, bg, "".join(d), fg))


def qr_svg(text):
    return svg(encode(text))
