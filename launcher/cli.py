"""Command-line interface: ``python -m launcher <command>``."""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from . import __version__
from .config import AppConfig, Game, find_game, load_config, load_games
from .errors import ConfigError, LauncherError, ToolNotFoundError
from .goldberg import find_goldberg_dlls
from .logging_setup import setup_logging
from .runner import (
    BulkResult,
    is_prepared,
    prepare_all,
    prepare_game,
    restore_all,
    restore_game,
    run_all,
    run_game,
    strip_game,
)
from .steamless import find_steamless_cli

logger = logging.getLogger(__name__)


def _configure_streams() -> None:
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            try:
                reconfigure(errors="replace")
            except (AttributeError, ValueError, OSError, TypeError):
                pass


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m launcher",
        description="OpenGame Launcher — офлайн-запуск принадлежащих вам игр Steam.",
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=None,
        metavar="PATH",
        help="Путь к config.json (по умолчанию launcher/config.json).",
    )
    parser.add_argument("-v", "--verbose", action="store_true", help="Подробный вывод в консоль.")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")

    sub = parser.add_subparsers(dest="command", required=True, metavar="КОМАНДА")

    sub.add_parser("list", help="Показать игры из games.json.")

    prepare = sub.add_parser("prepare", help="Подготовить игру: бэкап, Goldberg, Steamless.")
    prepare.add_argument("name", nargs="+", metavar="ИМЯ", help="Имя игры (можно без кавычек).")
    prepare.add_argument("--force", action="store_true", help="Повторно запустить Steamless.")
    prepare.add_argument(
        "--full-offline",
        action="store_true",
        help="Дополнительно создать offline/disable-флаги Goldberg.",
    )
    prepare.add_argument(
        "--bypass",
        action="store_true",
        help="Скопировать Steam API Check Bypass DLL из config.json.",
    )

    strip = sub.add_parser(
        "strip",
        help="Полная офлайн-очистка: Steamless, Goldberg, offline/disable-флаги.",
    )
    strip.add_argument("name", nargs="+", metavar="ИМЯ", help="Имя игры (можно без кавычек).")
    strip.add_argument("--force", action="store_true", help="Повторно запустить Steamless.")
    strip.add_argument(
        "--bypass",
        action="store_true",
        help="Скопировать Steam API Check Bypass DLL из config.json.",
    )

    run = sub.add_parser("run", help="Запустить подготовленную игру.")
    run.add_argument("name", nargs="+", metavar="ИМЯ", help="Имя игры (можно без кавычек).")
    run.add_argument("--wait", action="store_true", help="Ждать завершения игры.")

    restore = sub.add_parser("restore", help="Вернуть оригинальные DLL и EXE из бэкапа.")
    restore.add_argument("name", nargs="+", metavar="ИМЯ", help="Имя игры (можно без кавычек).")

    prepare_all_cmd = sub.add_parser("prepare-all", help="Подготовить все игры из games.json.")
    prepare_all_cmd.add_argument("--force", action="store_true", help="Повторно запустить Steamless.")

    run_all_cmd = sub.add_parser("run-all", help="Запустить все подготовленные игры.")
    run_all_cmd.add_argument("--wait", action="store_true", help="Запускать игры по очереди и ждать.")

    sub.add_parser("restore-all", help="Восстановить все игры из games.json.")
    sub.add_parser("doctor", help="Проверить конфигурацию, Steamless и Goldberg.")
    sub.add_parser("gui", help="Открыть простой графический интерфейс (Tkinter).")

    return parser


def _print_games(config: AppConfig, games: list[Game], verbose: bool = False) -> None:
    if not games:
        print(f"Список игр пуст. Добавьте игры в {config.games_file}.")
        return

    rows: list[list[str]] = []
    for index, game in enumerate(games, start=1):
        rows.append(
            [
                str(index),
                game.name,
                str(game.app_id),
                game.engine,
                "да" if is_prepared(config, game) else "нет",
                "да" if game.use_steamless else "нет",
                "да" if game.use_goldberg else "нет",
            ]
        )

    headers = ["#", "Имя", "AppID", "Движок", "Подготовлена", "Steamless", "Goldberg"]
    widths = [
        max(len(headers[column]), *(len(row[column]) for row in rows))
        for column in range(len(headers))
    ]
    line = "  ".join(header.ljust(width) for header, width in zip(headers, widths))
    print(f"Игры из {config.games_file}:")
    print(line)
    print("-" * len(line))
    for row in rows:
        print("  ".join(value.ljust(width) for value, width in zip(row, widths)))
        if verbose:
            print(f"    {games[int(row[0]) - 1].game_dir}")


