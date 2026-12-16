"""Канонические коды Хаффмана (RFC 1951 §3.2.2) и укорочение длин."""

from __future__ import annotations

import heapq
from collections.abc import Mapping, Sequence

from archiver.bitio import BitReader, BitWriter


def canonical_codes(lengths: Mapping[int, int]) -> dict[int, int]:
    """Коды из длин: при равной длине — по возрастанию символа."""
    max_len = max(lengths.values(), default=0)
    bl_count = [0] * (max_len + 1)
    for ln in lengths.values():
        if ln > 0:
            bl_count[ln] += 1
    # RFC 1951 §3.2.2: next_code
    code = 0
    next_code = [0] * (max_len + 1)
    bl_count[0] = 0
    for bits in range(1, max_len + 1):
        code = (code + bl_count[bits - 1]) << 1
        next_code[bits] = code
    codes: dict[int, int] = {}
    for sym in sorted(lengths):
        ln = lengths[sym]
        if ln:
            codes[sym] = next_code[ln]
            next_code[ln] += 1
    return codes


def _naive_lengths(freqs: Mapping[int, int]) -> dict[int, int]:
    items = [(s, f) for s, f in freqs.items() if f > 0]
    if not items:
        return {}
    if len(items) == 1:
        return {items[0][0]: 1}

    # (freq, tie, sym|None, left, right)
    heap: list[tuple] = []
    tie = 0
    for sym, freq in sorted(items):
        heapq.heappush(heap, (freq, tie, sym, None, None))
        tie += 1
    while len(heap) > 1:
        a = heapq.heappop(heap)
        b = heapq.heappop(heap)
        heapq.heappush(heap, (a[0] + b[0], tie, None, a, b))
        tie += 1

    lengths: dict[int, int] = {}

    def walk(node: tuple, depth: int) -> None:
        _freq, _tie, sym, left, right = node
        if sym is not None:
            lengths[sym] = max(depth, 1)
            return
        walk(left, depth + 1)
        walk(right, depth + 1)

    walk(heap[0], 0)
    return lengths


def _cap_lengths(lengths: dict[int, int], max_length: int) -> dict[int, int]:
    """Укорочение по процедуре zlib gen_bitlen (AGENTS.md §5)."""
    if not lengths or max(lengths.values()) <= max_length:
        return dict(lengths)

    orig = dict(lengths)
    bl_count = [0] * (max_length + 1)
    overflow = 0
    for ln in orig.values():
        if ln > max_length:
            overflow += 1
            ln = max_length
        bl_count[ln] += 1

    def kraft_units() -> int:
        # сумма bl_count[b] * 2^(max_length-b); полнота при == 2^max_length
        return sum(bl_count[b] << (max_length - b) for b in range(1, max_length + 1))

    # overflow как в zlib; доп. цикл пока код сверхполный (после сильной обрезки)
    while overflow > 0 or kraft_units() > (1 << max_length):
        bits = max_length - 1
        while bits > 0 and bl_count[bits] == 0:
            bits -= 1
        if bits <= 0:
            break
        bl_count[bits] -= 1
        bl_count[bits + 1] += 2
        bl_count[max_length] -= 1
        if overflow > 0:
            overflow -= 2

    order = sorted(orig.keys(), key=lambda s: (-orig[s], s))
    result = {s: 0 for s in orig}
    idx = 0
    for bits in range(max_length, 0, -1):
        for _ in range(bl_count[bits]):
            result[order[idx]] = bits
            idx += 1
    return result


def lengths_from_frequencies(
    freqs: Mapping[int, int],
    max_length: int | None = 15,
) -> dict[int, int]:
    lengths = _naive_lengths(freqs)
    if max_length is not None:
        lengths = _cap_lengths(lengths, max_length)
    return lengths


def encode(symbols: Sequence[int], lengths: Mapping[int, int]) -> tuple[bytes, int]:
    """Вернуть (байты, число значащих бит) — без обязательного смысла align для decode."""
    codes = canonical_codes(lengths)
    w = BitWriter()
    nbits = 0
    for sym in symbols:
        ln = lengths[sym]
        w.write_code(codes[sym], ln)
        nbits += ln
    return w.getvalue(), nbits


def decode(encoded: tuple[bytes, int], lengths: Mapping[int, int]) -> list[int]:
    data, nbits = encoded
    codes = canonical_codes(lengths)
    rev = {(code, lengths[sym]): sym for sym, code in codes.items()}
    max_len = max((ln for ln in lengths.values() if ln > 0), default=0)
    r = BitReader(data)
    out: list[int] = []
    read = 0
    while read < nbits:
        code = 0
        for ln in range(1, max_len + 1):
            code = (code << 1) | r.read_bit()
            read += 1
            if (code, ln) in rev:
                out.append(rev[(code, ln)])
                break
        else:
            raise ValueError("недопустимый код Хаффмана")
    return out
