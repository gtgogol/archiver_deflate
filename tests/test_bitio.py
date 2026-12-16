import pytest

from archiver.bitio import BitIOError, BitReader, BitWriter


def test_write_bits_lsb_byte() -> None:
    w = BitWriter()
    for bit in (1, 0, 1, 1, 0, 0, 0, 1):
        w.write_bit(bit)
    assert w.getvalue() == b"\x8d"


def test_read_bits_lsb_byte() -> None:
    r = BitReader(b"\x8d")
    assert [r.read_bit() for _ in range(8)] == [1, 0, 1, 1, 0, 0, 0, 1]


def test_nine_ones_span_bytes() -> None:
    w = BitWriter()
    for _ in range(9):
        w.write_bit(1)
    assert w.getvalue() == b"\xff\x01"


def test_align_pads_high_bits() -> None:
    w = BitWriter()
    w.write_bit(1)
    w.align()
    assert w.getvalue() == b"\x01"
    w.write_bit(1)
    w.align()
    assert w.getvalue() == b"\x01\x01"


def test_align_on_boundary() -> None:
    w = BitWriter()
    for _ in range(8):
        w.write_bit(1)
    w.align()
    assert w.getvalue() == b"\xff"


def test_write_code_msb_first() -> None:
    w = BitWriter()
    w.write_code(0b110, 3)
    w.align()
    assert w.getvalue() == b"\x03"


def test_write_uint_lsb_first() -> None:
    w = BitWriter()
    w.write_uint(0b110, 3)
    w.align()
    assert w.getvalue() == b"\x06"


def test_roundtrip_mixed() -> None:
    w = BitWriter()
    w.write_code(0x71, 8)
    w.write_uint(5, 3)
    w.write_bit(1)
    w.align()
    data = w.getvalue()
    r = BitReader(data)
    assert r.read_code(8) == 0x71
    assert r.read_uint(3) == 5
    assert r.read_bit() == 1


def test_read_past_end() -> None:
    r = BitReader(b"")
    with pytest.raises(BitIOError):
        r.read_bit()
