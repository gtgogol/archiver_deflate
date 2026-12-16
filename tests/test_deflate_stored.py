import zlib

import pytest

from archiver import deflate


def test_empty_exact() -> None:
    assert deflate.compress_stored(b"") == b"\x01\x00\x00\xff\xff"


def test_hi_exact() -> None:
    assert deflate.compress_stored(b"Hi") == b"\x01\x02\x00\xfd\xffHi"


def test_split_65536() -> None:
    data = b"z" * 65536
    stream = deflate.compress_stored(data)
    assert deflate.decompress(stream) == data
    # первый блок LEN=65535
    assert stream[1:3] == b"\xff\xff"


def test_btype_11() -> None:
    # BFINAL=1, BTYPE=11 → биты 1,1,1 = 0x07 в первом байте
    with pytest.raises(deflate.DeflateError):
        deflate.decompress(b"\x07")


def test_stored_bad_nlen() -> None:
    # финальный stored, LEN=1, NLEN неверное
    with pytest.raises(deflate.DeflateError):
        deflate.decompress(b"\x01\x01\x00\x00\x00X")


def test_zlib_reads_stored() -> None:
    for data in (b"", b"Hi", b"z" * 70000):
        stream = deflate.compress_stored(data)
        assert zlib.decompress(stream, wbits=-15) == data
