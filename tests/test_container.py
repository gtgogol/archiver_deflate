import struct
from pathlib import Path

import pytest

from archiver import checksum, container


def _header_fields(blob: bytes) -> dict:
    assert blob[:4] == b"ADF1"
    name_len = struct.unpack_from("<H", blob, 6)[0]
    name = blob[8 : 8 + name_len]
    orig_size = struct.unpack_from("<Q", blob, 8 + name_len)[0]
    crc = struct.unpack_from("<I", blob, 16 + name_len)[0]
    payload = blob[20 + name_len :]
    return {
        "version": blob[4],
        "method": blob[5],
        "name_len": name_len,
        "name": name,
        "orig_size": orig_size,
        "crc": crc,
        "payload": payload,
    }


def test_store_header_hi(tmp_path: Path) -> None:
    path = tmp_path / "a.adf"
    container.write_store(path, name="a", data=b"Hi")
    blob = path.read_bytes()
    assert len(blob) == 23
    fields = _header_fields(blob)
    assert fields["version"] == 1
    assert fields["method"] == 0
    assert fields["name_len"] == 1
    assert fields["name"] == b"a"
    assert fields["orig_size"] == 2
    assert fields["crc"] == checksum.crc32(b"Hi")
    assert fields["payload"] == b"Hi"


def test_orig_size_little_endian(tmp_path: Path) -> None:
    path = tmp_path / "x.adf"
    container.write_store(path, name="a", data=b"x" * 300)
    blob = path.read_bytes()
    assert blob[8 + 1 : 8 + 1 + 2] == b"\x2c\x01"


def test_empty_payload(tmp_path: Path) -> None:
    path = tmp_path / "e.adf"
    container.write_store(path, name="a", data=b"")
    blob = path.read_bytes()
    fields = _header_fields(blob)
    assert fields["orig_size"] == 0
    assert fields["payload"] == b""
    name, data = container.read_store(path)
    assert name == "a"
    assert data == b""


def test_name_utf8_cyrillic(tmp_path: Path) -> None:
    path = tmp_path / "c.adf"
    container.write_store(path, name="файл.txt", data=b"x")
    blob = path.read_bytes()
    fields = _header_fields(blob)
    assert fields["name"] == bytes.fromhex("d184d0b0d0b9d0bb2e747874")
    assert fields["name_len"] == 0x0C
    name, _ = container.read_store(path)
    assert name == "файл.txt"


def test_name_with_space(tmp_path: Path) -> None:
    path = tmp_path / "s.adf"
    container.write_store(path, name="my file.bin", data=b"1")
    name, _ = container.read_store(path)
    assert name == "my file.bin"


def test_store_payload_is_raw(tmp_path: Path) -> None:
    path = tmp_path / "b.adf"
    container.write_store(path, name="a", data=b"\x00\xff")
    assert _header_fields(path.read_bytes())["payload"] == b"\x00\xff"


def test_bad_magic(tmp_path: Path) -> None:
    path = tmp_path / "bad.adf"
    container.write_store(path, name="a", data=b"Hi")
    blob = bytearray(path.read_bytes())
    blob[0] = 0
    path.write_bytes(blob)
    with pytest.raises(container.ArchiveError):
        container.read_store(path)


def test_bad_version(tmp_path: Path) -> None:
    path = tmp_path / "bad.adf"
    container.write_store(path, name="a", data=b"Hi")
    blob = bytearray(path.read_bytes())
    blob[4] = 99
    path.write_bytes(blob)
    with pytest.raises(container.ArchiveError):
        container.read_store(path)


def test_unknown_method_byte(tmp_path: Path) -> None:
    path = tmp_path / "bad.adf"
    container.write_store(path, name="a", data=b"Hi")
    blob = bytearray(path.read_bytes())
    blob[5] = 9
    path.write_bytes(blob)
    with pytest.raises(container.ArchiveError):
        container.read_store(path)


def test_truncated_header(tmp_path: Path) -> None:
    path = tmp_path / "bad.adf"
    container.write_store(path, name="a", data=b"Hi")
    path.write_bytes(path.read_bytes()[:10])
    with pytest.raises(container.ArchiveError):
        container.read_store(path)


def test_crc_field_mismatch(tmp_path: Path) -> None:
    path = tmp_path / "bad.adf"
    container.write_store(path, name="a", data=b"Hi")
    blob = bytearray(path.read_bytes())
    name_len = 1
    blob[16 + name_len : 20 + name_len] = b"\x00\x00\x00\x00"
    path.write_bytes(blob)
    with pytest.raises(container.ArchiveError):
        container.read_store(path)


def test_sanitize_dotdot() -> None:
    assert container.sanitize_name("../../etc/passwd") == "passwd"


def test_sanitize_backslash() -> None:
    assert container.sanitize_name(r"..\..\x") == "x"
    assert container.sanitize_name(r"..\..\x.txt") == "x.txt"


def test_sanitize_absolute() -> None:
    assert container.sanitize_name("/etc/passwd") == "passwd"


def test_sanitize_drive() -> None:
    assert container.sanitize_name(r"C:\foo\bar.txt") == "bar.txt"


def test_sanitize_only_dotdot() -> None:
    for bad in ("..", ".", ""):
        with pytest.raises(container.ArchiveError):
            container.sanitize_name(bad)


def test_sanitize_nul() -> None:
    with pytest.raises(container.ArchiveError):
        container.sanitize_name("a\x00b")
