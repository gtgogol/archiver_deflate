import math
import random
import struct
import zlib
from pathlib import Path

from archiver import checksum, cli, deflate


def test_gzip_wrapper() -> None:
    for data in (b"", b"Hello", b"a" * 10000):
        raw = deflate.compress(data)
        blob = (
            bytes.fromhex("1f8b08000000000000ff")
            + raw
            + struct.pack("<II", checksum.crc32(data), len(data) & 0xFFFFFFFF)
        )
        assert zlib.decompress(blob, wbits=31) == data


def test_decode_zlib_stream() -> None:
    cases = [
        b"",
        b"A",
        b"a" * 100,
        random.Random(2).randbytes(100),
        b"abc" * 10000,
    ]
    for data in cases:
        co = zlib.compressobj(wbits=-15)
        stream = co.compress(data) + co.flush()
        assert deflate.decompress(stream) == data


def test_cli_m_deflate(tmp_path: Path) -> None:
    src = tmp_path / "x.bin"
    src.write_bytes(b"hello deflate")
    arch = tmp_path / "x.adf"
    dest = tmp_path / "out"
    assert cli.main(["compress", str(src), "-m", "deflate", "-o", str(arch)]) == 0
    blob = arch.read_bytes()
    assert blob[5] == 1
    assert cli.main(["decompress", str(arch), "-o", str(dest)]) == 0
    assert (dest / "x.bin").read_bytes() == b"hello deflate"


def test_compress_without_method(tmp_path: Path) -> None:
    src = tmp_path / "y.bin"
    data = b"same as deflate flag"
    src.write_bytes(data)
    a1 = tmp_path / "a1.adf"
    a2 = tmp_path / "a2.adf"
    d1 = tmp_path / "d1"
    d2 = tmp_path / "d2"
    assert cli.main(["compress", str(src), "-o", str(a1)]) == 0
    assert cli.main(["compress", str(src), "-m", "deflate", "-o", str(a2)]) == 0
    assert a1.read_bytes()[5] == 1
    assert a2.read_bytes()[5] == 1
    assert cli.main(["decompress", str(a1), "-o", str(d1)]) == 0
    assert cli.main(["decompress", str(a2), "-o", str(d2)]) == 0
    assert (d1 / "y.bin").read_bytes() == data
    assert (d2 / "y.bin").read_bytes() == data


def test_random_size_bound(tmp_path: Path) -> None:
    for i, data in enumerate((random.Random(0).randbytes(65536), b"\x00" * 1_048_577)):
        src = tmp_path / f"b{i}.bin"
        src.write_bytes(data)
        arch = tmp_path / f"b{i}.adf"
        assert cli.main(["compress", str(src), "-m", "deflate", "-o", str(arch)]) == 0
        header = 20 + len(src.name.encode())
        limit = len(data) + 5 * math.ceil(len(data) / 65535) + header + 64
        assert arch.stat().st_size <= limit


def test_fibonacci_frequencies_roundtrip(tmp_path: Path) -> None:
    fib = [1, 1]
    while len(fib) < 20:
        fib.append(fib[-1] + fib[-2])
    parts = [bytes([i]) * fib[i] for i in range(20)]
    data = b"".join(parts)
    src = tmp_path / "fib.bin"
    src.write_bytes(data)
    arch = tmp_path / "fib.adf"
    dest = tmp_path / "out"
    assert cli.main(["compress", str(src), "-o", str(arch)]) == 0
    assert cli.main(["decompress", str(arch), "-o", str(dest)]) == 0
    assert (dest / "fib.bin").read_bytes() == data
    raw = arch.read_bytes()
    name_len = int.from_bytes(raw[6:8], "little")
    payload = raw[20 + name_len :]
    assert deflate.decompress(payload) == data
    assert zlib.decompress(payload, wbits=-15) == data
