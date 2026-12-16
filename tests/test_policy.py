from pathlib import Path

FORBIDDEN = ("zlib", "gzip", "bz2", "lzma")


def test_no_compression_imports() -> None:
    root = Path(__file__).resolve().parents[1] / "archiver"
    assert root.is_dir(), "пакет archiver отсутствует"
    for path in root.rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        for name in FORBIDDEN:
            assert f"import {name}" not in text, f"{path}: запрещённый import {name}"
            assert f"from {name} " not in text, f"{path}: запрещённый from {name}"
