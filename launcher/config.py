"""Configuration (config.json) and game database (games.json) handling."""

from __future__ import annotations

import difflib
import json
import logging
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

from .errors import ConfigError, GameNotFoundError
from .utils import expand_path

logger = logging.getLogger(__name__)

DEFAULT_CONFIG: dict[str, Any] = {
    "steamless_dir": r"D:\OPENGAME\Steamless-master",
    "goldberg_dir": r"D:\OPENGAME\goldberg_emulator-master",
    "backup_dir": r"D:\OPENGAME\launcher\backups",
    "log_dir": r"D:\OPENGAME\launcher\logs",
    "games_file": "games.json",
    "steamless_timeout": 180,
    "steam_api_bypass_dll": "",
    "steam_api_bypass_name": "version.dll",
}

KNOWN_ENGINES = {"unity", "unreal", "godot", "gamemaker", "other", "unknown"}
_TRUE_VALUES = {"true", "1", "yes", "y", "on", "да"}
_FALSE_VALUES = {"false", "0", "no", "n", "off", "нет"}
_RESERVED_BYPASS_NAMES = {
    "steam_api.dll",
    "steam_api64.dll",
    "steamclient.dll",
    "steamclient64.dll",
}


@dataclass
class AppConfig:
    """Global launcher settings with all paths already resolved."""

    config_path: Path
    steamless_dir: Path
    goldberg_dir: Path
    backup_dir: Path
    log_dir: Path
    games_file: Path
    steamless_timeout: int = 180
    steam_api_bypass_dll: Path | None = None
    steam_api_bypass_name: str = "version.dll"

    def to_dict(self) -> dict[str, Any]:
        return {
            "steamless_dir": str(self.steamless_dir),
            "goldberg_dir": str(self.goldberg_dir),
            "backup_dir": str(self.backup_dir),
            "log_dir": str(self.log_dir),
            "games_file": str(self.games_file),
            "steamless_timeout": self.steamless_timeout,
            "steam_api_bypass_dll": (
                str(self.steam_api_bypass_dll) if self.steam_api_bypass_dll else ""
            ),
            "steam_api_bypass_name": self.steam_api_bypass_name,
        }


@dataclass(frozen=True)
class Game:
    """One entry from games.json."""

    name: str
    game_dir: Path
    exe: str
    app_id: int
    engine: str = "unknown"
    use_steamless: bool = True
    use_goldberg: bool = True

    @property
    def exe_path(self) -> Path:
        return self.game_dir / self.exe

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "game_dir": str(self.game_dir),
            "exe": self.exe,
            "app_id": self.app_id,
            "engine": self.engine,
            "use_steamless": self.use_steamless,
            "use_goldberg": self.use_goldberg,
        }

    @classmethod
    def from_dict(cls, data: Any, *, index: int, base_dir: Path) -> "Game":
        where = f"Элемент games.json #{index + 1}"
        if not isinstance(data, dict):
            raise ConfigError(f"{where}: ожидался объект, получено {type(data).__name__}.")

        name = data.get("name")
        if not isinstance(name, str) or not name.strip():
            raise ConfigError(f"{where}: поле 'name' обязательно и должно быть непустой строкой.")
        name = name.strip()
        where = f"Игра '{name}'"

        raw_game_dir = data.get("game_dir")
        if not isinstance(raw_game_dir, str) or not raw_game_dir.strip():
            raise ConfigError(f"{where}: поле 'game_dir' обязательно и должно быть непустой строкой.")

        exe = data.get("exe")
        if not isinstance(exe, str) or not exe.strip():
            raise ConfigError(f"{where}: поле 'exe' обязательно и должно быть именем .exe файла.")
        exe = exe.strip().replace("\\", "/")
        exe_path = Path(exe)
        if exe_path.is_absolute() or ".." in exe_path.parts:
            raise ConfigError(
                f"{where}: поле 'exe' должно быть относительным путём внутри game_dir "
                f"(например, 'Game.exe' или 'bin\\Game.exe')."
            )
        if exe_path.suffix.lower() != ".exe":
            raise ConfigError(f"{where}: поле 'exe' должно указывать на файл .exe, получено '{exe}'.")

        app_id = _as_app_id(data.get("app_id"), where)
        engine = _as_engine(data.get("engine", "unknown"), where)
        use_steamless = _as_bool(data.get("use_steamless", True), "use_steamless", where)
        use_goldberg = _as_bool(data.get("use_goldberg", True), "use_goldberg", where)

        return cls(
            name=name,
            game_dir=expand_path(raw_game_dir, base_dir),
            exe=exe,
            app_id=app_id,
            engine=engine,
            use_steamless=use_steamless,
            use_goldberg=use_goldberg,
        )


