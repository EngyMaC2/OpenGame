"""Prepare, run and restore games using Steamless and Goldberg."""

from __future__ import annotations

import json
import logging
import os
import shutil
import subprocess
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable

from .config import AppConfig, Game
from .errors import LauncherError, NotPreparedError, PrepareError
from .goldberg import detect_architecture, install_goldberg
from .steamless import find_steamless_cli, run_steamless
from .utils import same_content, slugify, timestamp, unique_path

logger = logging.getLogger(__name__)

MANIFEST_NAME = "manifest.json"
MANIFEST_SCHEMA = 1


@dataclass
class BulkResult:
    game: Game
    ok: bool
    message: str


def game_backup_dir(config: AppConfig, game: Game) -> Path:
    return config.backup_dir / slugify(game.name)


def manifest_path(config: AppConfig, game: Game) -> Path:
    return game_backup_dir(config, game) / MANIFEST_NAME


def _load_manifest(
    config: AppConfig, game: Game, *, required: bool = False
) -> dict[str, Any] | None:
    path = manifest_path(config, game)
    if not path.is_file():
        if required:
            raise NotPreparedError(
                f"Игра '{game.name}' не подготовлена (нет {path}). "
                f'Выполните: python -m launcher prepare "{game.name}"'
            )
        return None
    try:
        with path.open("r", encoding="utf-8-sig") as handle:
            data = json.load(handle)
    except json.JSONDecodeError as exc:
        raise PrepareError(f"Манифест {path} повреждён: {exc}") from exc
    except OSError as exc:
        raise PrepareError(f"Не удалось прочитать манифест {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise PrepareError(f"Манифест {path} должен содержать JSON-объект.")
    return data


def _write_manifest(config: AppConfig, game: Game, manifest: dict[str, Any]) -> None:
    path = manifest_path(config, game)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_name(path.name + ".tmp")
        with temporary.open("w", encoding="utf-8", newline="\n") as handle:
            json.dump(manifest, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        os.replace(temporary, path)
    except OSError as exc:
        raise PrepareError(f"Не удалось записать манифест {path}: {exc}") from exc


def is_prepared(config: AppConfig, game: Game) -> bool:
    try:
        manifest = _load_manifest(config, game)
    except PrepareError as exc:
        logger.warning("%s", exc)
        return False
    if not manifest or not manifest.get("prepared"):
        return False
    exe_path = Path(manifest.get("game_dir") or game.game_dir) / str(manifest.get("exe") or game.exe)
    return exe_path.is_file()


def _resolve_exe(game: Game) -> Path:
    if not game.game_dir.is_dir():
        raise PrepareError(
            f"Папка игры не найдена: {game.game_dir}. Проверьте 'game_dir' в games.json."
        )
    candidate = game.exe_path
    if candidate.is_file():
        return candidate
    parent = candidate.parent
    if parent.is_dir():
        try:
            for path in parent.iterdir():
                if path.is_file() and path.name.casefold() == candidate.name.casefold():
                    logger.info("Найден .exe с другим регистром: %s", path.name)
                    return path
        except OSError as exc:
            raise PrepareError(f"Не удалось прочитать папку игры {parent}: {exc}") from exc
    raise PrepareError(
        f"Исполняемый файл '{game.exe}' не найден в {game.game_dir}. "
        "Проверьте поле 'exe' в games.json."
    )


def _backup_copy(source: Path, destination: Path) -> None:
    try:
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, destination)
    except PermissionError as exc:
        raise PrepareError(
            f"Нет прав на запись в {destination.parent}. Закройте игру и Steam, проверьте антивирус."
        ) from exc
    except OSError as exc:
        raise PrepareError(f"Не удалось скопировать {source} -> {destination}: {exc}") from exc


def _preserve_file(path: Path, backup_root: Path, reason: str) -> Path:
    destination_dir = backup_root / "replaced" / f"{timestamp()}-{reason}"
    try:
        destination_dir.mkdir(parents=True, exist_ok=True)
        destination = unique_path(destination_dir, path.name)
        shutil.move(str(path), str(destination))
    except OSError as exc:
        raise PrepareError(f"Не удалось сохранить {path} перед заменой: {exc}") from exc
    logger.info("Сохранена копия %s: %s", path.name, destination)
    return destination


def _copy_into_place(source: Path, destination: Path, backup_root: Path, reason: str) -> None:
    if destination.exists() and not same_content(source, destination):
        _preserve_file(destination, backup_root, reason)
    try:
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, destination)
    except PermissionError as exc:
        raise PrepareError(
            f"Нет прав на запись в {destination.parent}. Закройте игру и Steam, проверьте антивирус."
        ) from exc
    except OSError as exc:
        raise PrepareError(f"Не удалось скопировать {source} -> {destination}: {exc}") from exc


