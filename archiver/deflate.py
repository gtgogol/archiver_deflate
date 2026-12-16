"""DEFLATE RFC 1951: блоки stored / fixed / dynamic."""

from __future__ import annotations

import struct
from collections import Counter

from archiver.bitio import BitIOError, BitReader, BitWriter
from archiver.huffman import canonical_codes, lengths_from_frequencies
from archiver.lz77 import encode_tokens

# RFC 1951 §3.2.5 — base + extra bits (не копировать таблицы в комментарии)
_LENGTH_BASE = [
    3,
    4,
    5,
    6,
    7,
    8,
    9,
    10,
    11,
    13,
    15,
    17,
    19,
    23,
    27,
    31,
    35,
    43,
    51,
    59,
    67,
    83,
    99,
    115,
    131,
    163,
    195,
    227,
    258,
]
_LENGTH_EXTRA = [
    0,
    0,
    0,
    0,
    0,
    0,
    0,
    0,
    1,
    1,
    1,
    1,
    2,
    2,
    2,
    2,
    3,
    3,
    3,
    3,
    4,
    4,
    4,
    4,
    5,
    5,
    5,
    5,
    0,
]
_DIST_BASE = [
    1,
    2,
    3,
    4,
    5,
    7,
    9,
    13,
    17,
    25,
    33,
    49,
    65,
    97,
    129,
    193,
    257,
    385,
    513,
    769,
    1025,
    1537,
    2049,
    3073,
    4097,
    6145,
    8193,
    12289,
    16385,
    24577,
]
_DIST_EXTRA = [
    0,
    0,
    0,
    0,
    1,
    1,
    2,
    2,
    3,
    3,
    4,
    4,
    5,
    5,
    6,
    6,
    7,
    7,
    8,
    8,
    9,
    9,
    10,
    10,
    11,
    11,
    12,
    12,
    13,
    13,
]
_CODE_LENGTH_ORDER = [16, 17, 18, 0, 8, 7, 9, 6, 10, 5, 11, 4, 12, 3, 13, 2, 14, 1, 15]


class DeflateError(Exception):
    """Битый поток DEFLATE (код CLI 3)."""


def _length_code(length: int) -> tuple[int, int, int]:
    for code, (base, extra) in enumerate(zip(_LENGTH_BASE, _LENGTH_EXTRA, strict=True)):
        if length <= base + ((1 << extra) - 1 if extra else 0) and length >= base:
            return 257 + code, extra, length - base
    raise DeflateError(f"недопустимая длина: {length}")


def _dist_code(dist: int) -> tuple[int, int, int]:
    for code, (base, extra) in enumerate(zip(_DIST_BASE, _DIST_EXTRA, strict=True)):
        span = (1 << extra) - 1 if extra else 0
        if base <= dist <= base + span:
            return code, extra, dist - base
    raise DeflateError(f"недопустимая дистанция: {dist}")


def write_stored_block(w: BitWriter, data: bytes, *, bfinal: bool) -> None:
    """Stored-блок §3.2.4: BFINAL/BTYPE, align, LEN/NLEN, данные."""
    w.write_bit(1 if bfinal else 0)
    w.write_uint(0, 2)  # BTYPE=00
    w.align()
    ln = len(data)
    if ln > 65535:
        raise DeflateError("stored-блок длиннее 65535")
    w.write_bytes(struct.pack("<HH", ln, ln ^ 0xFFFF))
    w.write_bytes(data)


def compress_stored(data: bytes) -> bytes:
    w = BitWriter()
    if not data:
        write_stored_block(w, b"", bfinal=True)
        return w.getvalue()
    offset = 0
    while offset < len(data):
        chunk = data[offset : offset + 65535]
        offset += len(chunk)
        write_stored_block(w, chunk, bfinal=(offset >= len(data)))
    return w.getvalue()


def _fixed_litlen_lengths() -> dict[int, int]:
    lengths = {}
    for i in range(144):
        lengths[i] = 8
    for i in range(144, 256):
        lengths[i] = 9
    for i in range(256, 280):
        lengths[i] = 7
    for i in range(280, 288):
        lengths[i] = 8
    return lengths


def _fixed_dist_lengths() -> dict[int, int]:
    return {i: 5 for i in range(32)}


