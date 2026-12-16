import zlib
from collections import Counter

from archiver import deflate
from archiver.bitio import BitReader
from archiver.huffman import lengths_from_frequencies


def _lit_dist_freqs(data: bytes) -> tuple[Counter[int], Counter[int]]:
    tokens = deflate._lz77_tokens(data)
    lit_freq: Counter[int] = Counter({256: 1})
    dist_freq: Counter[int] = Counter()
    for tok in tokens:
        if tok[0] == "lit":
            lit_freq[tok[1]] += 1
        else:
            dist, length = tok[1], tok[2]
            lcode, _, _ = deflate._length_code(length)
            lit_freq[lcode] += 1
            dcode, _, _ = deflate._dist_code(dist)
            dist_freq[dcode] += 1
    if not dist_freq:
        dist_freq[0] = 1
    return lit_freq, dist_freq


def test_dynamic_btype() -> None:
    data = (b"abcde" * 600)[:3000]
    stream = deflate.compress_dynamic(data)
    r = BitReader(stream)
    assert r.read_bit() == 1
    assert r.read_uint(2) == 2


def test_dynamic_roundtrip() -> None:
    for data in ((b"abcde" * 600)[:3000], bytes(range(256))):
        stream = deflate.compress_dynamic(data)
        assert deflate.decompress(stream) == data
        assert zlib.decompress(stream, wbits=-15) == data


def test_lengths_fit_15() -> None:
    data = (b"abcde" * 600)[:3000]
    lit_freq, dist_freq = _lit_dist_freqs(data)
    lit_lens = lengths_from_frequencies(lit_freq, max_length=15)
    dist_lens = lengths_from_frequencies(dist_freq, max_length=15)
    assert max(lit_lens.values()) <= 15
    assert max(dist_lens.values()) <= 15
