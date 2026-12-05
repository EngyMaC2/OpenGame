"""Pytest fixtures: fake Steamless/Goldberg trees and a sample game."""

from __future__ import annotations

import logging

import pytest

from launcher.config import AppConfig, Game
from tests.helpers import make_pe


@pytest.fixture(autouse=True)
def reset_launcher_logger():
    yield
    logger = logging.getLogger("launcher")
    for handler in list(logger.handlers):
        logger.removeHandler(handler)
        try:
            handler.close()
        except Exception:  # noqa: BLE001
            pass


@pytest.fixture
def pe_bytes():
    return make_pe


@pytest.fixture
def tools(tmp_path):
    steamless_root = tmp_path / "Steamless-master"
    debug_dir = steamless_root / "Steamless.CLI" / "bin" / "Debug" / "net6.0"
    release_dir = steamless_root / "Steamless.CLI" / "bin" / "Release" / "net8.0"
    debug_dir.mkdir(parents=True)
    release_dir.mkdir(parents=True)
    (debug_dir / "Steamless.CLI.exe").write_bytes(b"debug-build")
    (release_dir / "Steamless.CLI.exe").write_bytes(b"release-build")

    goldberg_root = tmp_path / "goldberg_emulator-master"
    release = goldberg_root / "release"
    release.mkdir(parents=True)
    for name in ("steam_api64.dll", "steamclient64.dll"):
        (release / name).write_bytes(f"goldberg-x64-{name}".encode())
    for name in ("steam_api.dll", "steamclient.dll"):
        (release / name).write_bytes(f"goldberg-x86-{name}".encode())
    debug_goldberg = goldberg_root / "build" / "Debug"
    debug_goldberg.mkdir(parents=True)
    (debug_goldberg / "steam_api64.dll").write_bytes(b"debug-x64-steam_api64.dll")

    return {
        "steamless_root": steamless_root,
        "steamless_release": release_dir / "Steamless.CLI.exe",
        "steamless_debug": debug_dir / "Steamless.CLI.exe",
        "goldberg_root": goldberg_root,
        "goldberg_release": release,
    }


@pytest.fixture
def config(tmp_path, tools):
    return AppConfig(
        config_path=tmp_path / "config.json",
        steamless_dir=tools["steamless_root"],
        goldberg_dir=tools["goldberg_root"],
        backup_dir=tmp_path / "backups",
        log_dir=tmp_path / "logs",
        games_file=tmp_path / "games.json",
        steamless_timeout=10,
    )


@pytest.fixture
def game(tmp_path, pe_bytes):
    game_dir = tmp_path / "game"
    game_dir.mkdir()
    (game_dir / "steam_api64.dll").write_bytes(b"original-steam-api64")
    (game_dir / "Game.exe").write_bytes(pe_bytes(0x8664, b"original-exe"))
    return Game(
        name="Test Game",
        game_dir=game_dir,
        exe="Game.exe",
        app_id=480,
        engine="unity",
        use_steamless=True,
        use_goldberg=True,
    )
