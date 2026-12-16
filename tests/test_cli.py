import io
from pathlib import Path

from archiver import cli, container


def _run(argv: list[str], *, cwd: Path | None = None) -> tuple[int, str, str]:
    stdout = io.StringIO()
    stderr = io.StringIO()
    old_cwd = Path.cwd()
    try:
        if cwd is not None:
            import os

            os.chdir(cwd)
        code = cli.main(argv, stdout=stdout, stderr=stderr)
    finally:
        if cwd is not None:
            import os

            os.chdir(old_cwd)
    return code, stdout.getvalue(), stderr.getvalue()


def test_compress_and_decompress_store(tmp_path: Path) -> None:
    src = tmp_path / "sub" / "a.txt"
    src.parent.mkdir()
    src.write_bytes(b"Hi")
    out = tmp_path / "out.adf"
    dest = tmp_path / "dir"
    code, _, err = _run(
        ["compress", str(src), "-m", "store", "-o", str(out)],
        cwd=tmp_path,
    )
    assert code == 0, err
    code, _, err = _run(["decompress", str(out), "-o", str(dest)], cwd=tmp_path)
    assert code == 0, err
    assert (dest / "a.txt").read_bytes() == b"Hi"


def test_default_archive_name(tmp_path: Path) -> None:
    cases = [
        ("dir/a.txt", "a.adf"),
        ("a.tar.gz", "a.tar.adf"),
        ("README", "README.adf"),
        (".bashrc", ".bashrc.adf"),
    ]
    for rel, expected in cases:
        src = tmp_path / rel
        src.parent.mkdir(parents=True, exist_ok=True)
        src.write_bytes(b"x")
        code, _, err = _run(
            ["compress", str(src), "-m", "store"],
            cwd=tmp_path,
        )
        assert code == 0, err
        assert (tmp_path / expected).is_file(), expected


def test_default_decompress_dir(tmp_path: Path) -> None:
    src = tmp_path / "n.txt"
    src.write_bytes(b"ab")
    arch = tmp_path / "n.adf"
    assert (
        _run(["compress", str(src), "-m", "store", "-o", str(arch)], cwd=tmp_path)[0]
        == 0
    )
    src.unlink()
    code, _, err = _run(["decompress", str(arch)], cwd=tmp_path)
    assert code == 0, err
    assert (tmp_path / "n.txt").read_bytes() == b"ab"


def test_missing_input(tmp_path: Path) -> None:
    code, _, err = _run(["compress", "missing.bin", "-m", "store"], cwd=tmp_path)
    assert code == 2
    lines = [ln for ln in err.splitlines() if ln.strip()]
    assert len(lines) == 1
    assert lines[0].startswith("error: ")
    assert "Traceback" not in err


def test_no_force_keeps_target(tmp_path: Path) -> None:
    src = tmp_path / "a.txt"
    src.write_bytes(b"NEW")
    target = tmp_path / "a.adf"
    target.write_bytes(b"OLD")
    code, _, err = _run(
        ["compress", str(src), "-m", "store", "-o", str(target)],
        cwd=tmp_path,
    )
    assert code == 2
    assert err.strip().startswith("error: ")
    assert target.read_bytes() == b"OLD"


def test_force_overwrites(tmp_path: Path) -> None:
    src = tmp_path / "a.txt"
    src.write_bytes(b"NEW")
    target = tmp_path / "a.adf"
    target.write_bytes(b"OLD")
    code, _, err = _run(
        ["compress", str(src), "-m", "store", "-o", str(target), "--force"],
        cwd=tmp_path,
    )
    assert code == 0, err
    assert target.read_bytes() != b"OLD"
    name, data = container.read_store(target)
    assert name == "a.txt"
    assert data == b"NEW"


def test_unknown_method(tmp_path: Path) -> None:
    src = tmp_path / "a.bin"
    src.write_bytes(b"1")
    for method in ("lzma", "nope"):
        out = tmp_path / f"{method}.adf"
        code, _, err = _run(
            ["compress", str(src), "-m", method, "-o", str(out)],
            cwd=tmp_path,
        )
        assert code == 1
        assert "error: " in err
        assert not out.exists()


def test_bad_magic_cli(tmp_path: Path) -> None:
    arch = tmp_path / "bad.adf"
    arch.write_bytes(b"XXXX" + b"\x00" * 20)
    dest = tmp_path / "out"
    dest.mkdir()
    code, _, err = _run(["decompress", str(arch), "-o", str(dest)], cwd=tmp_path)
    assert code == 3
    assert err.strip().startswith("error: ")
    assert list(dest.iterdir()) == []


def test_restore_cyrillic_name(tmp_path: Path) -> None:
    src = tmp_path / "файл.txt"
    src.write_bytes(b"data")
    arch = tmp_path / "c.adf"
    dest = tmp_path / "out"
    assert (
        _run(
            ["compress", str(src), "-m", "store", "-o", str(arch)],
            cwd=tmp_path,
        )[0]
        == 0
    )
    code, _, err = _run(["decompress", str(arch), "-o", str(dest)], cwd=tmp_path)
    assert code == 0, err
    assert (dest / "файл.txt").read_bytes() == b"data"