def _replace_with(source: Path, destination: Path, backup_root: Path, reason: str) -> None:
    if destination.exists():
        if same_content(source, destination):
            try:
                destination.unlink()
            except OSError as exc:
                raise PrepareError(f"Не удалось заменить {destination}: {exc}") from exc
        else:
            _preserve_file(destination, backup_root, reason)
    try:
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(source), str(destination))
    except OSError as exc:
        raise PrepareError(f"Не удалось переместить {source} -> {destination}: {exc}") from exc


def _write_empty_file(path: Path) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("", encoding="utf-8", newline="\n")
    except PermissionError as exc:
        raise PrepareError(
            f"Нет прав на запись в {path.parent}. Закройте игру и Steam и повторите попытку."
        ) from exc
    except OSError as exc:
        raise PrepareError(f"Не удалось записать {path}: {exc}") from exc


def _ensure_empty_flag_file(
    path: Path,
    relative: str,
    original_dir: Path,
    created_files: list[str],
    original_files: list[str],
) -> None:
    """Create an empty Goldberg flag file, backing up any user version first."""

    backup = original_dir / relative
    if path.exists():
        if relative in created_files:
            pass
        elif backup.exists():
            pass
        else:
            try:
                has_content = bool(path.read_bytes().strip())
            except OSError as exc:
                raise PrepareError(f"Не удалось прочитать {path}: {exc}") from exc
            if has_content:
                _backup_copy(path, backup)
                original_files.append(f"original/{relative}")
                logger.info("Бэкап существующего %s: %s", relative, backup)
            else:
                created_files.append(relative)
    else:
        created_files.append(relative)
    _write_empty_file(path)


def _install_bypass(
    config: AppConfig,
    game_dir: Path,
    original_dir: Path,
    backup_root: Path,
    installed_dlls: list[str],
    original_dlls: list[str],
    created_dlls: list[str],
) -> str:
    source = config.steam_api_bypass_dll
    if source is None:
        raise PrepareError(
            "Steam API Check Bypass не настроен: укажите путь к DLL в "
            "'steam_api_bypass_dll' внутри config.json."
        )
    if not source.is_file():
        raise PrepareError(f"Файл Steam API Check Bypass не найден: {source}")

    target_name = config.steam_api_bypass_name
    target = game_dir / target_name
    original = original_dir / target_name
    if target.exists():
        if not original.exists():
            if same_content(target, source):
                logger.debug("%s уже совпадает с bypass DLL, бэкап не нужен.", target_name)
            else:
                _backup_copy(target, original)
                relative = f"original/{target_name}"
                if relative not in original_dlls:
                    original_dlls.append(relative)
                logger.info("Бэкап существующего %s: %s", target_name, original)
    elif target_name not in created_dlls:
        created_dlls.append(target_name)

    _copy_into_place(source, target, backup_root, "strip-bypass")
    if target_name not in installed_dlls:
        installed_dlls.append(target_name)
    logger.info("Установлен Steam API Check Bypass: %s -> %s", source.name, target)
    return target_name


def _union(first: Iterable[str], second: Iterable[str]) -> list[str]:
    result = list(first)
    for item in second:
        if item not in result:
            result.append(item)
    return result


def _discover_original_backups(original_dir: Path) -> tuple[list[str], list[str]]:
    """Recover backup lists from disk, so a lost manifest does not break restore."""

    dlls: list[str] = []
    files: list[str] = []
    if original_dir.is_dir():
        try:
            for path in sorted(original_dir.glob("*.dll")):
                if path.is_file():
                    dlls.append(f"original/{path.name}")
        except OSError:
            pass
    for relative in ("steam_appid.txt", "steam_settings/offline.txt"):
        if (original_dir / relative).is_file():
            files.append(f"original/{relative}")
    return dlls, files