def _lz77_tokens(data: bytes) -> list[tuple]:
    """Список ('lit', b) | ('match', dist, length)."""
    return encode_tokens(data)


def _write_literal_or_match(
    w: BitWriter,
    lit_codes: dict[int, int],
    lit_lengths: dict[int, int],
    dist_codes: dict[int, int],
    dist_lengths: dict[int, int],
    tokens: list[tuple],
) -> None:
    for tok in tokens:
        if tok[0] == "lit":
            sym = tok[1]
            w.write_code(lit_codes[sym], lit_lengths[sym])
        else:
            _dist, length = tok[1], tok[2]
            lcode, lextra, lval = _length_code(length)
            w.write_code(lit_codes[lcode], lit_lengths[lcode])
            if lextra:
                w.write_uint(lval, lextra)
            dcode, dextra, dval = _dist_code(_dist)
            w.write_code(dist_codes[dcode], dist_lengths[dcode])
            if dextra:
                w.write_uint(dval, dextra)
    w.write_code(lit_codes[256], lit_lengths[256])


def write_fixed_block(w: BitWriter, data: bytes, *, bfinal: bool) -> None:
    """Fixed Huffman-блок §3.2.6."""
    w.write_bit(1 if bfinal else 0)
    w.write_uint(1, 2)  # BTYPE=01
    lit_lengths = _fixed_litlen_lengths()
    dist_lengths = _fixed_dist_lengths()
    lit_codes = canonical_codes(lit_lengths)
    dist_codes = canonical_codes(dist_lengths)
    tokens = _lz77_tokens(data)
    _write_literal_or_match(w, lit_codes, lit_lengths, dist_codes, dist_lengths, tokens)


def compress_fixed(data: bytes) -> bytes:
    w = BitWriter()
    write_fixed_block(w, data, bfinal=True)
    w.align()
    return w.getvalue()


def _encode_code_lengths(lengths: list[int]) -> list[tuple[int, int, int]]:
    """RLE алфавита длин: (sym, extra_bits_count, extra_value)."""
    out: list[tuple[int, int, int]] = []
    i = 0
    n = len(lengths)
    while i < n:
        ln = lengths[i]
        if ln == 0:
            j = i
            while j < n and lengths[j] == 0 and j - i < 138:
                j += 1
            run = j - i
            if run < 3:
                for _ in range(run):
                    out.append((0, 0, 0))
            elif run <= 10:
                out.append((17, 3, run - 3))
            else:
                out.append((18, 7, run - 11))
            i = j
            continue
        j = i
        while j < n and lengths[j] == ln and j - i < 6:
            j += 1
        run = j - i
        out.append((ln, 0, 0))
        run -= 1
        while run >= 3:
            take = min(run, 6)
            out.append((16, 2, take - 3))
            run -= take
        while run > 0:
            out.append((ln, 0, 0))
            run -= 1
        i = j
    return out


