"""Побитовый I/O: в байте младший бит первый (RFC 1951 §3.1.1)."""

from __future__ import annotations


class BitIOError(Exception):
    """Обрыв битового потока."""


class BitWriter:
    def __init__(self) -> None:
        self._buf = bytearray()
        self._bit = 0  # следующий бит в текущем байте (0..7)
        self._cur = 0

    def write_bit(self, bit: int) -> None:
        if bit:
            self._cur |= 1 << self._bit
        self._bit += 1
        if self._bit == 8:
            self._buf.append(self._cur)
            self._cur = 0
            self._bit = 0

    def write_uint(self, value: int, nbits: int) -> None:
        """Целое / extra-биты: с младшего бита значения."""
        for i in range(nbits):
            self.write_bit((value >> i) & 1)

    def write_code(self, code: int, nbits: int) -> None:
        """Код Хаффмана: со старшего бита кода (RFC 1951 §3.1.1)."""
        for i in range(nbits - 1, -1, -1):
            self.write_bit((code >> i) & 1)

    def align(self) -> None:
        if self._bit:
            self._buf.append(self._cur)
            self._cur = 0
            self._bit = 0

    def write_bytes(self, data: bytes) -> None:
        """Сырые байты только на границе байта (после align)."""
        if self._bit:
            raise BitIOError("write_bytes не на границе байта")
        self._buf.extend(data)

    def getvalue(self) -> bytes:
        out = bytes(self._buf)
        if self._bit:
            out += bytes([self._cur])
        return out

    def append_bytes(self, data: bytes) -> None:
        """Дописать уже выровненный фрагмент потока."""
        self.align()
        self._buf.extend(data)


class BitReader:
    def __init__(self, data: bytes) -> None:
        self._data = data
        self._pos = 0  # байт
        self._bit = 0  # бит в байте

    def read_bit(self) -> int:
        if self._pos >= len(self._data):
            raise BitIOError("обрыв битового потока")
        bit = (self._data[self._pos] >> self._bit) & 1
        self._bit += 1
        if self._bit == 8:
            self._bit = 0
            self._pos += 1
        return bit

    def read_uint(self, nbits: int) -> int:
        value = 0
        for i in range(nbits):
            value |= self.read_bit() << i
        return value

    def read_code(self, nbits: int) -> int:
        code = 0
        for _ in range(nbits):
            code = (code << 1) | self.read_bit()
        return code

    def align(self) -> None:
        if self._bit:
            self._bit = 0
            self._pos += 1

    def read_bytes(self, n: int) -> bytes:
        if self._bit:
            raise BitIOError("read_bytes не на границе байта")
        if self._pos + n > len(self._data):
            raise BitIOError("обрыв потока")
        out = self._data[self._pos : self._pos + n]
        self._pos += n
        return out