def _resolve_game(games: list[Game], name_parts: list[str]) -> Game:
    return find_game(games, " ".join(name_parts))


def _print_bulk(title: str, results: list[BulkResult]) -> int:
    print(title)
    if not results:
        print("Нет игр для обработки.")
        return 0
    for result in results:
        status = "OK  " if result.ok else "FAIL"
        print(f"  [{status}] {result.game.name}: {result.message}")
    failed = sum(1 for result in results if not result.ok)
    print(f"Итого: успешно {len(results) - failed}, с ошибками {failed}.")
    return 0 if failed == 0 else 1


def cmd_list(config: AppConfig, args: argparse.Namespace) -> int:
    games = load_games(config.games_file)
    _print_games(config, games, verbose=args.verbose)
    return 0


def cmd_prepare(config: AppConfig, args: argparse.Namespace) -> int:
    games = load_games(config.games_file)
    game = _resolve_game(games, args.name)
    manifest = prepare_game(
        config,
        game,
        force=args.force,
        full_offline=args.full_offline,
        apply_bypass=args.bypass,
    )
    print(
        f"[OK] Игра '{game.name}' подготовлена. "
        f"Архитектура: {manifest['architecture']}, "
        f"EXE распакован: {'да' if manifest['exe_unpacked'] else 'нет'}, "
        f"бэкап: {config.backup_dir}."
    )
    return 0


def cmd_strip(config: AppConfig, args: argparse.Namespace) -> int:
    games = load_games(config.games_file)
    game = _resolve_game(games, args.name)
    manifest = strip_game(
        config,
        game,
        force=args.force,
        apply_bypass=args.bypass,
    )
    settings = Path(manifest["game_dir"]) / "steam_settings"
    print(
        f"[OK] Игра '{game.name}' полностью переведена в офлайн-режим. "
        f"EXE распакован: {'да' if manifest['exe_unpacked'] else 'нет'}, "
        f"DLL: {', '.join(manifest['installed_dlls']) or 'нет'}, "
        f"флаги: {settings}."
    )
    if not manifest.get("use_steamless"):
        print("  [WARN] Steamless отключён (use_steamless=false), .exe не распаковывался.")
    if manifest.get("steam_api_bypass"):
        print(f"  [OK] Steam API Check Bypass: {manifest['steam_api_bypass']}.")
    return 0


def cmd_run(config: AppConfig, args: argparse.Namespace) -> int:
    games = load_games(config.games_file)
    game = _resolve_game(games, args.name)
    process = run_game(config, game, wait=args.wait)
    if not args.wait:
        print(f"[OK] Игра '{game.name}' запущена (PID {getattr(process, 'pid', '?')}).")
    else:
        print(f"[OK] Игра '{game.name}' завершилась (код {process.returncode}).")
    return 0


def cmd_restore(config: AppConfig, args: argparse.Namespace) -> int:
    games = load_games(config.games_file)
    game = _resolve_game(games, args.name)
    report = restore_game(config, game)
    print(
        f"[OK] Игра '{game.name}' восстановлена. "
        f"EXE: {'да' if report['restored_exe'] else 'нет'}, "
        f"DLL: {len(report['restored_dlls'])}, файлов: {len(report['restored_files'])}."
    )
    for warning in report["warnings"]:
        print(f"  [WARN] {warning}")
    return 0


def cmd_prepare_all(config: AppConfig, args: argparse.Namespace) -> int:
    games = load_games(config.games_file)
    return _print_bulk("Подготовка всех игр:", prepare_all(config, games, force=args.force))