def prepare_game(
    config: AppConfig,
    game: Game,
    force: bool = False,
    *,
    full_offline: bool = False,
    apply_bypass: bool = False,
) -> dict[str, Any]:
    """Install Goldberg, create local Steam config and optionally unwrap the EXE.

    ``full_offline`` additionally creates ``disable_networking.txt`` and
    ``disable_overlay.txt``. ``apply_bypass`` copies the configured Steam API
    Check Bypass DLL into the game directory.
    """

    logger.info("=== Подготовка игры '%s' ===", game.name)
    exe_path = _resolve_exe(game)
    exe_rel = exe_path.relative_to(game.game_dir).as_posix()

    backup_root = game_backup_dir(config, game)
    original_dir = backup_root / "original"
    try:
        original_dir.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise PrepareError(f"Не удалось создать папку бэкапов {original_dir}: {exc}") from exc

    try:
        old_manifest = _load_manifest(config, game)
    except PrepareError as exc:
        logger.warning("%s. Считаю игру неподготовленной.", exc)
        old_manifest = None
    old_prepared = bool(old_manifest and old_manifest.get("prepared"))

    unpacked = bool(old_prepared and old_manifest.get("exe_unpacked") and exe_path.is_file())

    steamless_exe: Path | None = None
    if game.use_steamless and (force or not unpacked):
        steamless_exe = find_steamless_cli(config.steamless_dir)

    bak_path = exe_path.with_name(exe_path.name + ".bak")
    original_exe = original_dir / exe_path.name
    if not original_exe.exists():
        if bak_path.exists():
            _backup_copy(bak_path, original_exe)
            logger.info("Оригинальный .exe сохранён в бэкап из %s.", bak_path.name)
        else:
            _backup_copy(exe_path, original_exe)
            logger.info("Бэкап оригинального .exe: %s", original_exe)
    else:
        logger.debug("Бэкап оригинального .exe уже существует: %s", original_exe)

    installed_dlls = list(old_manifest.get("installed_dlls", [])) if old_prepared else []
    discovered_dlls, discovered_files = _discover_original_backups(original_dir)
    original_dlls = _union(
        discovered_dlls, list(old_manifest.get("original_dlls", [])) if old_manifest else []
    )
    original_files = _union(
        discovered_files, list(old_manifest.get("original_files", [])) if old_manifest else []
    )
    created_dlls = list(old_manifest.get("created_dlls", [])) if old_prepared else []
    created_files = list(old_manifest.get("created_files", [])) if old_prepared else []
    created_dirs = list(old_manifest.get("created_dirs", [])) if old_prepared else []
    architecture = old_manifest.get("architecture") if old_manifest else None
    notes: list[str] = []

    if game.use_goldberg:
        report = install_goldberg(
            game,
            config,
            backup_root,
            known_created_dlls=created_dlls,
            known_created_files=created_files,
        )
        architecture = report.architecture
        installed_dlls = _union(installed_dlls, report.installed_dlls)
        original_dlls = _union(original_dlls, [f"original/{name}" for name in report.backed_up_dlls])
        original_files = _union(original_files, [f"original/{name}" for name in report.backed_up_files])
        created_dlls = _union(created_dlls, report.created_dlls)
        created_files = _union(created_files, report.created_files)
        created_dirs = _union(created_dirs, report.created_dirs)
    else:
        logger.info("Goldberg отключён для '%s' (use_goldberg=false).", game.name)

    if full_offline:
        if not game.use_goldberg:
            raise PrepareError(
                "Полная офлайн-очистка требует use_goldberg=true: "
                "без Goldberg файлы disable_networking.txt/disable_overlay.txt не применяются."
            )
        for relative in (
            "steam_settings/offline.txt",
            "steam_settings/disable_networking.txt",
            "steam_settings/disable_overlay.txt",
        ):
            _ensure_empty_flag_file(
                game.game_dir / relative,
                relative,
                original_dir,
                created_files,
                original_files,
            )
        logger.info(
            "Созданы флаги полного офлайн-режима: offline.txt, "
            "disable_networking.txt, disable_overlay.txt."
        )

    bypass_name: str | None = None
    if apply_bypass:
        if not game.use_goldberg:
            raise PrepareError(
                "Steam API Check Bypass требует use_goldberg=true: "
                "сначала нужен установленный Goldberg."
            )
        bypass_name = _install_bypass(
            config,
            game.game_dir,
            original_dir,
            backup_root,
            installed_dlls,
            original_dlls,
            created_dlls,
        )
    elif old_prepared and old_manifest:
        bypass_name = old_manifest.get("steam_api_bypass")

    if game.use_steamless:
        if unpacked and not force:
            logger.info(
                "EXE уже распакован ранее, Steamless пропущен. Используйте --force для повторной распаковки."
            )
        else:
            if steamless_exe is None:  # pragma: no cover - guarded by the preflight above
                raise PrepareError("Steamless не найден, хотя требуется для этой игры.")
            if not bak_path.exists():
                _replace_with(exe_path, bak_path, backup_root, "prepare")
                logger.info("Оригинальный .exe переименован в %s.", bak_path.name)
            target = bak_path if bak_path.exists() else exe_path
            output = run_steamless(steamless_exe, target, timeout=config.steamless_timeout)
            if output is not None:
                _replace_with(output, exe_path, backup_root, "prepare")
                unpacked = True
                logger.info("Распакованный .exe установлен как основной: %s", exe_path.name)
            else:
                if not exe_path.exists():
                    _copy_into_place(bak_path, exe_path, backup_root, "prepare")
                unpacked = False
                note = "Steamless не создал распакованный файл; используется оригинальный .exe."
                notes.append(note)
                logger.warning(note)
    else:
        logger.info("Steamless отключён для '%s' (use_steamless=false).", game.name)
        if old_prepared and old_manifest.get("exe_unpacked"):
            notes.append("EXE был распакован ранее; для возврата оригинала используйте restore.")

    now = datetime.now().isoformat(timespec="seconds")
    if steamless_exe is not None:
        steamless_path_value = str(steamless_exe)
    elif old_prepared and old_manifest:
        steamless_path_value = old_manifest.get("steamless_exe")
    else:
        steamless_path_value = None
    manifest: dict[str, Any] = {
        "schema": MANIFEST_SCHEMA,
        "prepared": True,
        "name": game.name,
        "game_dir": str(game.game_dir),
        "exe": exe_rel,
        "app_id": game.app_id,
        "engine": game.engine,
        "architecture": architecture or detect_architecture(game.game_dir, game.exe),
        "use_steamless": game.use_steamless,
        "use_goldberg": game.use_goldberg,
        "full_offline": full_offline
        or bool(old_prepared and old_manifest and old_manifest.get("full_offline")),
        "steam_api_bypass": bypass_name,
        "steamless_exe": steamless_path_value,
        "exe_unpacked": unpacked,
        "original_exe_backup": f"original/{exe_path.name}",
        "original_dlls": original_dlls,
        "original_files": original_files,
        "installed_dlls": installed_dlls,
        "created_dlls": created_dlls,
        "created_files": created_files,
        "created_dirs": created_dirs,
        "prepared_at": old_manifest.get("prepared_at") if old_prepared else now,
        "updated_at": now,
        "notes": notes,
    }
    _write_manifest(config, game, manifest)
    logger.info(
        "Игра '%s' подготовлена. Архитектура: %s, EXE распакован: %s, DLL: %s, "
        "полный офлайн: %s.",
        game.name,
        manifest["architecture"],
        "да" if unpacked else "нет",
        ", ".join(installed_dlls) if installed_dlls else "нет",
        "да" if manifest["full_offline"] else "нет",
    )
    return manifest