def _as_app_id(value: Any, where: str) -> int:
    if isinstance(value, bool) or value is None:
        raise ConfigError(f"{where}: поле 'app_id' обязательно и должно быть целым числом.")
    if isinstance(value, int):
        app_id = value
    elif isinstance(value, str) and value.strip().isdigit():
        app_id = int(value.strip())
    else:
        raise ConfigError(f"{where}: поле 'app_id' должно быть целым числом, получено {value!r}.")
    if app_id < 0:
        raise ConfigError(f"{where}: 'app_id' не может быть отрицательным.")
    return app_id


def _as_bool(value: Any, field: str, where: str) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, int) and value in (0, 1):
        return bool(value)
    if isinstance(value, str):
        lowered = value.strip().lower()
        if lowered in _TRUE_VALUES:
            return True
        if lowered in _FALSE_VALUES:
            return False
    raise ConfigError(f"{where}: поле '{field}' должно быть true или false, получено {value!r}.")


def _as_engine(value: Any, where: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ConfigError(f"{where}: поле 'engine' должно быть непустой строкой (unity/unreal/...).")
    engine = value.strip().lower()
    if engine not in KNOWN_ENGINES:
        logger.warning(
            "%s: неизвестный движок '%s'. Допустимые значения: %s.",
            where,
            engine,
            ", ".join(sorted(KNOWN_ENGINES)),
        )
    return engine


def default_config_path() -> Path:
    env_path = os.environ.get("OPENGAME_CONFIG")
    if env_path:
        return expand_path(env_path, Path.cwd())
    return Path(__file__).resolve().with_name("config.json")


def _read_json(path: Path, description: str) -> Any:
    try:
        with path.open("r", encoding="utf-8-sig") as handle:
            return json.load(handle)
    except FileNotFoundError:
        raise
    except json.JSONDecodeError as exc:
        raise ConfigError(
            f"Файл {description} содержит некорректный JSON: {path} "
            f"(строка {exc.lineno}, столбец {exc.colno}): {exc.msg}"
        ) from exc
    except OSError as exc:
        raise ConfigError(f"Не удалось прочитать {description} {path}: {exc}") from exc


def _write_json(path: Path, data: Any) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_name(path.name + ".tmp")
        with temporary.open("w", encoding="utf-8", newline="\n") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        os.replace(temporary, path)
    except OSError as exc:
        raise ConfigError(f"Не удалось записать {path}: {exc}") from exc


def load_config(path: str | os.PathLike[str] | None = None) -> AppConfig:
    """Load config.json, creating it with defaults when it does not exist."""

    config_path = Path(path) if path is not None else default_config_path()
    config_path = config_path.expanduser()
    if not config_path.is_absolute():
        config_path = Path.cwd() / config_path
    config_path = config_path.resolve(strict=False)

    if not config_path.exists():
        _write_json(config_path, DEFAULT_CONFIG)
        logger.info("Создан файл конфигурации по умолчанию: %s", config_path)

    data = _read_json(config_path, "конфигурации")
    if not isinstance(data, dict):
        raise ConfigError(f"Файл конфигурации {config_path} должен содержать JSON-объект.")

    merged: dict[str, Any] = dict(DEFAULT_CONFIG)
    merged.update(data)
    base_dir = config_path.parent

    resolved: dict[str, Path] = {}
    for key in ("steamless_dir", "goldberg_dir", "backup_dir", "log_dir"):
        raw = merged.get(key)
        if not isinstance(raw, str) or not raw.strip():
            raise ConfigError(
                f"Параметр '{key}' в {config_path} должен быть непустой строкой с путём."
            )
        resolved[key] = expand_path(raw, base_dir)

    raw_games = merged.get("games_file")
    if not isinstance(raw_games, str) or not raw_games.strip():
        raise ConfigError(
            f"Параметр 'games_file' в {config_path} должен быть непустой строкой с путём."
        )
    games_file = expand_path(raw_games, base_dir)

    timeout_value = merged.get("steamless_timeout", 180)
    try:
        timeout = int(timeout_value)
    except (TypeError, ValueError) as exc:
        raise ConfigError(
            f"Параметр 'steamless_timeout' должен быть целым числом секунд, получено {timeout_value!r}."
        ) from exc
    if timeout <= 0:
        raise ConfigError("Параметр 'steamless_timeout' должен быть больше нуля.")

    raw_bypass = merged.get("steam_api_bypass_dll", "")
    if raw_bypass is None or (isinstance(raw_bypass, str) and not raw_bypass.strip()):
        bypass_dll = None
    elif not isinstance(raw_bypass, str):
        raise ConfigError(
            f"Параметр 'steam_api_bypass_dll' в {config_path} должен быть строкой с путём."
        )
    else:
        bypass_dll = expand_path(raw_bypass, base_dir)

    raw_bypass_name = merged.get("steam_api_bypass_name", "version.dll")
    if not isinstance(raw_bypass_name, str) or not raw_bypass_name.strip():
        raise ConfigError(
            f"Параметр 'steam_api_bypass_name' в {config_path} должен быть непустой строкой."
        )
    bypass_name = raw_bypass_name.strip()
    if Path(bypass_name).name != bypass_name or not bypass_name.lower().endswith(".dll"):
        raise ConfigError(
            "Параметр 'steam_api_bypass_name' должен быть именем .dll без пути, "
            "например 'version.dll'."
        )
    if bypass_name.casefold() in _RESERVED_BYPASS_NAMES:
        raise ConfigError(
            "Параметр 'steam_api_bypass_name' не может совпадать с именем "
            "steam_api/steamclient DLL — иначе Goldberg будет перезаписан."
        )

    return AppConfig(
        config_path=config_path,
        games_file=games_file,
        steamless_timeout=timeout,
        steam_api_bypass_dll=bypass_dll,
        steam_api_bypass_name=bypass_name,
        **resolved,
    )


def save_config(config: AppConfig) -> None:
    _write_json(config.config_path, config.to_dict())


def default_games_document() -> dict[str, Any]:
    return {"games": []}


def load_games(path: str | os.PathLike[str]) -> list[Game]:
    """Load games.json. Supports both a top-level list and {"games": [...]}."""

    games_path = Path(path)
    if not games_path.exists():
        _write_json(games_path, default_games_document())
        logger.warning("Файл игр не найден. Создан пустой файл: %s", games_path)

    data = _read_json(games_path, "списка игр")
    if isinstance(data, dict):
        entries = data.get("games")
        if entries is None:
            raise ConfigError(
                f"Файл {games_path} должен содержать список игр в ключе 'games'."
            )
    elif isinstance(data, list):
        entries = data
    else:
        raise ConfigError(f"Файл {games_path} должен содержать массив игр или объект с ключом 'games'.")

    if not isinstance(entries, list):
        raise ConfigError(f"Поле 'games' в {games_path} должно быть массивом.")

    base_dir = games_path.resolve(strict=False).parent
    games = [Game.from_dict(entry, index=index, base_dir=base_dir) for index, entry in enumerate(entries)]

    seen: dict[str, str] = {}
    for game in games:
        key = game.name.casefold()
        if key in seen:
            raise ConfigError(
                f"В {games_path} найдены игры с одинаковыми именами: '{seen[key]}' и '{game.name}'."
            )
        seen[key] = game.name

    return games


def find_game(games: Iterable[Game], name: str) -> Game:
    """Find a game by name (case-insensitive) or raise a helpful error."""

    games = list(games)
    requested = name.strip()
    for game in games:
        if game.name.casefold() == requested.casefold():
            return game

    available = [game.name for game in games]
    if not available:
        raise GameNotFoundError(
            f"Игра '{requested}' не найдена: список игр пуст. Добавьте игру в games.json."
        )

    close = difflib.get_close_matches(requested.casefold(), [n.casefold() for n in available], n=3, cutoff=0.55)
    by_lower = {n.casefold(): n for n in available}
    suggestions = [by_lower[item] for item in close]
    message = f"Игра '{requested}' не найдена. Доступные игры: {', '.join(available)}."
    if suggestions:
        message += f" Возможно, вы имели в виду: {', '.join(suggestions)}."
    raise GameNotFoundError(message)


def append_game(
    config: AppConfig,
    *,
    name: str,
    exe_path: str | os.PathLike[str],
    app_id: int,
    engine: str = "unknown",
    use_steamless: bool = True,
    use_goldberg: bool = True,
) -> Game:
    """Append a game selected by the user to games.json."""

    exe_path = Path(exe_path).expanduser()
    if not exe_path.is_file():
        raise ConfigError(f"Исполняемый файл не найден: {exe_path}")
    if exe_path.suffix.lower() != ".exe":
        raise ConfigError(f"Выбранный файл не является .exe: {exe_path.name}")

    exe_path = exe_path.resolve()
    name = name.strip()
    if not name:
        raise ConfigError("Имя игры не может быть пустым.")

    games = load_games(config.games_file)
    if any(game.name.casefold() == name.casefold() for game in games):
        raise ConfigError(f"Игра с именем '{name}' уже существует в {config.games_file}.")

    data = {
        "name": name,
        "game_dir": str(exe_path.parent),
        "exe": exe_path.name,
        "app_id": app_id,
        "engine": engine,
        "use_steamless": use_steamless,
        "use_goldberg": use_goldberg,
    }
    game = Game.from_dict(data, index=len(games), base_dir=config.games_file.parent)
    games.append(game)
    _write_json(config.games_file, {"games": [item.to_dict() for item in games]})
    logger.info("В games.json добавлена игра '%s': %s", game.name, game.exe_path)
    return game
