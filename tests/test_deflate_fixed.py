import zlib

import pytest

from archiver import deflate
from archiver.bitio import BitWriter
from archiver.huffman import canonical_codes


def test_fixed_literal_A() -> None:
    w = BitWriter()
    deflate.write_fixed_block(w, b"A", bfinal=True)
    w.align()
    assert w.getvalue() == b"\x73\x04\x00"


def test_fixed_roundtrip() -> None:
    for data in (b"a" * 50, b"\x00\xff"):
        stream = deflate.compress_fixed(data)
        assert deflate.decompress(stream) == data
        assert zlib.decompress(stream, wbits=-15) == data


def test_fixed_match() -> None:
    data = b"abc" * 20
    stream = deflate.compress_fixed(data)
    # поток содержит ссылку LZ77: короче, чем только литералы fixed
    lit_only = BitWriter()
    lit_only.write_bit(1)
    lit_only.write_uint(1, 2)
    from archiver.huffman import canonical_codes

    lit_lengths = deflate._fixed_litlen_lengths()
    codes = canonical_codes(lit_lengths)
    for b in data:
        lit_only.write_code(codes[b], lit_lengths[b])
    lit_only.write_code(codes[256], lit_lengths[256])
    lit_only.align()
    assert len(stream) < len(lit_only.getvalue())
    assert deflate.decompress(stream) == data
    assert zlib.decompress(stream, wbits=-15) == data


def test_bad_length_code() -> None:
    # fixed-блок с символом 286 (недопустимая длина) вручную сложно;
    # подсовываем после BTYPE fixed биты кода 286
    # Коды 286-287 существуют в fixed алфавите как 7/8 bit но length invalid
    # Символ 286: в fixed 280-287 имеют 8 бит, код для 286
    lit_lengths = deflate._fixed_litlen_lengths()
    codes = canonical_codes(lit_lengths)
    w = BitWriter()
    w.write_bit(1)
    w.write_uint(1, 2)
    w.write_code(codes[286], lit_lengths[286])
    w.align()
    with pytest.raises(deflate.DeflateError):
        deflate.decompress(w.getvalue())


def test_distance_past_output() -> None:
    # match length 3, distance 1 при пустом выводе
    lit_lengths = deflate._fixed_litlen_lengths()
    dist_lengths = deflate._fixed_dist_lengths()
    lit_codes = canonical_codes(lit_lengths)
    dist_codes = canonical_codes(dist_lengths)
    w = BitWriter()
    w.write_bit(1)
    w.write_uint(1, 2)
    # length code 257 = length 3, no extra
    w.write_code(lit_codes[257], lit_lengths[257])
    # dist code 0 = distance 1
    w.write_code(dist_codes[0], dist_lengths[0])
    w.write_code(lit_codes[256], lit_lengths[256])
    w.align()
    with pytest.raises(deflate.DeflateError):
        deflate.decompress(w.getvalue())