def cmd_run_all(config: AppConfig, args: argparse.Namespace) -> int:
    games = load_games(config.games_file)
    return _print_bulk("Запуск всех игр:", run_all(config, games, wait=args.wait))


def cmd_restore_all(config: AppConfig, args: argparse.Namespace) -> int:
    games = load_games(config.games_file)
    return _print_bulk("Восстановление всех игр:", restore_all(config, games))


def cmd_doctor(config: AppConfig, args: argparse.Namespace) -> int:
    ok = True

    def report(status: str, message: str) -> None:
        print(f"[{status}] {message}")

    print(f"Конфигурация: {config.config_path}")
    for label, path in (
        ("Steamless", config.steamless_dir),
        ("Goldberg", config.goldberg_dir),
        ("Бэкапы", config.backup_dir),
        ("Логи", config.log_dir),
    ):
        if path.exists():
            report("OK", f"{label}: {path}")
        elif label in ("Steamless", "Goldberg"):
            report("FAIL", f"{label}: папка не найдена — {path}")
            ok = False
        else:
            report("WARN", f"{label}: папка ещё не создана — {path} (появится при работе)")

    try:
        cli = find_steamless_cli(config.steamless_dir)
        report("OK", f"Steamless CLI: {cli}")
    except ToolNotFoundError as exc:
        report("FAIL", str(exc))
        ok = False

    for arch in ("x64", "x86"):
        try:
            dlls = find_goldberg_dlls(config.goldberg_dir, arch)
            report("OK", f"Goldberg {arch}: {', '.join(str(path) for path in dlls.values())}")
        except ToolNotFoundError as exc:
            status = "FAIL" if arch == "x64" else "WARN"
            report(status, str(exc))
            if arch == "x64":
                ok = False

    if config.steam_api_bypass_dll is not None:
        if config.steam_api_bypass_dll.is_file():
            report(
                "OK",
                f"Steam API Check Bypass: {config.steam_api_bypass_dll} "
                f"(как {config.steam_api_bypass_name})",
            )
        else:
            report(
                "WARN",
                f"Steam API Check Bypass не найден: {config.steam_api_bypass_dll} "
                "(strip --bypass будет недоступен)",
            )

    try:
        games = load_games(config.games_file)
        report("OK", f"games.json: {len(games)} игр(ы)")
        for game in games:
            prepared = is_prepared(config, game)
            status = "OK" if prepared else "WARN"
            report(status, f"{game.name}: {'подготовлена' if prepared else 'не подготовлена'}")
    except ConfigError as exc:
        report("FAIL", str(exc))
        ok = False

    return 0 if ok else 1


def cmd_gui(config: AppConfig, args: argparse.Namespace) -> int:
    from .gui import run_gui

    return run_gui(config)


def main(argv: list[str] | None = None) -> int:
    _configure_streams()
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        config = load_config(args.config)
    except ConfigError as exc:
        print(f"Ошибка конфигурации: {exc}", file=sys.stderr)
        return 2

    setup_logging(config.log_dir, verbose=args.verbose)
    logger.debug("OpenGame Launcher %s; конфигурация: %s", __version__, config.config_path)

    handlers = {
        "list": cmd_list,
        "prepare": cmd_prepare,
        "strip": cmd_strip,
        "run": cmd_run,
        "restore": cmd_restore,
        "prepare-all": cmd_prepare_all,
        "run-all": cmd_run_all,
        "restore-all": cmd_restore_all,
        "doctor": cmd_doctor,
        "gui": cmd_gui,
    }
    handler = handlers.get(args.command)
    if handler is None:  # pragma: no cover - argparse prevents this
        parser.error(f"Неизвестная команда: {args.command}")

    try:
        return handler(config, args)
    except KeyboardInterrupt:
        logger.warning("Операция прервана пользователем.")
        return 130
    except LauncherError as exc:
        logger.error("%s", exc)
        return 1
    except OSError as exc:
        logger.error("Ошибка файловой системы: %s", exc)
        return 1
    except Exception:  # noqa: BLE001 - top-level CLI guard
        logger.exception("Непредвиденная ошибка.")
        return 1


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
