"""Locate and run Steamless CLI to remove the SteamStub wrapper."""

from __future__ import annotations

import logging
import os
import re
import subprocess
import time
from pathlib import Path

from .errors import SteamlessError, ToolNotFoundError

logger = logging.getLogger(__name__)

CLI_NAMES = {"steamless.cli.exe", "steamless.cli"}
_NET_VERSION = re.compile(r"net(\d+)(?:\.(\d+))?", re.IGNORECASE)


def _net_version(path: Path) -> tuple[int, int]:
    for part in path.parts:
        match = _NET_VERSION.search(part)
        if match:
            return int(match.group(1)), int(match.group(2) or 0)
    return 0, 0


def _score(path: Path) -> tuple[int, int, tuple[int, int], int, float]:
    parts = {part.lower() for part in path.parts}
    is_release = 1 if "release" in parts else 0
    is_debug = 1 if "debug" in parts else 0
    try:
        mtime = path.stat().st_mtime
    except OSError:
        mtime = 0.0
    # Prefer Release builds, newer target frameworks, then shorter paths.
    return (is_release, -is_debug, _net_version(path), -len(path.parts), mtime)


def find_steamless_cli(root: str | os.PathLike[str]) -> Path:
    """Recursively locate Steamless.CLI.exe inside *root*.

    Steamless build layouts differ between versions, so the whole tree is
    scanned and the best Release build is selected.
    """

    root = Path(root)
    if root.is_file() and root.name.lower() in CLI_NAMES:
        return root
    if not root.exists():
        raise ToolNotFoundError(
            f"Папка Steamless не найдена: {root}. "
            "Проверьте параметр 'steamless_dir' в config.json "
            "(ожидается папка вида D:\\OPENGAME\\Steamless-master)."
        )
    if not root.is_dir():
        raise ToolNotFoundError(f"Путь к Steamless не является папкой: {root}.")

    candidates: list[Path] = []
    try:
        for path in root.rglob("*"):
            try:
                if path.is_file() and path.name.lower() in CLI_NAMES:
                    candidates.append(path)
            except OSError:
                continue
    except OSError as exc:
        raise ToolNotFoundError(f"Не удалось прочитать папку Steamless {root}: {exc}") from exc

    if not candidates:
        raise ToolNotFoundError(
            f"В папке {root} не найден Steamless.CLI.exe. "
            "Соберите Steamless (dotnet build -c Release) или укажите другой 'steamless_dir'. "
            "Обычно файл лежит в Steamless.CLI\\bin\\Release\\net8.0\\Steamless.CLI.exe."
        )

    best = max(candidates, key=_score)
    logger.debug("Найден Steamless CLI: %s (кандидатов: %d)", best, len(candidates))
    return best


def find_unpacked_output(target: Path, since: float | None = None) -> Path | None:
    """Find the file Steamless produced next to *target*.

    Different Steamless versions use ``name.unpacked.exe`` or
    ``name_unpacked.exe``, and a ``.bak`` suffix shifts the stem, so several
    naming patterns are checked.
    """

    parent = target.parent
    if not parent.is_dir():
        return None

    candidates: set[Path] = {
        parent / f"{target.name}.unpacked.exe",
        parent / f"{target.name}_unpacked.exe",
        parent / f"{target.stem}.unpacked.exe",
        parent / f"{target.stem}_unpacked.exe",
    }
    for pattern in ("*.unpacked.exe", "*_unpacked.exe"):
        try:
            candidates.update(parent.glob(pattern))
        except OSError:
            continue

    target_resolved = target.resolve(strict=False)
    found: list[Path] = []
    for candidate in candidates:
        try:
            if not candidate.is_file() or candidate.resolve(strict=False) == target_resolved:
                continue
            if since is not None and candidate.stat().st_mtime < since - 2:
                continue
            found.append(candidate)
        except OSError:
            continue

    if not found:
        return None
    return max(found, key=lambda item: item.stat().st_mtime)


def _tail(text: str | bytes | None, limit: int = 1500) -> str:
    if not text:
        return ""
    if isinstance(text, bytes):
        text = text.decode("utf-8", errors="replace")
    text = text.strip()
    return text if len(text) <= limit else "..." + text[-limit:]


def _creation_flags() -> int:
    if os.name == "nt":
        return getattr(subprocess, "CREATE_NO_WINDOW", 0)
    return 0


def run_steamless(
    steamless_exe: str | os.PathLike[str],
    target_exe: str | os.PathLike[str],
    timeout: int = 180,
) -> Path | None:
    """Run Steamless on *target_exe* and return the unpacked file, if created.

    A non-zero exit code usually means the executable is not protected by
    SteamStub; that is not an error for the launcher and is only logged.
    """

    steamless_exe = Path(steamless_exe)
    target_exe = Path(target_exe)
    if not steamless_exe.is_file():
        raise SteamlessError(f"Steamless.CLI.exe не найден: {steamless_exe}")
    if not target_exe.is_file():
        raise SteamlessError(f"Файл игры для распаковки не найден: {target_exe}")

    command = [str(steamless_exe), str(target_exe)]
    logger.info("Запуск Steamless: %s", " ".join(f'"{part}"' for part in command))
    started = time.time()

    try:
        completed = subprocess.run(
            command,
            cwd=str(target_exe.parent),
            capture_output=True,
            text=True,
            timeout=timeout,
            creationflags=_creation_flags(),
        )
    except subprocess.TimeoutExpired:
        logger.warning(
            "Steamless не завершился за %s секунд. Файл не распакован, продолжаю с оригиналом.",
            timeout,
        )
        return None
    except FileNotFoundError as exc:
        raise SteamlessError(
            f"Не удалось запустить Steamless: {steamless_exe}. Проверьте, что файл существует."
        ) from exc
    except PermissionError as exc:
        logger.warning("Нет прав на запуск Steamless (%s): %s", steamless_exe, exc)
        return None
    except OSError as exc:
        logger.warning("Ошибка запуска Steamless (%s): %s", steamless_exe, exc)
        return None

    stdout = _tail(getattr(completed, "stdout", ""))
    stderr = _tail(getattr(completed, "stderr", ""))
    if stdout:
        logger.debug("Steamless stdout: %s", stdout)
    if stderr:
        logger.debug("Steamless stderr: %s", stderr)

    returncode = getattr(completed, "returncode", None)
    if returncode not in (0, None):
        logger.warning(
            "Steamless завершился с кодом %s. Это нормально, если .exe не защищён SteamStub. %s",
            returncode,
            f"stderr: {stderr}" if stderr else "",
        )
    else:
        logger.debug("Steamless завершился успешно.")

    output = find_unpacked_output(target_exe, since=started)
    if output is None:
        logger.warning(
            "Steamless не создал распакованный файл для %s. "
            "Использую оригинальный .exe (игра может быть не защищена или уже распакована).",
            target_exe.name,
        )
    else:
        logger.info("Steamless создал распакованный файл: %s", output)
    return output