def write_dynamic_block(w: BitWriter, data: bytes, *, bfinal: bool) -> None:
    """Dynamic Huffman-блок §3.2.7."""
    tokens = _lz77_tokens(data)
    lit_freq: Counter[int] = Counter()
    dist_freq: Counter[int] = Counter()
    lit_freq[256] = 1
    for tok in tokens:
        if tok[0] == "lit":
            lit_freq[tok[1]] += 1
        else:
            dist, length = tok[1], tok[2]
            lcode, _, _ = _length_code(length)
            lit_freq[lcode] += 1
            dcode, _, _ = _dist_code(dist)
            dist_freq[dcode] += 1

    if not dist_freq:
        dist_freq[0] = 1

    lit_lengths_map = lengths_from_frequencies(lit_freq, max_length=15)
    dist_lengths_map = lengths_from_frequencies(dist_freq, max_length=15)

    # HLIT = число кодов lit/len − 257; HDIST = число кодов dist − 1 (§3.2.7)
    max_lit = max(lit_lengths_map.keys(), default=256)
    hlit = max(max_lit, 256) - 256  # поле HLIT; кодов = HLIT+257
    max_dist = max(dist_lengths_map.keys(), default=0)
    hdist = max(max_dist, 0)  # поле HDIST; кодов = HDIST+1

    lit_lens = [lit_lengths_map.get(i, 0) for i in range(hlit + 257)]
    dist_lens = [dist_lengths_map.get(i, 0) for i in range(hdist + 1)]

    cl_symbols = _encode_code_lengths(lit_lens + dist_lens)
    cl_freq: Counter[int] = Counter(sym for sym, _, _ in cl_symbols)
    cl_lengths_map = lengths_from_frequencies(cl_freq, max_length=7)
    cl_lens = [cl_lengths_map.get(i, 0) for i in range(19)]

    hclen = 19
    while hclen > 4 and cl_lens[_CODE_LENGTH_ORDER[hclen - 1]] == 0:
        hclen -= 1

    w.write_bit(1 if bfinal else 0)
    w.write_uint(2, 2)  # BTYPE=10
    w.write_uint(hlit, 5)
    w.write_uint(hdist, 5)
    w.write_uint(hclen - 4, 4)

    for i in range(hclen):
        w.write_uint(cl_lens[_CODE_LENGTH_ORDER[i]], 3)

    cl_codes = canonical_codes({i: ln for i, ln in enumerate(cl_lens) if ln})
    for sym, nextra, extra in cl_symbols:
        w.write_code(cl_codes[sym], cl_lens[sym])
        if nextra:
            w.write_uint(extra, nextra)

    lit_lmap = {i: ln for i, ln in enumerate(lit_lens) if ln}
    dist_lmap = {i: ln for i, ln in enumerate(dist_lens) if ln}
    lit_codes = canonical_codes(lit_lmap)
    dist_codes = canonical_codes(dist_lmap)
    _write_literal_or_match(w, lit_codes, lit_lmap, dist_codes, dist_lmap, tokens)


def compress_dynamic(data: bytes) -> bytes:
    w = BitWriter()
    write_dynamic_block(w, data, bfinal=True)
    w.align()
    return w.getvalue()


def _block_nbytes(write_fn, chunk: bytes, *, bfinal: bool) -> int:
    w = BitWriter()
    write_fn(w, chunk, bfinal=bfinal)
    w.align()
    return len(w.getvalue())


def compress(data: bytes) -> bytes:
    """Кодер с эвристикой: если сжатый блок не короче stored — stored."""
    if not data:
        return compress_stored(b"")
    out = BitWriter()
    offset = 0
    n = len(data)
    while offset < n:
        chunk_end = min(offset + 65535, n)
        chunk = data[offset:chunk_end]
        bfinal = chunk_end >= n

        fixed_n = _block_nbytes(write_fixed_block, chunk, bfinal=bfinal)
        dyn_n = _block_nbytes(write_dynamic_block, chunk, bfinal=bfinal)
        use_fixed = fixed_n <= dyn_n
        best_n = fixed_n if use_fixed else dyn_n
        # stored: align + 4 байта LEN/NLEN + данные (§3.2.4)
        stored_n = 5 + len(chunk)
        if best_n >= stored_n:
            write_stored_block(out, chunk, bfinal=bfinal)
        elif use_fixed:
            write_fixed_block(out, chunk, bfinal=bfinal)
        else:
            write_dynamic_block(out, chunk, bfinal=bfinal)
        offset = chunk_end
    out.align()
    return out.getvalue()


def _decode_symbol(r: BitReader, codes: dict[int, int], lengths: dict[int, int]) -> int:
    rev = {(code, lengths[s]): s for s, code in codes.items()}
    max_len = max(lengths.values())
    code = 0
    for ln in range(1, max_len + 1):
        code = (code << 1) | r.read_bit()
        if (code, ln) in rev:
            return rev[(code, ln)]
    raise DeflateError("недопустимый код Хаффмана")


