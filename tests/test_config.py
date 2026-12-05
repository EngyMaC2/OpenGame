"""Tests for config.json and games.json handling."""

from __future__ import annotations

import json

import pytest

from launcher.config import (
    DEFAULT_CONFIG,
    Game,
    append_game,
    find_game,
    load_config,
    load_games,
)
from launcher.errors import ConfigError, GameNotFoundError


def test_load_config_creates_default_file(tmp_path):
    path = tmp_path / "config.json"
    config = load_config(path)

    assert path.is_file()
    data = json.loads(path.read_text(encoding="utf-8"))
    for key in DEFAULT_CONFIG:
        assert key in data

    assert str(config.steamless_dir) == DEFAULT_CONFIG["steamless_dir"]
    assert str(config.goldberg_dir) == DEFAULT_CONFIG["goldberg_dir"]
    assert config.games_file == tmp_path / "games.json"
    assert config.steamless_timeout == 180


def test_partial_config_is_merged_and_relative_paths_resolved(tmp_path):
    path = tmp_path / "config.json"
    path.write_text(
        json.dumps(
            {
                "steamless_dir": "tools/steamless",
                "backup_dir": "backups",
                "log_dir": "logs",
            }
        ),
        encoding="utf-8",
    )

    config = load_config(path)

    assert config.steamless_dir == tmp_path / "tools" / "steamless"
    assert config.backup_dir == tmp_path / "backups"
    assert config.log_dir == tmp_path / "logs"
    assert str(config.goldberg_dir) == DEFAULT_CONFIG["goldberg_dir"]


def test_environment_variables_are_expanded(tmp_path, monkeypatch):
    tools_dir = tmp_path / "shared-tools"
    monkeypatch.setenv("OPEN_GAME_TOOLS", str(tools_dir))
    path = tmp_path / "config.json"
    path.write_text(
        json.dumps(
            {
                "steamless_dir": "${OPEN_GAME_TOOLS}/steamless",
                "goldberg_dir": "%OPEN_GAME_TOOLS%/goldberg",
            }
        ),
        encoding="utf-8",
    )

    config = load_config(path)

    assert config.steamless_dir == tools_dir / "steamless"
    assert config.goldberg_dir == tools_dir / "goldberg"


def test_invalid_json_raises_config_error(tmp_path):
    path = tmp_path / "config.json"
    path.write_text("{not json", encoding="utf-8")

    with pytest.raises(ConfigError, match="некорректный JSON"):
        load_config(path)


def test_config_must_be_object(tmp_path):
    path = tmp_path / "config.json"
    path.write_text("[]", encoding="utf-8")

    with pytest.raises(ConfigError, match="JSON-объект"):
        load_config(path)


def test_invalid_timeout_raises(tmp_path):
    path = tmp_path / "config.json"
    path.write_text(json.dumps({"steamless_timeout": "soon"}), encoding="utf-8")

    with pytest.raises(ConfigError, match="steamless_timeout"):
        load_config(path)


def _write_games(path, games):
    path.write_text(json.dumps({"games": games}, ensure_ascii=False), encoding="utf-8")


def test_load_games_resolves_relative_directory(tmp_path):
    path = tmp_path / "games.json"
    _write_games(
        path,
        [
            {
                "name": "Sample",
                "game_dir": "games/Sample",
                "exe": "bin\\Sample.exe",
                "app_id": "12345",
                "engine": "unreal",
                "use_steamless": False,
                "use_goldberg": True,
            }
        ],
    )

    games = load_games(path)

    assert len(games) == 1
    assert games[0].game_dir == tmp_path / "games" / "Sample"
    assert games[0].exe == "bin/Sample.exe"
    assert games[0].app_id == 12345
    assert games[0].use_steamless is False


def test_load_games_accepts_top_level_list(tmp_path):
    path = tmp_path / "games.json"
    path.write_text(
        json.dumps(
            [
                {
                    "name": "Sample",
                    "game_dir": "sample",
                    "exe": "Sample.exe",
                    "app_id": 10,
                }
            ]
        ),
        encoding="utf-8",
    )

    games = load_games(path)

    assert games[0].name == "Sample"
    assert games[0].use_steamless is True
    assert games[0].use_goldberg is True


def test_load_games_creates_empty_file(tmp_path):
    path = tmp_path / "games.json"

    games = load_games(path)

    assert games == []
    assert json.loads(path.read_text(encoding="utf-8")) == {"games": []}


