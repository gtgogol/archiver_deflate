from pathlib import Path

from archiver import checksum, container


def test_empty() -> None:
    assert checksum.crc32(b"") == 0x00000000


def test_123456789() -> None:
    assert checksum.crc32(b"123456789") == 0xCBF43926


def test_hi_header_field(tmp_path: Path) -> None:
    path = tmp_path / "a.adf"
    container.write_store(path, name="a", data=b"Hi")
    blob = path.read_bytes()
    # name_len=1 → crc at offset 17
    assert blob[17:21] == bytes.fromhex("0e0e174d")
    assert int.from_bytes(blob[17:21], "little") == 0x4D170E0E


def test_append_matches_whole() -> None:
    assert checksum.crc32(b"1234" + b"56789") == checksum.crc32(b"123456789")
