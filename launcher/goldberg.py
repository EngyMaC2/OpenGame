"""Goldberg Steam emulator discovery and installation."""

from __future__ import annotations

import logging
import os
import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable

from .config import AppConfig, Game
from .errors import PrepareError, ToolNotFoundError
from .utils import same_content

logger = logging.getLogger(__name__)

DLLS_BY_ARCH: dict[str, tuple[str, ...]] = {
    "x64": ("steam_api64.dll", "steamclient64.dll"),
    "x86": ("steam_api.dll", "steamclient.dll"),
}
ARCH_FOLDERS: dict[str, set[str]] = {
    "x64": {"x64", "win64", "64", "amd64"},
    "x86": {"x86", "win32", "32"},
}

_MACHINE_X64 = 0x8664
_MACHINE_X86 = 0x014C
_MACHINE_ARM64 = 0xAA64


@dataclass
class GoldbergReport:
    architecture: str
    installed_dlls: list[str] = field(default_factory=list)
    created_dlls: list[str] = field(default_factory=list)
    backed_up_dlls: list[str] = field(default_factory=list)
    created_files: list[str] = field(default_factory=list)
    backed_up_files: list[str] = field(default_factory=list)
    created_dirs: list[str] = field(default_factory=list)


def _pe_machine(path: Path) -> int | None:
    try:
        with path.open("rb") as handle:
            if handle.read(2) != b"MZ":
                return None
            handle.seek(0x3C)
            offset_bytes = handle.read(4)
            if len(offset_bytes) != 4:
                return None
            offset = int.from_bytes(offset_bytes, "little")
            handle.seek(offset)
            if handle.read(4) != b"PE\0\0":
                return None
            machine_bytes = handle.read(2)
            if len(machine_bytes) != 2:
                return None
            return int.from_bytes(machine_bytes, "little")
    except (OSError, ValueError):
        return None


def detect_architecture(game_dir: str | os.PathLike[str], exe_name: str) -> str:
    """Return ``x64`` or ``x86`` using the PE header, then existing DLLs."""

    game_dir = Path(game_dir)
    exe_path = game_dir / exe_name
    machine = _pe_machine(exe_path)
    if machine == _MACHINE_X64:
        return "x64"
    if machine == _MACHINE_X86:
        return "x86"
    if machine == _MACHINE_ARM64:
        logger.warning(
            "%s: обнаружена ARM64-версия. Goldberg обычно поддерживает x86/x64; пробую x64.",
            exe_name,
        )
        return "x64"

    if (game_dir / "steam_api64.dll").is_file():
        return "x64"
    if (game_dir / "steam_api.dll").is_file():
        return "x86"

    logger.debug(
        "%s: не удалось определить разрядность (нет PE-заголовка и steam_api DLL). Использую x64.",
        exe_name,
    )
    return "x64"


def _score_dll(path: Path, arch: str) -> tuple[int, int, int, int, float]:
    parts = {part.lower() for part in path.parts}
    is_release = 1 if "release" in parts else 0
    is_debug = 1 if "debug" in parts else 0
    in_arch_folder = 1 if path.parent.name.lower() in ARCH_FOLDERS.get(arch, set()) else 0
    try:
        mtime = path.stat().st_mtime
    except OSError:
        mtime = 0.0
    return (is_release, -is_debug, in_arch_folder, -len(path.parts), mtime)


def find_dll(root: str | os.PathLike[str], filename: str, arch: str = "x64") -> Path | None:
    """Find the best copy of *filename* below *root*."""

    root = Path(root)
    if not root.is_dir():
        return None
    wanted = filename.lower()
    candidates: list[Path] = []
    try:
        for path in root.rglob("*"):
            try:
                if path.is_file() and path.name.lower() == wanted:
                    candidates.append(path)
            except OSError:
                continue
    except OSError as exc:
        raise ToolNotFoundError(f"Не удалось прочитать папку Goldberg {root}: {exc}") from exc

    if not candidates:
        return None
    return max(candidates, key=lambda item: _score_dll(item, arch))


def find_goldberg_dlls(root: str | os.PathLike[str], arch: str) -> dict[str, Path]:
    """Return target filename -> source path for the requested architecture."""

    root = Path(root)
    if not root.exists():
        raise ToolNotFoundError(
            f"Папка Goldberg не найдена: {root}. "
            "Проверьте параметр 'goldberg_dir' в config.json "
            "(ожидается папка вида D:\\OPENGAME\\goldberg_emulator-master)."
        )
    if not root.is_dir():
        raise ToolNotFoundError(f"Путь к Goldberg не является папкой: {root}.")

    names = DLLS_BY_ARCH.get(arch, DLLS_BY_ARCH["x64"])
    found: dict[str, Path] = {}
    for name in names:
        path = find_dll(root, name, arch)
        if path is not None:
            found[name] = path

    required = names[0]
    if required not in found:
        raise ToolNotFoundError(
            f"В папке Goldberg {root} не найден {required} для архитектуры {arch}. "
            "Соберите эмулятор (Release, x64/x86) или укажите другой 'goldberg_dir'. "
            f"Ожидались файлы: {', '.join(names)}."
        )
    return found