@pytest.mark.parametrize(
    "entry, message",
    [
        ({"game_dir": "g", "exe": "a.exe", "app_id": 1}, "name"),
        ({"name": "A", "game_dir": "g", "exe": "a.exe", "app_id": "abc"}, "app_id"),
        ({"name": "A", "game_dir": "g", "exe": "/abs/a.exe", "app_id": 1}, "относительным"),
        ({"name": "A", "game_dir": "g", "exe": "a.txt", "app_id": 1}, ".exe"),
        ({"name": "A", "game_dir": "g", "exe": "../a.exe", "app_id": 1}, "относительным"),
    ],
)
def test_invalid_game_entries(tmp_path, entry, message):
    path = tmp_path / "games.json"
    _write_games(path, [entry])

    with pytest.raises(ConfigError, match=message):
        load_games(path)


def test_duplicate_game_names_are_rejected(tmp_path):
    path = tmp_path / "games.json"
    _write_games(
        path,
        [
            {"name": "Same", "game_dir": "a", "exe": "a.exe", "app_id": 1},
            {"name": "same", "game_dir": "b", "exe": "b.exe", "app_id": 2},
        ],
    )

    with pytest.raises(ConfigError, match="одинаковыми именами"):
        load_games(path)


def test_find_game_is_case_insensitive(tmp_path):
    path = tmp_path / "games.json"
    _write_games(path, [{"name": "Portal 2", "game_dir": "p", "exe": "p.exe", "app_id": 1}])
    games = load_games(path)

    assert find_game(games, "portal 2") == games[0]


def test_find_game_suggests_close_match(tmp_path):
    path = tmp_path / "games.json"
    _write_games(
        path,
        [
            {"name": "Portal", "game_dir": "a", "exe": "a.exe", "app_id": 1},
            {"name": "Portal 2", "game_dir": "b", "exe": "b.exe", "app_id": 2},
        ],
    )
    games = load_games(path)

    with pytest.raises(GameNotFoundError) as excinfo:
        find_game(games, "Portl")

    assert "Portal" in str(excinfo.value)
    assert "не найдена" in str(excinfo.value)


def test_find_game_on_empty_list(tmp_path):
    with pytest.raises(GameNotFoundError, match="список игр пуст"):
        find_game([], "Anything")


def test_game_exe_path_property(tmp_path):
    game = Game(name="A", game_dir=tmp_path, exe="bin/A.exe", app_id=1)
    assert game.exe_path == tmp_path / "bin" / "A.exe"


def test_append_game_writes_entry(config, tmp_path):
    game_dir = tmp_path / "My Game"
    game_dir.mkdir()
    exe_path = game_dir / "MyGame.exe"
    exe_path.write_bytes(b"MZ")

    game = append_game(config, name="My Game", exe_path=exe_path, app_id=123)

    assert game.game_dir == game_dir.resolve()
    assert game.exe == "MyGame.exe"
    games = load_games(config.games_file)
    assert [item.name for item in games] == ["My Game"]
    data = json.loads(config.games_file.read_text(encoding="utf-8"))
    assert data["games"][0]["app_id"] == 123
    assert data["games"][0]["use_steamless"] is True


def test_append_game_rejects_duplicate(config, tmp_path):
    exe_path = tmp_path / "Game.exe"
    exe_path.write_bytes(b"MZ")
    append_game(config, name="Game", exe_path=exe_path, app_id=1)

    with pytest.raises(ConfigError, match="уже существует"):
        append_game(config, name="game", exe_path=exe_path, app_id=2)


def test_append_game_rejects_missing_exe(config, tmp_path):
    with pytest.raises(ConfigError, match="не найден"):
        append_game(config, name="Game", exe_path=tmp_path / "Missing.exe", app_id=1)


def test_append_game_rejects_non_exe(config, tmp_path):
    path = tmp_path / "readme.txt"
    path.write_text("text", encoding="utf-8")

    with pytest.raises(ConfigError, match="\\.exe"):
        append_game(config, name="Game", exe_path=path, app_id=1)


def test_load_config_parses_bypass_dll(tmp_path):
    bypass = tmp_path / "bypass" / "version.dll"
    bypass.parent.mkdir()
    bypass.write_bytes(b"proxy")
    path = tmp_path / "config.json"
    path.write_text(
        json.dumps(
            {
                "steam_api_bypass_dll": "bypass/version.dll",
                "steam_api_bypass_name": "version.dll",
            }
        ),
        encoding="utf-8",
    )

    config = load_config(path)

    assert config.steam_api_bypass_dll == bypass
    assert config.steam_api_bypass_name == "version.dll"


def test_load_config_rejects_reserved_bypass_name(tmp_path):
    path = tmp_path / "config.json"
    path.write_text(
        json.dumps({"steam_api_bypass_name": "steam_api64.dll"}),
        encoding="utf-8",
    )

    with pytest.raises(ConfigError, match="steam_api"):
        load_config(path)
