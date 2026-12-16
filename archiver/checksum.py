"""CRC32 ISO-HDLC / gzip (RFC 1952 §8)."""

_POLY = 0xEDB88320


def _make_table() -> list[int]:
    table: list[int] = []
    for i in range(256):
        crc = i
        for _ in range(8):
            if crc & 1:
                crc = (crc >> 1) ^ _POLY
            else:
                crc >>= 1
        table.append(crc)
    return table


_TABLE = _make_table()


def crc32(data: bytes) -> int:
    """CRC32 исходных байт: init/xorout 0xFFFFFFFF. Пусто → 0."""
    crc = 0xFFFFFFFF
    for b in data:
        crc = _TABLE[(crc ^ b) & 0xFF] ^ (crc >> 8)
    return (crc ^ 0xFFFFFFFF) & 0xFFFFFFFF