def _copy_file(source: Path, destination: Path) -> None:
    try:
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, destination)
    except PermissionError as exc:
        raise PrepareError(
            f"Нет прав на запись в {destination.parent}. "
            "Закройте игру и Steam, проверьте антивирус и повторите попытку."
        ) from exc
    except OSError as exc:
        raise PrepareError(f"Не удалось скопировать {source} -> {destination}: {exc}") from exc


def _write_text(path: Path, text: str) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")
    except PermissionError as exc:
        raise PrepareError(
            f"Нет прав на запись в {path.parent}. Закройте игру и Steam и повторите попытку."
        ) from exc
    except OSError as exc:
        raise PrepareError(f"Не удалось записать {path}: {exc}") from exc


def _is_generated_appid(path: Path, app_id: int) -> bool:
    try:
        return path.read_text(encoding="utf-8", errors="replace").strip() == str(app_id)
    except OSError:
        return False


def _is_generated_offline(path: Path) -> bool:
    try:
        return not path.read_bytes().strip()
    except OSError:
        return False


def install_goldberg(
    game: Game,
    config: AppConfig,
    backup_root: Path,
    known_created_dlls: Iterable[str] = (),
    known_created_files: Iterable[str] = (),
) -> GoldbergReport:
    """Copy Goldberg DLLs into the game and create the local Steam config.

    ``known_created_*`` lists files that a previous prepare run created. They
    are not treated as user originals on a repeated prepare.
    """

    if not game.game_dir.is_dir():
        raise PrepareError(f"Папка игры не найдена: {game.game_dir}")

    known_dlls = set(known_created_dlls)
    known_files = set(known_created_files)
    arch = detect_architecture(game.game_dir, game.exe)
    dlls = find_goldberg_dlls(config.goldberg_dir, arch)
    report = GoldbergReport(architecture=arch)
    original_dir = backup_root / "original"

    for target_name, source in dlls.items():
        target = game.game_dir / target_name
        original = original_dir / target_name
        if target.exists():
            if not original.exists():
                if target_name in known_dlls:
                    logger.debug("%s создан предыдущим запуском, бэкап не нужен.", target_name)
                elif same_content(target, source):
                    logger.warning(
                        "%s уже совпадает с Goldberg, оригинальный бэкап не создан.", target_name
                    )
                else:
                    _copy_file(target, original)
                    report.backed_up_dlls.append(target_name)
                    logger.info("Бэкап оригинального %s: %s", target_name, original)
            else:
                logger.debug("Бэкап %s уже существует: %s", target_name, original)
        else:
            report.created_dlls.append(target_name)

        _copy_file(source, target)
        report.installed_dlls.append(target_name)
        logger.info("Установлен Goldberg %s (архитектура %s).", target_name, arch)

    appid_path = game.game_dir / "steam_appid.txt"
    appid_backup = original_dir / "steam_appid.txt"
    if appid_path.exists() and not appid_backup.exists():
        if "steam_appid.txt" in known_files or _is_generated_appid(appid_path, game.app_id):
            report.created_files.append("steam_appid.txt")
            logger.debug("steam_appid.txt создан лаунчером, бэкап не нужен.")
        else:
            _copy_file(appid_path, appid_backup)
            report.backed_up_files.append("steam_appid.txt")
    elif not appid_path.exists():
        report.created_files.append("steam_appid.txt")
    _write_text(appid_path, f"{game.app_id}\n")
    logger.info("Создан steam_appid.txt с AppID %s.", game.app_id)

    settings_dir = game.game_dir / "steam_settings"
    settings_existed = settings_dir.is_dir()
    try:
        settings_dir.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise PrepareError(f"Не удалось создать папку {settings_dir}: {exc}") from exc
    if not settings_existed:
        report.created_dirs.append("steam_settings")

    offline_path = settings_dir / "offline.txt"
    offline_backup = original_dir / "steam_settings" / "offline.txt"
    if offline_path.exists() and not offline_backup.exists():
        if "steam_settings/offline.txt" in known_files or _is_generated_offline(offline_path):
            report.created_files.append("steam_settings/offline.txt")
            logger.debug("offline.txt создан лаунчером, бэкап не нужен.")
        else:
            _copy_file(offline_path, offline_backup)
            report.backed_up_files.append("steam_settings/offline.txt")
    elif not offline_path.exists():
        report.created_files.append("steam_settings/offline.txt")
    _write_text(offline_path, "")
    logger.info("Создан %s (офлайн-режим Goldberg).", offline_path)

    return report