def strip_game(
    config: AppConfig,
    game: Game,
    *,
    force: bool = False,
    apply_bypass: bool = False,
) -> dict[str, Any]:
    """Fully strip Steam dependencies: Steamless, Goldberg, offline flags."""

    logger.info("=== Полная очистка от Steam: '%s' ===", game.name)
    if not game.use_goldberg:
        raise PrepareError(
            "strip требует use_goldberg=true: иначе нельзя заменить Steam API "
            "и включить офлайн-флаги."
        )
    if not game.use_steamless:
        logger.warning(
            "use_steamless=false: Steamless не будет запущен, .exe останется без распаковки."
        )
    if apply_bypass:
        if config.steam_api_bypass_dll is None:
            raise PrepareError(
                "Steam API Check Bypass не настроен: укажите путь к DLL в "
                "'steam_api_bypass_dll' внутри config.json."
            )
        if not config.steam_api_bypass_dll.is_file():
            raise PrepareError(
                f"Файл Steam API Check Bypass не найден: {config.steam_api_bypass_dll}"
            )
    manifest = prepare_game(
        config,
        game,
        force=force,
        full_offline=True,
        apply_bypass=apply_bypass,
    )
    logger.info(
        "Игра '%s' переведена в полный офлайн-режим: Steamless=%s, Goldberg=%s, "
        "offline.txt/disable_networking.txt/disable_overlay.txt=да.",
        game.name,
        "да" if manifest.get("use_steamless") else "нет",
        "да" if manifest.get("use_goldberg") else "нет",
    )
    return manifest


