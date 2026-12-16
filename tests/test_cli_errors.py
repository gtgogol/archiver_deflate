import io
import struct
from pathlib import Path
from unittest.mock import patch

from archiver import checksum, cli, container, deflate
from archiver.bitio import BitWriter
from archiver.huffman import canonical_codes


def _run(argv: list[str], *, env: dict | None = None) -> tuple[int, str]:
    stderr = io.StringIO()
    if env:
        with patch.dict("os.environ", env, clear=False):
            code = cli.main(argv, stderr=stderr)
    else:
        code = cli.main(argv, stderr=stderr)
    return code, stderr.getvalue()


def _store_archive(tmp_path: Path, name: str, data: bytes) -> Path:
    path = tmp_path / "a.adf"
    container.write_store(path, name=name, data=data)
    return path


def test_no_args() -> None:
    code, err = _run([])
    assert code == 1
    lines = err.splitlines()
    assert len(lines) >= 3
    assert "compress" in lines[0]
    assert "decompress" in lines[1]
    assert lines[2].startswith("error: ")


def test_compress_missing_path() -> None:
    code, err = _run(["compress"])
    assert code == 1
    lines = err.splitlines()
    assert len(lines) >= 3
    assert "compress" in lines[0] and "decompress" in lines[1]
    assert any(ln.startswith("error: ") for ln in lines)


def test_decompress_missing_path() -> None:
    code, err = _run(["decompress"])
    assert code == 1
    lines = err.splitlines()
    assert len(lines) >= 3
    assert any(ln.startswith("error: ") for ln in lines)


def test_unknown_method_name(tmp_path: Path) -> None:
    src = tmp_path / "a.bin"
    src.write_bytes(b"1")
    code, err = _run(
        ["compress", str(src), "-m", "nope", "-o", str(tmp_path / "o.adf")]
    )
    assert code == 1
    assert "error: " in err


def test_permission_denied(tmp_path: Path) -> None:
    src = tmp_path / "a.bin"
    src.write_bytes(b"1")
    out = tmp_path / "o.adf"
    with patch("pathlib.Path.read_bytes", side_effect=PermissionError("denied")):
        # is_file still true; fail on read
        code, err = _run(["compress", str(src), "-m", "store", "-o", str(out)])
    assert code == 2
    assert err.strip().startswith("error: ")
    assert not out.exists()


def test_two_inputs(tmp_path: Path) -> None:
    a = tmp_path / "a.bin"
    b = tmp_path / "b.bin"
    a.write_bytes(b"1")
    b.write_bytes(b"2")
    code, err = _run(["compress", str(a), str(b), "-m", "store"])
    assert code == 1
    assert "error: " in err


def test_decompress_o_is_file(tmp_path: Path) -> None:
    arch = _store_archive(tmp_path, "a", b"Hi")
    target = tmp_path / "file.txt"
    target.write_bytes(b"x")
    code, err = _run(["decompress", str(arch), "-o", str(target)])
    assert code == 2
    assert "error: " in err


