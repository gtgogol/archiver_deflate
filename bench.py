"""Сравнение своего DEFLATE с gzip -9 и xz. Не входит в pytest."""

from __future__ import annotations

import random
import subprocess
import tempfile
import time
from pathlib import Path

from archiver import deflate


def _time_call(fn, rounds: int = 3) -> tuple[float, bytes]:
    out = b""
    best = float("inf")
    for _ in range(rounds):
        t0 = time.perf_counter()
        out = fn()
        best = min(best, time.perf_counter() - t0)
    return best, out


def _which(name: str) -> str:
    from shutil import which

    path = which(name)
    if path:
        return path
    for prefix in ("/opt/homebrew/bin", "/usr/local/bin", "/usr/bin"):
        candidate = Path(prefix) / name
        if candidate.is_file():
            return str(candidate)
    raise FileNotFoundError(name)


def _gzip9(data: bytes) -> bytes:
    return subprocess.check_output([_which("gzip"), "-9", "-c"], input=data)


def _xz(data: bytes) -> bytes:
    return subprocess.check_output([_which("xz"), "-c"], input=data)


def main() -> None:
    n = 1_048_576
    inputs = {
        "repeats": b"a" * n,
        "random": random.Random(0).randbytes(n),
        "mixed": (b"abc" * (n // 3 + 1))[:n],
    }
    print(
        f"{'input':<10} {'ours':>10} {'ours_s':>8} {'gzip-9':>10} {'gzip_s':>8} {'xz':>10} {'xz_s':>8}"
    )
    rows = []
    for name, data in inputs.items():
        t_ours, ours = _time_call(lambda d=data: deflate.compress(d))
        t_gz, gz = _time_call(lambda d=data: _gzip9(d))
        t_xz, xz = _time_call(lambda d=data: _xz(d))
        row = (name, len(ours), t_ours, len(gz), t_gz, len(xz), t_xz)
        rows.append(row)
        print(
            f"{name:<10} {len(ours):>10} {t_ours:>8.3f} {len(gz):>10} {t_gz:>8.3f} {len(xz):>10} {t_xz:>8.3f}"
        )

    # также через CLI для README-проверки
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        sample = root / "sample.bin"
        sample.write_bytes(inputs["mixed"])
        arch = root / "sample.adf"
        t0 = time.perf_counter()
        subprocess.check_call(
            [
                ".venv/bin/python",
                "-m",
                "archiver",
                "compress",
                str(sample),
                "-o",
                str(arch),
            ],
            cwd=Path(__file__).resolve().parent,
        )
        cli_t = time.perf_counter() - t0
        print(f"cli mixed archive={arch.stat().st_size} time={cli_t:.3f}s")

    # markdown table for copy-paste
    print("\n## Benchmark table (markdown)\n")
    print("| input | ours (bytes) | ours (s) | gzip -9 | gzip (s) | xz | xz (s) |")
    print("|---|---:|---:|---:|---:|---:|---:|")
    for name, o, ot, g, gt, x, xt in rows:
        print(f"| {name} | {o} | {ot:.3f} | {g} | {gt:.3f} | {x} | {xt:.3f} |")


if __name__ == "__main__":
    main()
