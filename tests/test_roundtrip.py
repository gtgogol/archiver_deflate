import io
import random
from pathlib import Path

import pytest

from archiver import cli


def _roundtrip(
    tmp_path: Path,
    data: bytes,
    name: str = "f.bin",
    method: str = "store",
) -> None:
    src = tmp_path / name
    src.write_bytes(data)
    arch = tmp_path / f"out-{method}.adf"
    dest = tmp_path / f"out-{method}"
    stdout = io.StringIO()
    stderr = io.StringIO()
    code = cli.main(
        ["compress", str(src), "-m", method, "-o", str(arch)],
        stdout=stdout,
        stderr=stderr,
    )
    assert code == 0, stderr.getvalue()
    code = cli.main(
        ["decompress", str(arch), "-o", str(dest)],
        stdout=stdout,
        stderr=stderr,
    )
    assert code == 0, stderr.getvalue()
    out = dest / Path(name).name
    assert out.read_bytes() == data
    assert out.name == Path(name).name


@pytest.mark.parametrize("method", ["store", "deflate"])
def test_empty(tmp_path: Path, method: str) -> None:
    _roundtrip(tmp_path, b"", method=method)


@pytest.mark.parametrize("method", ["store", "deflate"])
def test_one_byte(tmp_path: Path, method: str) -> None:
    _roundtrip(tmp_path, b"\xff", method=method)


@pytest.mark.parametrize("method", ["store", "deflate"])
@pytest.mark.parametrize("n", [255, 256, 257])
def test_sizes(tmp_path: Path, method: str, n: int) -> None:
    _roundtrip(tmp_path, b"q" * n, method=method)


@pytest.mark.parametrize("method", ["store", "deflate"])
def test_repeats(tmp_path: Path, method: str) -> None:
    _roundtrip(tmp_path, b"a" * 100_000, method=method)


@pytest.mark.parametrize("method", ["store", "deflate"])
def test_random(tmp_path: Path, method: str) -> None:
    _roundtrip(tmp_path, random.Random(0).randbytes(4096), method=method)


@pytest.mark.parametrize("method", ["store", "deflate"])
def test_utf8_bytes(tmp_path: Path, method: str) -> None:
    _roundtrip(tmp_path, "Привет".encode(), method=method)


@pytest.mark.parametrize("method", ["store", "deflate"])
def test_cp1251_bytes(tmp_path: Path, method: str) -> None:
    _roundtrip(tmp_path, bytes.fromhex("cff0e8e2e5f2"), method=method)


@pytest.mark.parametrize("method", ["store", "deflate"])
def test_png_sig(tmp_path: Path, method: str) -> None:
    data = b"\x89PNG\r\n\x1a\n" + random.Random(3).randbytes(100)
    assert b"\x00" in data
    _roundtrip(tmp_path, data, method=method)


@pytest.mark.parametrize("method", ["store", "deflate"])
def test_mz_sig(tmp_path: Path, method: str) -> None:
    _roundtrip(tmp_path, b"MZ" + random.Random(4).randbytes(64), method=method)


@pytest.mark.parametrize("method", ["store", "deflate"])
def test_zip_sig(tmp_path: Path, method: str) -> None:
    _roundtrip(tmp_path, b"PK\x03\x04" + random.Random(5).randbytes(64), method=method)


@pytest.mark.parametrize("method", ["store", "deflate"])
@pytest.mark.parametrize("n", [32768, 32769])
def test_over_window(tmp_path: Path, method: str, n: int) -> None:
    _roundtrip(tmp_path, b"z" * n, method=method)


@pytest.mark.parametrize("method", ["store", "deflate"])
def test_over_1mb(tmp_path: Path, method: str) -> None:
    _roundtrip(tmp_path, b"\x00" * 1_048_577, method=method)
