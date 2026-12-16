import io
import struct
from pathlib import Path

from archiver import cli, container


def _run(argv: list[str]) -> tuple[int, str, str]:
    out = io.StringIO()
    err = io.StringIO()
    code = cli.main(argv, stdout=out, stderr=err)
    return code, out.getvalue(), err.getvalue()


def test_info_known_archive(tmp_path: Path) -> None:
    arch = tmp_path / "a.adf"
    container.write_store(arch, name="a", data=b"Hi")
    code, stdout, err = _run(["info", str(arch)])
    assert code == 0, err
    assert "a" in stdout
    assert "2" in stdout
    assert "4d170e0e" in stdout.lower()
    # коэффициент 1
    assert "1" in stdout


def test_info_does_not_inflate(tmp_path: Path) -> None:
    # верный заголовок method=1, битый payload
    name = b"a"
    header = (
        b"ADF1"
        + bytes([1, 1])
        + struct.pack("<H", 1)
        + name
        + struct.pack("<Q", 100)
        + struct.pack("<I", 0x12345678)
        + b"\x00\x01\x02"
    )
    arch = tmp_path / "bad.adf"
    arch.write_bytes(header)
    code, stdout, err = _run(["info", str(arch)])
    assert code == 0, err
    assert "a" in stdout
    assert "100" in stdout
    assert "12345678" in stdout.lower() or "0x12345678" in stdout.lower()
    dest = tmp_path / "out"
    dest.mkdir()
    dcode, _, _derr = _run(["decompress", str(arch), "-o", str(dest)])
    assert dcode == 3


def test_info_bad_magic(tmp_path: Path) -> None:
    arch = tmp_path / "bad.adf"
    arch.write_bytes(b"XXXX" + b"\x00" * 20)
    code, _, err = _run(["info", str(arch)])
    assert code == 3
    assert err.strip().startswith("error: ")


def test_info_missing_file(tmp_path: Path) -> None:
    code, _, err = _run(["info", str(tmp_path / "missing.adf")])
    assert code == 2
    lines = [ln for ln in err.splitlines() if ln.strip()]
    assert len(lines) == 1
    assert lines[0].startswith("error: ")