def restore_game(config: AppConfig, game: Game) -> dict[str, Any]:
    """Restore original EXE/DLL files from the backup directory."""

    logger.info("=== Восстановление игры '%s' ===", game.name)
    manifest = _load_manifest(config, game, required=True)
    assert manifest is not None
    if not manifest.get("prepared"):
        raise NotPreparedError(f"Игра '{game.name}' уже восстановлена (манифест не активен).")

    game_dir = Path(manifest.get("game_dir") or game.game_dir)
    if not game_dir.is_dir():
        raise PrepareError(f"Папка игры не найдена: {game_dir}")

    backup_root = game_backup_dir(config, game)
    report: dict[str, Any] = {
        "restored_exe": False,
        "restored_dlls": [],
        "restored_files": [],
        "removed_installed": [],
        "removed_created": [],
        "warnings": [],
    }

    exe_rel = str(manifest.get("exe") or game.exe)
    exe_path = game_dir / exe_rel
    original_exe_rel = manifest.get("original_exe_backup")
    original_exe: Path | None = None
    if original_exe_rel:
        original_exe = backup_root / str(original_exe_rel)
        if original_exe.is_file():
            _copy_into_place(original_exe, exe_path, backup_root, "restore")
            report["restored_exe"] = True
            logger.info("Оригинальный .exe восстановлен: %s", exe_path.name)
        else:
            message = f"Бэкап оригинального .exe не найден: {original_exe}"
            report["warnings"].append(message)
            logger.warning(message)
    else:
        message = "В манифесте не указан бэкап оригинального .exe."
        report["warnings"].append(message)
        logger.warning(message)

    restored_relative: set[str] = set()
    for key, target_list in (("original_dlls", "restored_dlls"), ("original_files", "restored_files")):
        for relative in manifest.get(key, []):
            relative_path = Path(str(relative))
            if relative_path.parts and relative_path.parts[0].lower() == "original":
                destination_relative = Path(*relative_path.parts[1:])
            else:
                destination_relative = Path(relative_path.name)
            source = backup_root / relative_path
            destination = game_dir / destination_relative
            if source.is_file():
                _copy_into_place(source, destination, backup_root, "restore")
                restored_relative.add(destination_relative.as_posix())
                report[target_list].append(destination_relative.as_posix())
                logger.info("Восстановлен файл: %s", destination_relative.as_posix())
            else:
                message = f"Файл бэкапа не найден: {source}"
                report["warnings"].append(message)
                logger.warning(message)

    original_dll_names = {Path(str(item)).name for item in manifest.get("original_dlls", [])}
    for name in manifest.get("installed_dlls", []):
        if name in original_dll_names:
            continue
        target = game_dir / name
        if target.exists():
            _preserve_file(target, backup_root, "restore-removed")
            report["removed_installed"].append(name)
            logger.info("Удалён установленный лаунчером DLL %s (копия сохранена).", name)

    created_files = [str(item).replace("\\", "/") for item in manifest.get("created_files", [])]
    for relative in created_files:
        if relative in restored_relative:
            continue
        path = game_dir / relative
        if path.exists():
            _preserve_file(path, backup_root, "restore-removed")
            report["removed_created"].append(relative)
            logger.info("Удалён созданный лаунчером файл %s (копия сохранена).", relative)

    created_dirs = {str(item).replace("\\", "/") for item in manifest.get("created_dirs", [])}
    if "steam_settings/offline.txt" in created_files:
        created_dirs.add("steam_settings")
    for relative in sorted(created_dirs, key=lambda item: item.count("/"), reverse=True):
        path = game_dir / relative
        try:
            if path.is_dir() and not any(path.iterdir()):
                path.rmdir()
                logger.debug("Удалена пустая папка %s.", path)
        except OSError as exc:
            logger.warning("Не удалось удалить папку %s: %s", path, exc)

    bak_path = exe_path.with_name(exe_path.name + ".bak")
    if bak_path.exists():
        if original_exe is not None and original_exe.is_file() and same_content(bak_path, original_exe):
            try:
                bak_path.unlink()
                logger.info("Удалён дубликат %s (оригинал сохранён в бэкапе).", bak_path.name)
            except OSError as exc:
                logger.warning("Не удалось удалить %s: %s", bak_path, exc)
        else:
            _preserve_file(bak_path, backup_root, "restore-removed")
            logger.info("Файл %s сохранён в бэкапе и удалён из папки игры.", bak_path.name)

    now = datetime.now().isoformat(timespec="seconds")
    manifest["prepared"] = False
    if report["restored_exe"]:
        manifest["exe_unpacked"] = False
    manifest["restored_at"] = now
    manifest["updated_at"] = now
    manifest["last_restore"] = report
    _write_manifest(config, game, manifest)
    logger.info("Игра '%s' восстановлена из бэкапа.", game.name)
    return report