def _read_litlen_dist_tables(
    r: BitReader,
) -> tuple[dict[int, int], dict[int, int], dict[int, int], dict[int, int]]:
    hlit = r.read_uint(5) + 257
    hdist = r.read_uint(5) + 1
    hclen = r.read_uint(4) + 4
    cl_lens = [0] * 19
    for i in range(hclen):
        cl_lens[_CODE_LENGTH_ORDER[i]] = r.read_uint(3)
    cl_lengths = {i: ln for i, ln in enumerate(cl_lens) if ln}
    cl_codes = canonical_codes(cl_lengths)

    def read_cl() -> int:
        return _decode_symbol(r, cl_codes, cl_lengths)

    all_lens: list[int] = []
    while len(all_lens) < hlit + hdist:
        sym = read_cl()
        if sym <= 15:
            all_lens.append(sym)
        elif sym == 16:
            if not all_lens:
                raise DeflateError("битый RLE длин кодов")
            rep = 3 + r.read_uint(2)
            all_lens.extend([all_lens[-1]] * rep)
        elif sym == 17:
            rep = 3 + r.read_uint(3)
            all_lens.extend([0] * rep)
        elif sym == 18:
            rep = 11 + r.read_uint(7)
            all_lens.extend([0] * rep)
        else:
            raise DeflateError("недопустимый код длины")
    lit_lens = all_lens[:hlit]
    dist_lens = all_lens[hlit : hlit + hdist]
    lit_lengths = {i: ln for i, ln in enumerate(lit_lens) if ln}
    dist_lengths = {i: ln for i, ln in enumerate(dist_lens) if ln}
    if 256 not in lit_lengths:
        raise DeflateError("нет символа конца блока")
    return (
        canonical_codes(lit_lengths),
        lit_lengths,
        canonical_codes(dist_lengths),
        dist_lengths,
    )


def _inflate_block(
    r: BitReader,
    lit_codes: dict[int, int],
    lit_lengths: dict[int, int],
    dist_codes: dict[int, int],
    dist_lengths: dict[int, int],
    out: bytearray,
) -> None:
    while True:
        sym = _decode_symbol(r, lit_codes, lit_lengths)
        if sym < 256:
            out.append(sym)
        elif sym == 256:
            return
        else:
            if sym > 285:
                raise DeflateError("недопустимый код длины")
            idx = sym - 257
            if idx >= len(_LENGTH_BASE):
                raise DeflateError("недопустимый код длины")
            length = _LENGTH_BASE[idx]
            extra = _LENGTH_EXTRA[idx]
            if extra:
                length += r.read_uint(extra)
            if not dist_lengths:
                raise DeflateError("нет кодов дистанции")
            dsym = _decode_symbol(r, dist_codes, dist_lengths)
            if dsym >= len(_DIST_BASE):
                raise DeflateError("недопустимый код дистанции")
            dist = _DIST_BASE[dsym]
            dextra = _DIST_EXTRA[dsym]
            if dextra:
                dist += r.read_uint(dextra)
            if dist < 1 or dist > len(out):
                raise DeflateError("дистанция больше выведенных данных")
            for _ in range(length):
                out.append(out[-dist])


def decompress(data: bytes) -> bytes:
    r = BitReader(data)
    out = bytearray()
    try:
        while True:
            bfinal = r.read_bit()
            btype = r.read_uint(2)
            if btype == 3:
                raise DeflateError("BTYPE=11")
            if btype == 0:
                r.align()
                try:
                    hdr = r.read_bytes(4)
                except BitIOError as exc:
                    raise DeflateError("обрыв stored-блока") from exc
                ln = int.from_bytes(hdr[:2], "little")
                nln = int.from_bytes(hdr[2:], "little")
                if nln != (ln ^ 0xFFFF):
                    raise DeflateError("LEN не равен дополнению NLEN")
                try:
                    payload = r.read_bytes(ln)
                except BitIOError as exc:
                    raise DeflateError("обрыв stored-блока") from exc
                out.extend(payload)
            elif btype == 1:
                lit_lengths = _fixed_litlen_lengths()
                dist_lengths = _fixed_dist_lengths()
                _inflate_block(
                    r,
                    canonical_codes(lit_lengths),
                    lit_lengths,
                    canonical_codes(dist_lengths),
                    dist_lengths,
                    out,
                )
            else:
                lit_c, lit_l, dist_c, dist_l = _read_litlen_dist_tables(r)
                _inflate_block(r, lit_c, lit_l, dist_c, dist_l, out)
            if bfinal:
                break
    except BitIOError as exc:
        raise DeflateError("обрыв потока DEFLATE") from exc
    return bytes(out)
