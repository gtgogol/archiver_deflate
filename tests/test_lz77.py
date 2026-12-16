from archiver.lz77 import find_longest_match


def test_match_abc() -> None:
    assert find_longest_match(b"abcabc", 3) == (3, 3)


def test_min_length() -> None:
    assert find_longest_match(b"abcab", 3) is None


def test_overlap_run() -> None:
    assert find_longest_match(b"aaaa", 1) == (1, 3)


def test_overlap_period2() -> None:
    assert find_longest_match(b"ababab", 2) == (2, 4)


def test_max_length_258() -> None:
    assert find_longest_match(b"a" * 400, 1) == (1, 258)


def test_max_distance() -> None:
    data = b"XYZ" + b"\x11" * 32765 + b"XYZ"
    assert len(data) == 32771
    assert find_longest_match(data, 32768) == (32768, 3)


def test_beyond_window() -> None:
    data = b"XYZ" + b"\x11" * 32766 + b"XYZ"
    assert find_longest_match(data, 32769) is None


def test_no_match() -> None:
    data = b"\x00\x01\x02\x03\x04"
    for pos in range(len(data)):
        assert find_longest_match(data, pos) is None


def test_longest_not_shorter() -> None:
    assert find_longest_match(b"abcabcd", 3) == (3, 3)
