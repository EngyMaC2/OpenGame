"""Tests for the full Steam strip workflow."""

from __future__ import annotations

from dataclasses import replace

import pytest

from launcher.errors import PrepareError
from launcher.runner import restore_game, strip_game
from tests.helpers import fake_steamless_run


def _fake_steamless(monkeypatch):
    fake, calls = fake_steamless_run()
    monkeypatch.setattr("launcher.steamless.subprocess.run", fake)
    return calls


def test_strip_creates_all_offline_flags(monkeypatch, config, game):
    calls = _fake_steamless(monkeypatch)

    manifest = strip_game(config, game)

    settings = game.game_dir / "steam_settings"
    for name in ("offline.txt", "disable_networking.txt", "disable_overlay.txt"):
        path = settings / name
        assert path.is_file()
        assert path.read_bytes() == b""

    assert manifest["full_offline"] is True
    assert manifest["exe_unpacked"] is True
    assert manifest["steam_api_bypass"] is None
    assert set(manifest["created_files"]) == {
        "steam_appid.txt",
        "steam_settings/offline.txt",
        "steam_settings/disable_networking.txt",
        "steam_settings/disable_overlay.txt",
    }
    assert calls


def test_strip_restore_removes_generated_flags(monkeypatch, config, game):
    _fake_steamless(monkeypatch)
    strip_game(config, game)

    restore_game(config, game)

    settings = game.game_dir / "steam_settings"
    for name in ("offline.txt", "disable_networking.txt", "disable_overlay.txt"):
        assert not (settings / name).exists()
    assert not settings.exists()


def test_strip_backs_up_and_restores_existing_flag(monkeypatch, config, game):
    settings = game.game_dir / "steam_settings"
    settings.mkdir()
    flag = settings / "disable_overlay.txt"
    flag.write_text("custom-overlay-setting", encoding="utf-8")

    _fake_steamless(monkeypatch)
    manifest = strip_game(config, game)

    assert flag.read_bytes() == b""
    assert "original/steam_settings/disable_overlay.txt" in manifest["original_files"]

    restore_game(config, game)

    assert flag.read_text(encoding="utf-8") == "custom-overlay-setting"


def test_strip_with_bypass_copies_and_restores_dll(monkeypatch, tmp_path, config, game):
    bypass = tmp_path / "bypass" / "version.dll"
    bypass.parent.mkdir()
    bypass.write_bytes(b"proxy-dll")
    config = replace(config, steam_api_bypass_dll=bypass)

    _fake_steamless(monkeypatch)
    manifest = strip_game(config, game, apply_bypass=True)

    target = game.game_dir / "version.dll"
    assert target.read_bytes() == b"proxy-dll"
    assert "version.dll" in manifest["installed_dlls"]
    assert "version.dll" in manifest["created_dlls"]
    assert manifest["steam_api_bypass"] == "version.dll"

    restore_game(config, game)

    assert not target.exists()


def test_strip_bypass_requires_configured_dll(config, game):
    with pytest.raises(PrepareError, match="Steam API Check Bypass"):
        strip_game(config, game, apply_bypass=True)


def test_strip_requires_goldberg(config, game):
    game = replace(game, use_goldberg=False)

    with pytest.raises(PrepareError, match="use_goldberg"):
        strip_game(config, game)
