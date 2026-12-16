"""LZ77: хеш 3 байт, цепочки, окно 32768 (RFC 1951)."""

from __future__ import annotations

WINDOW = 32768
MIN_MATCH = 3
MAX_MATCH = 258
_HASH_BITS = 15
_HASH_SIZE = 1 << _HASH_BITS


def _hash3(data: bytes | bytearray, i: int) -> int:
    return ((data[i] << 16) ^ (data[i + 1] << 8) ^ data[i + 2]) & (_HASH_SIZE - 1)


def find_longest_match(data: bytes | bytearray, pos: int) -> tuple[int, int] | None:
    """Самая длинная ссылка в окне: (distance, length) или None.

    Жадный поиск по хеш-цепочкам, без lazy matching.
    """
    n = len(data)
    if pos + MIN_MATCH > n:
        return None

    window_start = max(0, pos - WINDOW)
    head = [-1] * _HASH_SIZE
    prev = [-1] * n

    end_insert = min(pos, n - MIN_MATCH + 1)
    for i in range(window_start, end_insert):
        h = _hash3(data, i)
        prev[i] = head[h]
        head[h] = i

    return _match_at(data, pos, head, prev, window_start)


def _match_at(
    data: bytes | bytearray,
    pos: int,
    head: list[int],
    prev: list[int],
    window_start: int,
) -> tuple[int, int] | None:
    n = len(data)
    if pos + MIN_MATCH > n:
        return None
    h = _hash3(data, pos)
    best_len = 0
    best_dist = 0
    scan = head[h]
    chain = 4096
    while scan >= window_start and chain > 0:
        chain -= 1
        max_len = min(MAX_MATCH, n - pos)
        length = 0
        while length < max_len and data[scan + length] == data[pos + length]:
            length += 1
        if length >= MIN_MATCH and length > best_len:
            best_len = length
            best_dist = pos - scan
            if best_len == MAX_MATCH:
                break
        scan = prev[scan]

    if best_len >= MIN_MATCH:
        return best_dist, best_len
    return None


def encode_tokens(data: bytes | bytearray) -> list[tuple]:
    """Жадная токенизация всего буфера с поддерживаемыми хеш-цепочками."""
    n = len(data)
    head = [-1] * _HASH_SIZE
    prev = [-1] * max(n, 1)
    tokens: list[tuple] = []
    pos = 0
    while pos < n:
        window_start = max(0, pos - WINDOW)
        m = (
            _match_at(data, pos, head, prev, window_start)
            if pos + MIN_MATCH <= n
            else None
        )
        if m is not None:
            dist, length = m
            tokens.append(("match", dist, length))
            for i in range(length):
                if pos + i + MIN_MATCH <= n:
                    h = _hash3(data, pos + i)
                    prev[pos + i] = head[h]
                    head[h] = pos + i
            pos += length
        else:
            tokens.append(("lit", data[pos]))
            if pos + MIN_MATCH <= n:
                h = _hash3(data, pos)
                prev[pos] = head[h]
                head[h] = pos
            pos += 1
    return tokens
