"""Small shared helpers."""

from __future__ import annotations

import hashlib
import os
import re
from datetime import datetime
from pathlib import Path

_WINDOWS_DRIVE = re.compile(r"^[A-Za-z]:[\\/]")
_PERCENT_VAR = re.compile(r"%([^%]+)%")


def expand_path(value: str | os.PathLike[str], base_dir: str | os.PathLike[str]) -> Path:
    """Expand environment variables and resolve relative paths against *base_dir*.

    Windows drive paths are kept verbatim even when the code runs on POSIX so
    that a config written on Windows can still be inspected (and rejected with
    a clear error) on another platform.
    """

    text = str(value).strip()
    text = _PERCENT_VAR.sub(lambda m: os.environ.get(m.group(1), m.group(0)), text)
    text = os.path.expandvars(os.path.expanduser(text))
    if _WINDOWS_DRIVE.match(text):
        return Path(text)
    path = Path(text)
    if not path.is_absolute():
        path = Path(base_dir) / path
    return path


def is_windows_drive_path(value: str | os.PathLike[str]) -> bool:
    return bool(_WINDOWS_DRIVE.match(str(value).strip()))


def slugify(name: str) -> str:
    """Return a stable, filesystem-safe directory name for a game."""

    slug = re.sub(r"[^0-9A-Za-z._-]+", "_", name).strip("._-") or "game"
    digest = hashlib.sha1(name.encode("utf-8")).hexdigest()[:8]
    return f"{slug[:48]}-{digest}"


def sha256_file(path: str | os.PathLike[str], chunk_size: int = 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(chunk_size), b""):
            digest.update(chunk)
    return digest.hexdigest()


def same_content(first: str | os.PathLike[str], second: str | os.PathLike[str]) -> bool:
    try:
        first_path, second_path = Path(first), Path(second)
        if not first_path.is_file() or not second_path.is_file():
            return False
        if first_path.stat().st_size != second_path.stat().st_size:
            return False
        return sha256_file(first_path) == sha256_file(second_path)
    except OSError:
        return False


def timestamp() -> str:
    return datetime.now().strftime("%Y%m%d-%H%M%S")


def unique_path(directory: Path, filename: str) -> Path:
    """Return a non-existing path inside *directory* based on *filename*."""

    candidate = directory / filename
    if not candidate.exists():
        return candidate
    stem = candidate.stem
    suffix = candidate.suffix
    for counter in range(1, 10_000):
        candidate = directory / f"{stem}.{counter}{suffix}"
        if not candidate.exists():
            return candidate
    raise OSError(f"Не удалось подобрать свободное имя файла в {directory}")


def human_size(size: int) -> str:
    value = float(size)
    for unit in ("Б", "КБ", "МБ", "ГБ", "ТБ"):
        if value < 1024 or unit == "ТБ":
            return f"{value:.0f} {unit}" if unit == "Б" else f"{value:.1f} {unit}"
        value /= 1024
    return f"{size} Б"
