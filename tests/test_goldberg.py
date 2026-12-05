"""Tests for Goldberg discovery, architecture detection and installation."""

from __future__ import annotations

from dataclasses import replace

import pytest

from launcher.config import Game
from launcher.errors import PrepareError, ToolNotFoundError
from launcher.goldberg import (
    detect_architecture,
    find_dll,
    find_goldberg_dlls,
    install_goldberg,
)
from tests.helpers import make_pe


def test_find_goldberg_dlls_prefers_release(tools):
    found = find_goldberg_dlls(tools["goldberg_root"], "x64")

    assert found["steam_api64.dll"] == tools["goldberg_release"] / "steam_api64.dll"
    assert found["steamclient64.dll"] == tools["goldberg_release"] / "steamclient64.dll"


def test_find_goldberg_dlls_x86(tools):
    found = find_goldberg_dlls(tools["goldberg_root"], "x86")

    assert found["steam_api.dll"] == tools["goldberg_release"] / "steam_api.dll"
    assert found["steamclient.dll"] == tools["goldberg_release"] / "steamclient.dll"


def test_find_dll_returns_none_when_absent(tools):
    assert find_dll(tools["goldberg_root"], "does_not_exist.dll") is None


def test_missing_goldberg_root_raises(tmp_path):
    with pytest.raises(ToolNotFoundError, match="Goldberg"):
        find_goldberg_dlls(tmp_path / "missing", "x64")


def test_missing_required_dll_raises(tmp_path):
    root = tmp_path / "goldberg"
    root.mkdir()

    with pytest.raises(ToolNotFoundError, match="steam_api64.dll"):
        find_goldberg_dlls(root, "x64")


def test_detect_architecture_from_pe_x64(tmp_path):
    game_dir = tmp_path / "game"
    game_dir.mkdir()
    (game_dir / "Game.exe").write_bytes(make_pe(0x8664))

    assert detect_architecture(game_dir, "Game.exe") == "x64"


def test_detect_architecture_from_pe_x86(tmp_path):
    game_dir = tmp_path / "game"
    game_dir.mkdir()
    (game_dir / "Game.exe").write_bytes(make_pe(0x014C))

    assert detect_architecture(game_dir, "Game.exe") == "x86"


def test_detect_architecture_from_dll_fallback(tmp_path):
    game_dir = tmp_path / "game"
    game_dir.mkdir()
    (game_dir / "steam_api.dll").write_bytes(b"dll")

    assert detect_architecture(game_dir, "Game.exe") == "x86"


def test_detect_architecture_defaults_to_x64(tmp_path):
    game_dir = tmp_path / "game"
    game_dir.mkdir()

    assert detect_architecture(game_dir, "Game.exe") == "x64"


def test_install_goldberg_copies_files_and_creates_config(config, game):
    backup_root = config.backup_dir / "custom"
    report = install_goldberg(game, config, backup_root)

    assert report.architecture == "x64"
    assert report.installed_dlls == ["steam_api64.dll", "steamclient64.dll"]
    assert report.created_dlls == ["steamclient64.dll"]
    assert report.backed_up_dlls == ["steam_api64.dll"]
    assert set(report.created_files) == {"steam_appid.txt", "steam_settings/offline.txt"}
    assert report.created_dirs == ["steam_settings"]

    assert (game.game_dir / "steam_api64.dll").read_bytes() == b"goldberg-x64-steam_api64.dll"
    assert (game.game_dir / "steamclient64.dll").read_bytes() == b"goldberg-x64-steamclient64.dll"
    assert (game.game_dir / "steam_appid.txt").read_text(encoding="utf-8") == "480\n"
    assert (game.game_dir / "steam_settings" / "offline.txt").read_bytes() == b""

    assert (backup_root / "original" / "steam_api64.dll").read_bytes() == b"original-steam-api64"
    assert not (backup_root / "original" / "steamclient64.dll").exists()
    assert not (backup_root / "original" / "steam_appid.txt").exists()


def test_install_goldberg_does_not_backup_generated_files_again(config, game):
    backup_root = config.backup_dir / "custom"
    install_goldberg(game, config, backup_root)

    report = install_goldberg(
        game,
        config,
        backup_root,
        known_created_dlls=["steamclient64.dll"],
        known_created_files=["steam_appid.txt", "steam_settings/offline.txt"],
    )

    assert report.backed_up_dlls == []
    assert report.backed_up_files == []
    assert (backup_root / "original" / "steam_api64.dll").read_bytes() == b"original-steam-api64"
    assert not (backup_root / "original" / "steamclient64.dll").exists()
    assert not (backup_root / "original" / "steam_appid.txt").exists()


def test_install_goldberg_backs_up_existing_local_config(config, game):
    (game.game_dir / "steam_appid.txt").write_text("999\n", encoding="utf-8")
    settings = game.game_dir / "steam_settings"
    settings.mkdir()
    (settings / "offline.txt").write_text("keep", encoding="utf-8")
    backup_root = config.backup_dir / "custom"

    report = install_goldberg(game, config, backup_root)

    assert set(report.backed_up_files) == {"steam_appid.txt", "steam_settings/offline.txt"}
    assert report.created_files == []
    assert report.created_dirs == []
    assert (backup_root / "original" / "steam_appid.txt").read_text(encoding="utf-8") == "999\n"
    assert (backup_root / "original" / "steam_settings" / "offline.txt").read_text(encoding="utf-8") == "keep"
    assert (game.game_dir / "steam_appid.txt").read_text(encoding="utf-8") == "480\n"
    assert (game.game_dir / "steam_settings" / "offline.txt").read_bytes() == b""


def test_install_goldberg_x86(config, tmp_path):
    game_dir = tmp_path / "game32"
    game_dir.mkdir()
    (game_dir / "Game.exe").write_bytes(make_pe(0x014C))
    (game_dir / "steam_api.dll").write_bytes(b"original-steam-api")
    game32 = Game(
        name="Test Game 32",
        game_dir=game_dir,
        exe="Game.exe",
        app_id=10,
        use_steamless=False,
    )

    report = install_goldberg(game32, config, config.backup_dir / "custom32")

    assert report.architecture == "x86"
    assert (game_dir / "steam_api.dll").read_bytes() == b"goldberg-x86-steam_api.dll"
    assert (game_dir / "steamclient.dll").read_bytes() == b"goldberg-x86-steamclient.dll"
    assert not (game_dir / "steam_api64.dll").exists()


def test_install_goldberg_missing_game_dir(config, game):
    missing = replace(game, game_dir=game.game_dir / "missing")

    with pytest.raises(PrepareError, match="Папка игры не найдена"):
        install_goldberg(missing, config, config.backup_dir / "custom")


def test_install_goldberg_missing_tools(config, game):
    bad_config = replace(config, goldberg_dir=config.goldberg_dir / "missing")

    with pytest.raises(ToolNotFoundError, match="Goldberg"):
        install_goldberg(game, bad_config, config.backup_dir / "custom")