def run_game(config: AppConfig, game: Game, wait: bool = False) -> subprocess.Popen:
    """Start a prepared game with its working directory and Steam AppID env."""

    if not is_prepared(config, game):
        raise NotPreparedError(
            f"Игра '{game.name}' не подготовлена. "
            f'Сначала выполните: python -m launcher prepare "{game.name}"'
        )

    manifest = _load_manifest(config, game, required=True)
    assert manifest is not None
    game_dir = Path(manifest.get("game_dir") or game.game_dir)
    exe_path = game_dir / str(manifest.get("exe") or game.exe)
    if not exe_path.is_file():
        raise NotPreparedError(
            f"Исполняемый файл не найден: {exe_path}. Повторите prepare."
        )

    environment = os.environ.copy()
    app_id = str(manifest.get("app_id", game.app_id))
    environment["SteamAppId"] = app_id
    environment["SteamGameId"] = app_id

    logger.info("Запуск '%s': %s (рабочая папка: %s, AppID: %s)", game.name, exe_path, game_dir, app_id)
    try:
        process = subprocess.Popen([str(exe_path)], cwd=str(game_dir), env=environment)
    except FileNotFoundError as exc:
        raise PrepareError(f"Не удалось запустить {exe_path}: файл не найден.") from exc
    except PermissionError as exc:
        raise PrepareError(f"Нет прав на запуск {exe_path}: {exc}") from exc
    except OSError as exc:
        raise PrepareError(f"Не удалось запустить {exe_path}: {exc}") from exc

    if wait:
        logger.info("Ожидание завершения игры (PID %s)...", getattr(process, "pid", "?"))
        returncode = process.wait()
        logger.info("Игра '%s' завершилась с кодом %s.", game.name, returncode)
    else:
        logger.info("Игра '%s' запущена в фоне (PID %s).", game.name, getattr(process, "pid", "?"))
    return process


def prepare_all(config: AppConfig, games: Iterable[Game], force: bool = False) -> list[BulkResult]:
    results: list[BulkResult] = []
    for game in games:
        try:
            prepare_game(config, game, force=force)
            results.append(BulkResult(game, True, "подготовлена"))
        except (LauncherError, OSError) as exc:
            logger.error("Не удалось подготовить '%s': %s", game.name, exc)
            results.append(BulkResult(game, False, str(exc)))
    return results


def run_all(config: AppConfig, games: Iterable[Game], wait: bool = False) -> list[BulkResult]:
    results: list[BulkResult] = []
    for game in games:
        try:
            process = run_game(config, game, wait=wait)
            results.append(BulkResult(game, True, f"PID {getattr(process, 'pid', '?')}"))
        except (LauncherError, OSError) as exc:
            logger.error("Не удалось запустить '%s': %s", game.name, exc)
            results.append(BulkResult(game, False, str(exc)))
    return results


def restore_all(config: AppConfig, games: Iterable[Game]) -> list[BulkResult]:
    results: list[BulkResult] = []
    for game in games:
        try:
            restore_game(config, game)
            results.append(BulkResult(game, True, "восстановлена"))
        except (LauncherError, OSError) as exc:
            logger.error("Не удалось восстановить '%s': %s", game.name, exc)
            results.append(BulkResult(game, False, str(exc)))
    return results
