from archiver import huffman


def test_canonical_from_lengths() -> None:
    lengths = {0: 2, 1: 1, 2: 3, 3: 3}
    codes = huffman.canonical_codes(lengths)
    assert codes == {0: 0b10, 1: 0b0, 2: 0b110, 3: 0b111}


def test_frequencies_unique_tree() -> None:
    freqs = {0: 1, 1: 1, 2: 2}
    lengths = huffman.lengths_from_frequencies(freqs)
    assert lengths == {0: 2, 1: 2, 2: 1}
    assert huffman.canonical_codes(lengths) == {0: 0b10, 1: 0b11, 2: 0b0}


def test_one_symbol() -> None:
    freqs = {65: 3}
    lengths = huffman.lengths_from_frequencies(freqs)
    assert lengths == {65: 1}
    assert huffman.canonical_codes(lengths) == {65: 0}
    data = [65, 65, 65]
    assert huffman.decode(huffman.encode(data, lengths), lengths) == data


def test_equal_frequencies() -> None:
    freqs = {0: 1, 1: 1, 2: 1, 3: 1}
    lengths = huffman.lengths_from_frequencies(freqs)
    assert lengths == {0: 2, 1: 2, 2: 2, 3: 2}
    assert huffman.canonical_codes(lengths) == {
        0: 0b00,
        1: 0b01,
        2: 0b10,
        3: 0b11,
    }
    data = [0, 1, 2, 3, 3, 2, 1, 0]
    assert huffman.decode(huffman.encode(data, lengths), lengths) == data


def _fib(n: int) -> int:
    a, b = 1, 1
    for _ in range(n - 1):
        a, b = b, a + b
    return a


def test_length_capped_at_15() -> None:
    freqs = {i: _fib(i + 1) for i in range(20)}
    naive = huffman.lengths_from_frequencies(freqs, max_length=None)
    assert max(naive.values()) > 15
    lengths = huffman.lengths_from_frequencies(freqs, max_length=15)
    assert max(lengths.values()) <= 15
    total = sum(2 ** (-ln) for ln in lengths.values() if ln > 0)
    assert total <= 1 + 1e-12
    symbols = list(freqs)
    assert huffman.decode(huffman.encode(symbols, lengths), lengths) == symbols


def test_length_capped_at_7() -> None:
    freqs = {i: _fib(i + 1) for i in range(19)}
    naive = huffman.lengths_from_frequencies(freqs, max_length=None)
    assert max(naive.values()) > 7
    lengths = huffman.lengths_from_frequencies(freqs, max_length=7)
    assert max(lengths.values()) <= 7
    total = sum(2 ** (-ln) for ln in lengths.values() if ln > 0)
    assert total <= 1 + 1e-12
    symbols = list(freqs)
    assert huffman.decode(huffman.encode(symbols, lengths), lengths) == symbols


def test_roundtrip_symbols() -> None:
    freqs = {i: 257 - i for i in range(257)}  # все > 0, убывают с номером
    lengths = huffman.lengths_from_frequencies(freqs, max_length=15)
    data = list(range(257))
    assert huffman.decode(huffman.encode(data, lengths), lengths) == data