def test_truncated_archive(tmp_path: Path) -> None:
    arch = _store_archive(tmp_path, "a", b"HelloWorld")
    blob = arch.read_bytes()
    arch.write_bytes(blob[: len(blob) // 2])
    dest = tmp_path / "out"
    dest.mkdir()
    code, _err = _run(["decompress", str(arch), "-o", str(dest)])
    assert code == 3
    assert list(dest.iterdir()) == []


def test_bad_version_cli(tmp_path: Path) -> None:
    arch = _store_archive(tmp_path, "a", b"Hi")
    blob = bytearray(arch.read_bytes())
    blob[4] = 99
    arch.write_bytes(blob)
    dest = tmp_path / "out"
    dest.mkdir()
    code, _err = _run(["decompress", str(arch), "-o", str(dest)])
    assert code == 3
    assert list(dest.iterdir()) == []


def test_bad_method_byte_cli(tmp_path: Path) -> None:
    arch = _store_archive(tmp_path, "a", b"Hi")
    blob = bytearray(arch.read_bytes())
    blob[5] = 9
    arch.write_bytes(blob)
    dest = tmp_path / "out"
    dest.mkdir()
    assert _run(["decompress", str(arch), "-o", str(dest)])[0] == 3
    assert list(dest.iterdir()) == []


def test_bad_crc_cli(tmp_path: Path) -> None:
    arch = _store_archive(tmp_path, "a", b"Hi")
    blob = bytearray(arch.read_bytes())
    blob[17:21] = b"\x00\x00\x00\x00"
    arch.write_bytes(blob)
    dest = tmp_path / "out"
    dest.mkdir()
    assert _run(["decompress", str(arch), "-o", str(dest)])[0] == 3
    assert list(dest.iterdir()) == []


def test_flipped_payload(tmp_path: Path) -> None:
    src = tmp_path / "a.bin"
    src.write_bytes(b"abcdefgh")
    arch = tmp_path / "a.adf"
    assert cli.main(["compress", str(src), "-m", "deflate", "-o", str(arch)]) == 0
    blob = bytearray(arch.read_bytes())
    blob[-1] ^= 0xFF
    arch.write_bytes(blob)
    dest = tmp_path / "out"
    dest.mkdir()
    code, _err = _run(["decompress", str(arch), "-o", str(dest)])
    assert code == 3
    assert list(dest.iterdir()) == []


def test_stored_bad_nlen_cli(tmp_path: Path) -> None:
    # method deflate, payload = bad stored block
    payload = b"\x01\x01\x00\x00\x00X"
    name = b"a"
    header = (
        b"ADF1"
        + bytes([1, 1])
        + struct.pack("<H", 1)
        + name
        + struct.pack("<Q", 1)
        + struct.pack("<I", checksum.crc32(b"X"))
    )
    arch = tmp_path / "bad.adf"
    arch.write_bytes(header + payload)
    dest = tmp_path / "out"
    dest.mkdir()
    assert _run(["decompress", str(arch), "-o", str(dest)])[0] == 3
    assert list(dest.iterdir()) == []


def test_bad_length_code_cli(tmp_path: Path) -> None:
    lit_lengths = deflate._fixed_litlen_lengths()
    codes = canonical_codes(lit_lengths)
    w = BitWriter()
    w.write_bit(1)
    w.write_uint(1, 2)
    w.write_code(codes[286], lit_lengths[286])
    w.align()
    payload = w.getvalue()
    name = b"a"
    header = (
        b"ADF1"
        + bytes([1, 1])
        + struct.pack("<H", 1)
        + name
        + struct.pack("<Q", 1)
        + struct.pack("<I", 0)
    )
    arch = tmp_path / "bad.adf"
    arch.write_bytes(header + payload)
    dest = tmp_path / "out"
    dest.mkdir()
    assert _run(["decompress", str(arch), "-o", str(dest)])[0] == 3
    assert list(dest.iterdir()) == []


def test_distance_past_output_cli(tmp_path: Path) -> None:
    lit_lengths = deflate._fixed_litlen_lengths()
    dist_lengths = deflate._fixed_dist_lengths()
    lit_codes = canonical_codes(lit_lengths)
    dist_codes = canonical_codes(dist_lengths)
    w = BitWriter()
    w.write_bit(1)
    w.write_uint(1, 2)
    w.write_code(lit_codes[257], lit_lengths[257])
    w.write_code(dist_codes[0], dist_lengths[0])
    w.write_code(lit_codes[256], lit_lengths[256])
    w.align()
    name = b"a"
    header = (
        b"ADF1"
        + bytes([1, 1])
        + struct.pack("<H", 1)
        + name
        + struct.pack("<Q", 3)
        + struct.pack("<I", 0)
    )
    arch = tmp_path / "bad.adf"
    arch.write_bytes(header + w.getvalue())
    dest = tmp_path / "out"
    dest.mkdir()
    assert _run(["decompress", str(arch), "-o", str(dest)])[0] == 3
    assert list(dest.iterdir()) == []


def test_path_traversal_archive(tmp_path: Path) -> None:
    arch = tmp_path / "t.adf"
    container.write_store(arch, name="../../etc/passwd", data=b"secret")
    dest = tmp_path / "dir"
    code, err = _run(["decompress", str(arch), "-o", str(dest)])
    assert code == 0, err
    assert (dest / "passwd").read_bytes() == b"secret"
    assert not (dest / "etc").exists()


def test_path_backslash_txt(tmp_path: Path) -> None:
    arch = tmp_path / "t.adf"
    container.write_store(arch, name=r"..\..\x.txt", data=b"z")
    dest = tmp_path / "dir"
    assert _run(["decompress", str(arch), "-o", str(dest)])[0] == 0
    assert (dest / "x.txt").read_bytes() == b"z"


def test_name_dotdot(tmp_path: Path) -> None:
    # сырой заголовок с именем ".."
    name = b".."
    header = (
        b"ADF1"
        + bytes([1, 0])
        + struct.pack("<H", 2)
        + name
        + struct.pack("<Q", 0)
        + struct.pack("<I", 0)
    )
    arch = tmp_path / "t.adf"
    arch.write_bytes(header)
    dest = tmp_path / "dir"
    dest.mkdir()
    assert _run(["decompress", str(arch), "-o", str(dest)])[0] == 3
    assert list(dest.iterdir()) == []


def test_empty_name(tmp_path: Path) -> None:
    header = (
        b"ADF1"
        + bytes([1, 0])
        + struct.pack("<H", 0)
        + struct.pack("<Q", 0)
        + struct.pack("<I", 0)
    )
    arch = tmp_path / "t.adf"
    arch.write_bytes(header)
    dest = tmp_path / "dir"
    dest.mkdir()
    assert _run(["decompress", str(arch), "-o", str(dest)])[0] == 3
    assert list(dest.iterdir()) == []


def test_nul_name(tmp_path: Path) -> None:
    name = b"a\x00b"
    header = (
        b"ADF1"
        + bytes([1, 0])
        + struct.pack("<H", 3)
        + name
        + struct.pack("<Q", 0)
        + struct.pack("<I", 0)
    )
    arch = tmp_path / "t.adf"
    arch.write_bytes(header)
    dest = tmp_path / "dir"
    dest.mkdir()
    assert _run(["decompress", str(arch), "-o", str(dest)])[0] == 3
    assert list(dest.iterdir()) == []


def test_decompress_no_force(tmp_path: Path) -> None:
    arch = _store_archive(tmp_path, "a.txt", b"NEW")
    dest = tmp_path / "dir"
    dest.mkdir()
    target = dest / "a.txt"
    target.write_bytes(b"OLD")
    code, _err = _run(["decompress", str(arch), "-o", str(dest)])
    assert code == 2
    assert target.read_bytes() == b"OLD"


def test_decompress_force(tmp_path: Path) -> None:
    arch = _store_archive(tmp_path, "a.txt", b"NEW")
    dest = tmp_path / "dir"
    dest.mkdir()
    target = dest / "a.txt"
    target.write_bytes(b"OLD")
    code, err = _run(["decompress", str(arch), "-o", str(dest), "--force"])
    assert code == 0, err
    assert target.read_bytes() == b"NEW"


def test_decompress_force_corrupt(tmp_path: Path) -> None:
    arch = tmp_path / "bad.adf"
    arch.write_bytes(b"XXXX" + b"\x00" * 20)
    dest = tmp_path / "dir"
    dest.mkdir()
    target = dest / "a.txt"
    target.write_bytes(b"OLD")
    code, _err = _run(["decompress", str(arch), "-o", str(dest), "--force"])
    assert code == 3
    assert target.read_bytes() == b"OLD"
    assert list(dest.iterdir()) == [target]


def test_btype_11_cli(tmp_path: Path) -> None:
    payload = b"\x07"
    name = b"a"
    header = (
        b"ADF1"
        + bytes([1, 1])
        + struct.pack("<H", 1)
        + name
        + struct.pack("<Q", 0)
        + struct.pack("<I", 0)
    )
    arch = tmp_path / "bad.adf"
    arch.write_bytes(header + payload)
    dest = tmp_path / "out"
    dest.mkdir()
    code, err = _run(["decompress", str(arch), "-o", str(dest)])
    assert code == 3
    assert "error: " in err
    assert list(dest.iterdir()) == []


def test_debug_traceback(tmp_path: Path) -> None:
    arch = tmp_path / "bad.adf"
    arch.write_bytes(b"XXXX" + b"\x00" * 20)
    dest = tmp_path / "out"
    dest.mkdir()
    code, err = _run(
        ["decompress", str(arch), "-o", str(dest)], env={"ARCHIVER_DEBUG": "1"}
    )
    assert code == 3
    assert "error: " in err
    assert "Traceback" in err
