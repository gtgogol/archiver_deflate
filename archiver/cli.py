"""CLI архиватора: compress / decompress."""

from __future__ import annotations

import argparse
import os
import sys
import traceback
from collections.abc import Sequence
from pathlib import Path
from typing import TextIO

from archiver import container

_USAGE = (
    "python -m archiver compress <input> [-m store|deflate] [-o <archive>] [--force]\n"
    "python -m archiver decompress <archive> [-o <dir>] [--force]"
)


def _error(stderr: TextIO, message: str, *, usage: bool = False) -> None:
    if usage:
        stderr.write(_USAGE + "\n")
    stderr.write(f"error: {message}\n")
    if os.environ.get("ARCHIVER_DEBUG") == "1":
        traceback.print_exc(file=stderr)


def _default_archive_name(src: Path) -> Path:
    return Path(f"{src.stem}.adf")


def _cmd_compress(args: argparse.Namespace, stderr: TextIO) -> int:
    src = Path(args.input)
    if not src.is_file():
        _error(stderr, f"нет файла или он не читается: {src}")
        return 2
    method = args.method or "deflate"
    if method not in ("store", "deflate"):
        _error(stderr, f"неизвестный метод: {method}")
        return 1
    out = Path(args.output) if args.output else _default_archive_name(src)
    if out.exists() and not args.force:
        _error(stderr, f"файл уже существует: {out}")
        return 2
    if args.output and out.exists() and out.is_dir():
        _error(stderr, f"-o должен быть файлом: {out}")
        return 2
    try:
        data = src.read_bytes()
    except OSError as exc:
        _error(stderr, f"нет файла или он не читается: {exc}")
        return 2
    name = src.name
    try:
        if method == "store":
            container.write_store(out, name=name, data=data)
        else:
            container.write_deflate(out, name=name, data=data)
    except container.ArchiveError as exc:
        _error(stderr, str(exc))
        return 3
    except OSError as exc:
        _error(stderr, f"не удалось записать архив: {exc}")
        return 2
    except (ValueError, RuntimeError) as exc:  # сбой кодека, не битый вход
        _error(stderr, f"сбой сжатия: {exc}")
        return 4
    return 0


def _cmd_info(args: argparse.Namespace, stdout: TextIO, stderr: TextIO) -> int:
    arch = Path(args.archive)
    if not arch.is_file():
        _error(stderr, f"нет файла или он не читается: {arch}")
        return 2
    try:
        name, orig_size, payload_size, crc = container.read_info(arch)
    except container.ArchiveError as exc:
        _error(stderr, str(exc))
        return 3
    except OSError as exc:
        _error(stderr, f"нет файла или он не читается: {exc}")
        return 2
    stdout.write(f"name: {name}\n")
    stdout.write(f"orig_size: {orig_size}\n")
    stdout.write(f"compressed_size: {payload_size}\n")
    if payload_size:
        stdout.write(f"ratio: {orig_size / payload_size}\n")
    stdout.write(f"crc32: {crc:08x}\n")
    return 0


def _cmd_decompress(args: argparse.Namespace, stderr: TextIO) -> int:
    arch = Path(args.archive)
    if not arch.is_file():
        _error(stderr, f"нет файла или он не читается: {arch}")
        return 2
    dest = Path(args.output) if args.output else Path(".")
    if dest.exists() and dest.is_file():
        _error(stderr, f"-o должен быть каталогом: {dest}")
        return 2
    try:
        container.unpack(arch, dest, force=args.force)
    except FileExistsError as exc:
        _error(stderr, f"файл уже существует: {exc}")
        return 2
    except container.ArchiveError as exc:
        _error(stderr, str(exc))
        return 3
    except OSError as exc:
        _error(stderr, f"нет файла или он не читается: {exc}")
        return 2
    return 0


def main(
    argv: Sequence[str] | None = None,
    stdout: TextIO | None = None,
    stderr: TextIO | None = None,
) -> int:
    stdout = stdout or sys.stdout
    stderr = stderr or sys.stderr
    argv = list(sys.argv[1:] if argv is None else argv)

    parser = argparse.ArgumentParser(add_help=False)
    sub = parser.add_subparsers(dest="command")

    p_compress = sub.add_parser("compress", add_help=False)
    p_compress.add_argument("input", nargs="?")
    p_compress.add_argument("-m", dest="method", default=None)
    p_compress.add_argument("-o", dest="output", default=None)
    p_compress.add_argument("--force", action="store_true")

    p_decompress = sub.add_parser("decompress", add_help=False)
    p_decompress.add_argument("archive", nargs="?")
    p_decompress.add_argument("-o", dest="output", default=None)
    p_decompress.add_argument("--force", action="store_true")

    p_info = sub.add_parser("info", add_help=False)
    p_info.add_argument("archive", nargs="?")

    try:
        args, unknown = parser.parse_known_args(argv)
    except SystemExit:
        _error(stderr, "неверные аргументы", usage=True)
        return 1

    if unknown:
        _error(stderr, f"неизвестный флаг: {unknown[0]}", usage=True)
        return 1

    if args.command is None:
        _error(stderr, "не указана команда", usage=True)
        return 1

    if args.command == "compress":
        if not args.input:
            _error(stderr, "не передан путь к файлу", usage=True)
            return 1
        if args.method is not None and args.method not in ("store", "deflate"):
            _error(stderr, f"неизвестный метод: {args.method}")
            return 1
        return _cmd_compress(args, stderr)

    if args.command == "decompress":
        if not args.archive:
            _error(stderr, "не передан путь к архиву", usage=True)
            return 1
        return _cmd_decompress(args, stderr)

    if args.command == "info":
        if not args.archive:
            _error(stderr, "не передан путь к архиву", usage=True)
            return 1
        return _cmd_info(args, stdout, stderr)

    _error(stderr, "неизвестная команда", usage=True)
    return 1
