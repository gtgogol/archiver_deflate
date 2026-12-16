"""Формат архива ADF1 (AGENTS.md §5)."""

from __future__ import annotations

import os
import struct
from pathlib import Path

from archiver.checksum import crc32
from archiver.deflate import DeflateError
from archiver.deflate import compress as deflate_compress
from archiver.deflate import decompress as deflate_decompress

MAGIC = b"ADF1"
VERSION = 1
METHOD_STORE = 0
METHOD_DEFLATE = 1


class ArchiveError(Exception):
    """Повреждённый или неподдерживаемый архив (код CLI 3)."""


def sanitize_name(name: str) -> str:
    """Очистка имени из архива (AGENTS.md §6)."""
    if "\x00" in name:
        raise ArchiveError("имя содержит NUL")
    parts = name.replace("\\", "/").split("/")
    parts = [p for p in parts if p not in ("", ".", "..")]
    if not parts:
        raise ArchiveError("недопустимое имя файла")
    cleaned = parts[-1]
    if cleaned in ("", ".", "..") or "\x00" in cleaned:
        raise ArchiveError("недопустимое имя файла")
    return cleaned


def _write(
    path: Path | str, *, name: str, data: bytes, method: int, payload: bytes
) -> None:
    name_bytes = name.encode("utf-8")
    if not (1 <= len(name_bytes) <= 1024):
        raise ArchiveError("некорректная длина имени")
    header = (
        MAGIC
        + bytes([VERSION, method])
        + struct.pack("<H", len(name_bytes))
        + name_bytes
        + struct.pack("<Q", len(data))
        + struct.pack("<I", crc32(data))
    )
    Path(path).write_bytes(header + payload)


def write_store(path: Path | str, *, name: str, data: bytes) -> None:
    """Записать store-архив (method 0)."""
    _write(path, name=name, data=data, method=METHOD_STORE, payload=data)


def write_deflate(path: Path | str, *, name: str, data: bytes) -> None:
    """Записать deflate-архив (method 1), payload — сырой RFC 1951."""
    _write(
        path,
        name=name,
        data=data,
        method=METHOD_DEFLATE,
        payload=deflate_compress(data),
    )


def _parse_header(blob: bytes) -> tuple[str, int, int, int, bytes]:
    """Вернуть (name, method, orig_size, crc, payload)."""
    if len(blob) < 8:
        raise ArchiveError("обрезанный заголовок")
    if blob[:4] != MAGIC:
        raise ArchiveError("неверная сигнатура")
    version = blob[4]
    method = blob[5]
    if version != VERSION:
        raise ArchiveError("неподдерживаемая версия")
    if method not in (METHOD_STORE, METHOD_DEFLATE):
        raise ArchiveError("неизвестный метод")
    name_len = struct.unpack_from("<H", blob, 6)[0]
    if not (1 <= name_len <= 1024):
        raise ArchiveError("некорректная длина имени")
    need = 20 + name_len
    if len(blob) < need:
        raise ArchiveError("обрезанный заголовок")
    try:
        name = blob[8 : 8 + name_len].decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ArchiveError("битое имя") from exc
    orig_size = struct.unpack_from("<Q", blob, 8 + name_len)[0]
    stored_crc = struct.unpack_from("<I", blob, 16 + name_len)[0]
    payload = blob[need:]
    return name, method, orig_size, stored_crc, payload


def read_info(path: Path | str) -> tuple[str, int, int, int]:
    """Заголовок без распаковки: имя, orig_size, len(payload), crc32."""
    blob = Path(path).read_bytes()
    name, _method, orig_size, stored_crc, payload = _parse_header(blob)
    return name, orig_size, len(payload), stored_crc


def read_archive(path: Path | str) -> tuple[str, bytes]:
    """Прочитать архив store/deflate: очищенное имя и исходные байты."""
    blob = Path(path).read_bytes()
    name, method, orig_size, stored_crc, payload = _parse_header(blob)
    if method == METHOD_STORE:
        if len(payload) != orig_size:
            raise ArchiveError("несовпадение размера")
        data = payload
    else:
        try:
            data = deflate_decompress(payload)
        except DeflateError as exc:
            raise ArchiveError(str(exc)) from exc
    if len(data) != orig_size:
        raise ArchiveError("несовпадение размера")
    if crc32(data) != stored_crc:
        raise ArchiveError("несовпадение CRC32")
    return sanitize_name(name), data


def read_store(path: Path | str) -> tuple[str, bytes]:
    """Прочитать store-архив: имя и исходные байты."""
    blob = Path(path).read_bytes()
    name, method, orig_size, stored_crc, payload = _parse_header(blob)
    if method != METHOD_STORE:
        raise ArchiveError("ожидался метод store")
    if len(payload) != orig_size:
        raise ArchiveError("несовпадение размера")
    if crc32(payload) != stored_crc:
        raise ArchiveError("несовпадение CRC32")
    return sanitize_name(name), payload


def unpack(
    archive: Path | str,
    dest_dir: Path | str,
    *,
    force: bool = False,
) -> Path:
    """Распаковать во временный файл и атомарно заменить цель."""
    dest_dir = Path(dest_dir)
    dest_dir.mkdir(parents=True, exist_ok=True)
    name, data = read_archive(archive)
    dest_root = dest_dir.resolve()
    target = (dest_dir / name).resolve()
    if dest_root not in target.parents:
        raise ArchiveError("путь вне каталога назначения")
    if target.exists() and not force:
        raise FileExistsError(str(target))
    tmp = dest_dir / f".{name}.adf.tmp"
    try:
        tmp.write_bytes(data)
        if dest_root not in tmp.resolve().parents:
            raise ArchiveError("путь вне каталога назначения")
        os.replace(tmp, target)
    except Exception:
        tmp.unlink(missing_ok=True)
        raise
    return target


def unpack_store(
    archive: Path | str,
    dest_dir: Path | str,
    *,
    force: bool = False,
) -> Path:
    return unpack(archive, dest_dir, force=force)
