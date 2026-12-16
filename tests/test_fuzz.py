import io
import random
from pathlib import Path

import pytest

from archiver import cli


@pytest.mark.parametrize("method", ["store", "deflate"])
def test_store_random_lengths(tmp_path: Path, method: str) -> None:
    rng = random.Random(1)
    lengths = list(range(4096))
    sample = [lengths[rng.randrange(len(lengths))] for _ in range(20)]
    sample.extend([0, 1, 255, 256, 257, 32768, 32769])
    for i, n in enumerate(sample):
        data = rng.randbytes(n) if n else b""
        src = tmp_path / f"f{i}.bin"
        src.write_bytes(data)
        arch = tmp_path / f"f{i}-{method}.adf"
        dest = tmp_path / f"out{i}-{method}"
        err = io.StringIO()
        assert (
            cli.main(
                ["compress", str(src), "-m", method, "-o", str(arch)],
                stderr=err,
            )
            == 0
        ), err.getvalue()
        assert (
            cli.main(
                ["decompress", str(arch), "-o", str(dest)],
                stderr=err,
            )
            == 0
        ), err.getvalue()
        assert (dest / src.name).read_bytes() == data
