"""Automatic discovery of Steamless and Goldberg next to the launcher."""

from __future__ import annotations

import logging
import os
from pathlib import Path

from .config import AppConfig
from .errors import ToolNotFoundError
from .goldberg import find_goldberg_dlls
from .steamless import find_steamless_cli
from .utils import is_windows_drive_path

logger = logging.getLogger(__name__)


def _iter_directories(root: Path, max_depth: int = 3):
    stack: list[tuple[Path, int]] = [(root, 0)]
    while stack:
        current, depth = stack.pop()
        if depth > 0:
            yield current
        if depth >= max_depth:
            continue
        try:
            children = [
                item for item in current.iterdir() if item.is_dir() and not item.name.startswith(".")
            ]
        except OSError:
            continue
        for child in reversed(children):
            stack.append((child, depth + 1))


def _candidates(root: Path, needle: str) -> list[Path]:
    found = [
        directory
        for directory in _iter_directories(root)
        if needle in directory.name.casefold()
    ]
    return sorted(found, key=lambda path: (len(path.parts), str(path).casefold()))


def discover_steamless(root: str | Path) -> Path | None:
    """Find a directory below *root* that contains Steamless.CLI.exe."""

    for directory in _candidates(Path(root), "steamless"):
        try:
            cli = find_steamless_cli(directory)
        except ToolNotFoundError:
            continue
        logger.info("Steamless найден автоматически: %s (CLI: %s)", directory, cli)
        return directory
    return None


def discover_goldberg(root: str | Path) -> Path | None:
    """Find a directory below *root* that contains Goldberg Steam DLLs."""

    for directory in _candidates(Path(root), "goldberg"):
        for arch in ("x64", "x86"):
            try:
                find_goldberg_dlls(directory, arch)
            except ToolNotFoundError:
                continue
            logger.info("Goldberg найден автоматически: %s (%s)", directory, arch)
            return directory
    return None


def _steamless_ok(path: Path) -> bool:
    try:
        find_steamless_cli(path)
        return True
    except ToolNotFoundError:
        return False


def _goldberg_ok(path: Path) -> bool:
    for arch in ("x64", "x86"):
        try:
            find_goldberg_dlls(path, arch)
            return True
        except ToolNotFoundError:
            continue
    return False


def _relocated_runtime_dir(path: Path, project_root: Path, name: str) -> Path | None:
    if os.name != "nt" and is_windows_drive_path(path):
        return project_root / "launcher" / name
    if path.exists() or path.parent.exists():
        return None
    return project_root / "launcher" / name


def autodetect_config(config: AppConfig, project_root: str | Path) -> bool:
    """Fix stale tool/runtime paths in *config* using files near the project.

    Returns ``True`` when the config was changed and should be saved.
    """

    project_root = Path(project_root)
    changed = False

    if not _steamless_ok(config.steamless_dir):
        found = discover_steamless(project_root)
        if found is not None:
            config.steamless_dir = found
            changed = True

    if not _goldberg_ok(config.goldberg_dir):
        found = discover_goldberg(project_root)
        if found is not None:
            config.goldberg_dir = found
            changed = True

    for attribute, name in (("backup_dir", "backups"), ("log_dir", "logs")):
        current = getattr(config, attribute)
        replacement = _relocated_runtime_dir(current, project_root, name)
        if replacement is not None:
            setattr(config, attribute, replacement)
            changed = True
            logger.info("%s перемещён в %s", attribute, replacement)

    if not config.games_file.exists() and (
        (os.name != "nt" and is_windows_drive_path(config.games_file))
        or not config.games_file.parent.exists()
    ):
        config.games_file = project_root / "launcher" / "games.json"
        changed = True
        logger.info("games.json будет создан в %s", config.games_file)

    return changed
