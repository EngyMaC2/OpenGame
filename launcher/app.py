"""Single-file friendly bootstrap for OpenGame Launcher."""

from __future__ import annotations

import logging
from pathlib import Path

from .autodetect import autodetect_config
from .config import AppConfig, append_game, load_config, load_games, save_config
from .errors import ConfigError, LauncherError
from .logging_setup import setup_logging
from .runner import (
    is_prepared,
    prepare_game,
    restore_game,
    run_game,
    strip_game,
)

logger = logging.getLogger(__name__)


def build_config(
    project_root: str | Path,
    config_path: str | Path | None = None,
) -> AppConfig:
    """Load config and automatically fix tool paths next to the project."""

    project_root = Path(project_root).resolve()
    config_path = (
        Path(config_path).expanduser()
        if config_path is not None
        else project_root / "launcher" / "config.json"
    )
    config = load_config(config_path)
    if autodetect_config(config, project_root):
        try:
            save_config(config)
            logger.info("config.json обновлён: %s", config.config_path)
        except LauncherError as exc:
            logger.warning("Не удалось сохранить config.json: %s", exc)
    return config


def _ask_yes_no(prompt: str, default: bool = True) -> bool:
    suffix = " [Y/n]" if default else " [y/N]"
    try:
        answer = input(f"{prompt}{suffix}: ").strip().lower()
    except EOFError:
        return default
    if not answer:
        return default
    return answer in {"y", "yes", "д", "да", "1"}


def _add_game_console(config: AppConfig) -> bool:
    try:
        raw_path = input("Путь к .exe игры: ").strip().strip('"')
    except EOFError:
        return False
    if not raw_path:
        return False

    exe_path = Path(raw_path).expanduser()
    if not exe_path.is_file():
        print(f"Файл не найден: {exe_path}")
        return False

    try:
        name = input(f"Название игры [{exe_path.stem}]: ").strip() or exe_path.stem
        raw_app_id = input("Steam AppID: ").strip()
    except EOFError:
        return False
    try:
        app_id = int(raw_app_id)
    except ValueError:
        print("AppID должен быть числом.")
        return False

    use_steamless = _ask_yes_no("Использовать Steamless?", True)
    use_goldberg = _ask_yes_no("Использовать Goldberg?", True)
    try:
        append_game(
            config,
            name=name,
            exe_path=exe_path,
            app_id=app_id,
            use_steamless=use_steamless,
            use_goldberg=use_goldberg,
        )
    except LauncherError as exc:
        print(f"Ошибка: {exc}")
        return False
    print("Игра добавлена.")
    return True


def run_console(config: AppConfig) -> int:
    """Fallback menu when Tkinter is not available."""

    print("OpenGame Launcher — консольный режим")
    while True:
        try:
            games = load_games(config.games_file)
        except LauncherError as exc:
            print(f"Ошибка списка игр: {exc}")
            return 1

        print()
        if not games:
            print(f"Список игр пуст ({config.games_file}).")
            if _ask_yes_no("Добавить игру сейчас?", True) and _add_game_console(config):
                continue
            return 0

        print("Доступные игры:")
        for index, game in enumerate(games, start=1):
            status = "подготовлена" if is_prepared(config, game) else "не подготовлена"
            print(f"  {index}. {game.name} [{status}, AppID {game.app_id}]")
        print("  0. Выход")

        try:
            choice = input("Выберите игру: ").strip()
        except EOFError:
            return 0
        if choice in {"", "0", "q", "выход"}:
            return 0
        try:
            index = int(choice)
        except ValueError:
            print("Введите номер игры.")
            continue
        if not 1 <= index <= len(games):
            print("Нет такой игры.")
            continue
        game = games[index - 1]

        print(f"\nИгра: {game.name}")
        print("  1. Подготовить и запустить")
        print("  2. Только подготовить")
        print("  3. Только запустить")
        print("  4. Восстановить оригиналы")
        print("  5. Полная очистка (strip)")
        print("  0. Назад")
        try:
            action = input("Действие: ").strip()
        except EOFError:
            return 0

        try:
            if action == "1":
                if not is_prepared(config, game):
                    prepare_game(config, game)
                process = run_game(config, game)
                print(f"Игра запущена (PID {getattr(process, 'pid', '?')}).")
            elif action == "2":
                prepare_game(config, game)
                print("Подготовка завершена.")
            elif action == "3":
                process = run_game(config, game)
                print(f"Игра запущена (PID {getattr(process, 'pid', '?')}).")
            elif action == "4":
                report = restore_game(config, game)
                print(
                    f"Восстановлено: EXE={'да' if report['restored_exe'] else 'нет'}, "
                    f"DLL={len(report['restored_dlls'])}."
                )
                for warning in report["warnings"]:
                    print(f"  [WARN] {warning}")
            elif action == "5":
                apply_bypass = bool(config.steam_api_bypass_dll)
                if apply_bypass and not config.steam_api_bypass_dll.is_file():
                    print(
                        f"Bypass DLL не найден: {config.steam_api_bypass_dll}. "
                        "Продолжаю без него."
                    )
                    apply_bypass = False
                strip_game(config, game, apply_bypass=apply_bypass)
                print("Полная очистка завершена.")
            elif action in {"", "0"}:
                continue
            else:
                print("Неизвестное действие.")
        except (LauncherError, OSError) as exc:
            print(f"Ошибка: {exc}")


def main(
    project_root: str | Path | None = None,
    *,
    console_only: bool = False,
    config_path: str | Path | None = None,
) -> int:
    project_root = (
        Path(project_root).resolve()
        if project_root is not None
        else Path(__file__).resolve().parent.parent
    )

    try:
        config = build_config(project_root, config_path)
    except ConfigError as exc:
        print(f"Ошибка конфигурации: {exc}")
        return 2

    setup_logging(config.log_dir, verbose=False)
    logger.info("=== OpenGame Launcher ===")
    logger.info("Steamless: %s", config.steamless_dir)
    logger.info("Goldberg: %s", config.goldberg_dir)
    logger.info("Список игр: %s", config.games_file)

    if not console_only:
        try:
            from .gui import run_gui

            if run_gui(config) == 0:
                return 0
        except Exception:  # noqa: BLE001 - fall back to the console menu
            logger.exception("Графический интерфейс завершился с ошибкой.")
        print("Графический интерфейс недоступен, запускаю консольный режим.")

    return run_console(config)


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
