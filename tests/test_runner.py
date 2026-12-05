"""Tests for prepare / run / restore orchestration."""

from __future__ import annotations

import json
from dataclasses import replace

import pytest

from launcher.config import Game
from launcher.errors import NotPreparedError, PrepareError, ToolNotFoundError
from launcher.runner import (
    game_backup_dir,
    is_prepared,
    manifest_path,
    prepare_all,
    prepare_game,
    restore_game,
    run_all,
    run_game,
)
from tests.helpers import fake_steamless_run, make_pe


def _prepare_with_fake(monkeypatch, config, game, **fake_kwargs):
    fake, calls = fake_steamless_run(**fake_kwargs)
    monkeypatch.setattr("launcher.steamless.subprocess.run", fake)
    manifest = prepare_game(config, game)
    return manifest, calls


def test_prepare_installs_goldberg_and_steamless(monkeypatch, config, game):
    original_exe = (game.game_dir / "Game.exe").read_bytes()
    original_dll = (game.game_dir / "steam_api64.dll").read_bytes()

    manifest, calls = _prepare_with_fake(monkeypatch, config, game)

    assert (game.game_dir / "Game.exe").read_bytes() == b"unpacked-exe"
    assert (game.game_dir / "Game.exe.bak").read_bytes() == original_exe
    assert (game.game_dir / "steam_api64.dll").read_bytes() == b"goldberg-x64-steam_api64.dll"
    assert (game.game_dir / "steamclient64.dll").is_file()
    assert (game.game_dir / "steam_appid.txt").read_text(encoding="utf-8") == "480\n"
    assert (game.game_dir / "steam_settings" / "offline.txt").read_bytes() == b""

    backup_root = game_backup_dir(config, game)
    assert (backup_root / "original" / "Game.exe").read_bytes() == original_exe
    assert (backup_root / "original" / "steam_api64.dll").read_bytes() == original_dll

    assert manifest["prepared"] is True
    assert manifest["architecture"] == "x64"
    assert manifest["exe_unpacked"] is True
    assert manifest["original_dlls"] == ["original/steam_api64.dll"]
    assert manifest["created_dlls"] == ["steamclient64.dll"]
    assert set(manifest["created_files"]) == {"steam_appid.txt", "steam_settings/offline.txt"}
    assert manifest["original_files"] == []
    assert is_prepared(config, game)

    assert len(calls) == 1
    assert calls[0]["command"][1] == str(game.game_dir / "Game.exe.bak")


def test_prepare_without_steamless_keeps_original_exe(config, game):
    game = replace(game, use_steamless=False)

    manifest = prepare_game(config, game)

    assert (game.game_dir / "Game.exe").read_bytes() == make_pe(0x8664, b"original-exe")
    assert not (game.game_dir / "Game.exe.bak").exists()
    assert manifest["exe_unpacked"] is False
    assert manifest["steamless_exe"] is None
    assert is_prepared(config, game)


def test_prepare_without_goldberg_keeps_dlls(config, game):
    game = replace(game, use_steamless=False, use_goldberg=False)

    manifest = prepare_game(config, game)

    assert (game.game_dir / "steam_api64.dll").read_bytes() == b"original-steam-api64"
    assert not (game.game_dir / "steam_appid.txt").exists()
    assert not (game.game_dir / "steam_settings").exists()
    assert manifest["installed_dlls"] == []
    assert manifest["created_files"] == []


def test_prepare_missing_exe_raises(config, game):
    (game.game_dir / "Game.exe").unlink()

    with pytest.raises(PrepareError, match="Исполняемый файл"):
        prepare_game(config, game)


def test_prepare_missing_game_dir_raises(config, game):
    missing = replace(game, game_dir=game.game_dir / "missing")

    with pytest.raises(PrepareError, match="Папка игры не найдена"):
        prepare_game(config, missing)


def test_prepare_missing_steamless_fails_before_changes(config, game, tmp_path):
    bad_config = replace(config, steamless_dir=tmp_path / "missing-steamless")

    with pytest.raises(ToolNotFoundError, match="Steamless"):
        prepare_game(config=bad_config, game=game)

    assert (game.game_dir / "steam_api64.dll").read_bytes() == b"original-steam-api64"
    assert not (game.game_dir / "steam_appid.txt").exists()
    assert not manifest_path(config, game).exists()


def test_prepare_missing_goldberg_raises(config, game, tmp_path):
    bad_config = replace(config, goldberg_dir=tmp_path / "missing-goldberg")
    game = replace(game, use_steamless=False)

    with pytest.raises(ToolNotFoundError, match="Goldberg"):
        prepare_game(config=bad_config, game=game)


def test_prepare_steamless_failure_keeps_original(monkeypatch, config, game):
    original_exe = (game.game_dir / "Game.exe").read_bytes()

    manifest, _ = _prepare_with_fake(monkeypatch, config, game, returncode=1, create_output=False)

    assert (game.game_dir / "Game.exe").read_bytes() == original_exe
    assert (game.game_dir / "Game.exe.bak").read_bytes() == original_exe
    assert manifest["exe_unpacked"] is False
    assert manifest["notes"]
    assert is_prepared(config, game)


def test_prepare_is_idempotent(monkeypatch, config, game):
    _, first_calls = _prepare_with_fake(monkeypatch, config, game)

    manifest, second_calls = _prepare_with_fake(monkeypatch, config, game)

    assert len(first_calls) == 1
    assert second_calls == []
    backup_root = game_backup_dir(config, game)
    assert (backup_root / "original" / "steam_api64.dll").read_bytes() == b"original-steam-api64"
    assert not (backup_root / "original" / "steamclient64.dll").exists()
    assert not (backup_root / "original" / "steam_appid.txt").exists()
    assert manifest["original_dlls"] == ["original/steam_api64.dll"]
    assert set(manifest["created_files"]) == {"steam_appid.txt", "steam_settings/offline.txt"}


def test_prepare_force_reruns_steamless(monkeypatch, config, game):
    _prepare_with_fake(monkeypatch, config, game)

    fake, calls = fake_steamless_run()
    monkeypatch.setattr("launcher.steamless.subprocess.run", fake)
    manifest = prepare_game(config, game, force=True)

    assert len(calls) == 1
    assert manifest["exe_unpacked"] is True
    assert (game.game_dir / "Game.exe").read_bytes() == b"unpacked-exe"
    assert (game.game_dir / "Game.exe.bak").read_bytes() == make_pe(0x8664, b"original-exe")


def test_prepare_uses_x86_dlls(monkeypatch, config, tmp_path):
    game_dir = tmp_path / "game32"
    game_dir.mkdir()
    (game_dir / "Game.exe").write_bytes(make_pe(0x014C, b"original-exe"))
    (game_dir / "steam_api.dll").write_bytes(b"original-steam-api")
    game32 = Game(
        name="Test Game 32",
        game_dir=game_dir,
        exe="Game.exe",
        app_id=10,
        engine="unity",
        use_steamless=True,
        use_goldberg=True,
    )

    manifest, _ = _prepare_with_fake(monkeypatch, config, game32)

    assert manifest["architecture"] == "x86"
    assert (game_dir / "steam_api.dll").read_bytes() == b"goldberg-x86-steam_api.dll"
    assert (game_dir / "steamclient.dll").is_file()
    assert not (game_dir / "steam_api64.dll").exists()


def test_run_requires_prepare(config, game):
    with pytest.raises(NotPreparedError, match="не подготовлена"):
        run_game(config, game)


def test_run_after_prepare(monkeypatch, config, game):
    _prepare_with_fake(monkeypatch, config, game)
    captured = {}

    class FakeProcess:
        pid = 4321
        returncode = 0

        def wait(self):
            return 0

    def fake_popen(command, **kwargs):
        captured["command"] = command
        captured["kwargs"] = kwargs
        return FakeProcess()

    monkeypatch.setattr("launcher.runner.subprocess.Popen", fake_popen)

    process = run_game(config, game)

    assert process.pid == 4321
    assert captured["command"] == [str(game.game_dir / "Game.exe")]
    assert captured["kwargs"]["cwd"] == str(game.game_dir)
    assert captured["kwargs"]["env"]["SteamAppId"] == "480"
    assert captured["kwargs"]["env"]["SteamGameId"] == "480"


def test_run_wait_waits_for_process(monkeypatch, config, game):
    _prepare_with_fake(monkeypatch, config, game)
    waited = []

    class FakeProcess:
        pid = 1
        returncode = 7

        def wait(self):
            waited.append(True)
            return 7

    monkeypatch.setattr("launcher.runner.subprocess.Popen", lambda *a, **k: FakeProcess())

    process = run_game(config, game, wait=True)

    assert waited == [True]
    assert process.returncode == 7


def test_restore_returns_originals(monkeypatch, config, game):
    original_exe = (game.game_dir / "Game.exe").read_bytes()
    original_dll = (game.game_dir / "steam_api64.dll").read_bytes()
    _prepare_with_fake(monkeypatch, config, game)
    assert (game.game_dir / "steamclient64.dll").exists()

    report = restore_game(config, game)

    assert report["restored_exe"] is True
    assert (game.game_dir / "Game.exe").read_bytes() == original_exe
    assert (game.game_dir / "steam_api64.dll").read_bytes() == original_dll
    assert not (game.game_dir / "steamclient64.dll").exists()
    assert not (game.game_dir / "steam_appid.txt").exists()
    assert not (game.game_dir / "steam_settings").exists()
    assert not (game.game_dir / "Game.exe.bak").exists()
    assert not is_prepared(config, game)

    manifest = json.loads(manifest_path(config, game).read_text(encoding="utf-8"))
    assert manifest["prepared"] is False
    assert "restored_at" in manifest


def test_restore_keeps_preexisting_local_config(monkeypatch, config, game):
    (game.game_dir / "steam_appid.txt").write_text("999\n", encoding="utf-8")
    settings = game.game_dir / "steam_settings"
    settings.mkdir()
    (settings / "offline.txt").write_text("keep", encoding="utf-8")

    _prepare_with_fake(monkeypatch, config, game)
    report = restore_game(config, game)

    assert report["warnings"] == []
    assert (game.game_dir / "steam_appid.txt").read_text(encoding="utf-8") == "999\n"
    assert (settings / "offline.txt").read_text(encoding="utf-8") == "keep"


def test_restore_keeps_user_files_in_steam_settings(monkeypatch, config, game):
    _prepare_with_fake(monkeypatch, config, game)
    user_file = game.game_dir / "steam_settings" / "user.txt"
    user_file.write_text("mine", encoding="utf-8")

    restore_game(config, game)

    assert user_file.read_text(encoding="utf-8") == "mine"
    assert not (game.game_dir / "steam_settings" / "offline.txt").exists()


def test_restore_requires_prepare(config, game):
    with pytest.raises(NotPreparedError):
        restore_game(config, game)


def test_prepare_all_continues_after_failure(monkeypatch, config, game, tmp_path):
    bad_game = replace(game, name="Bad Game", game_dir=tmp_path / "missing")
    fake, _ = fake_steamless_run()
    monkeypatch.setattr("launcher.steamless.subprocess.run", fake)

    results = prepare_all(config, [game, bad_game])

    assert results[0].ok is True
    assert results[1].ok is False
    assert "Папка игры не найдена" in results[1].message


def test_run_all_reports_results(monkeypatch, config, game):
    _prepare_with_fake(monkeypatch, config, game)

    class FakeProcess:
        pid = 99

    monkeypatch.setattr("launcher.runner.subprocess.Popen", lambda *a, **k: FakeProcess())

    results = run_all(config, [game])

    assert len(results) == 1
    assert results[0].ok is True
    assert "99" in results[0].message


def test_prepare_after_restore_reunpacks_and_restores(monkeypatch, config, game):
    original_exe = (game.game_dir / "Game.exe").read_bytes()
    original_dll = (game.game_dir / "steam_api64.dll").read_bytes()

    _prepare_with_fake(monkeypatch, config, game)
    restore_game(config, game)

    manifest, calls = _prepare_with_fake(monkeypatch, config, game)

    assert len(calls) == 1
    assert manifest["exe_unpacked"] is True
    assert manifest["original_dlls"] == ["original/steam_api64.dll"]
    assert (game.game_dir / "Game.exe").read_bytes() == b"unpacked-exe"

    restore_game(config, game)

    assert (game.game_dir / "Game.exe").read_bytes() == original_exe
    assert (game.game_dir / "steam_api64.dll").read_bytes() == original_dll


def test_prepare_recovers_backup_lists_when_manifest_is_lost(monkeypatch, config, game):
    original_dll = (game.game_dir / "steam_api64.dll").read_bytes()
    _prepare_with_fake(monkeypatch, config, game)
    manifest_path(config, game).unlink()

    _prepare_with_fake(monkeypatch, config, game)
    restore_game(config, game)

    assert (game.game_dir / "steam_api64.dll").read_bytes() == original_dll
    assert not (game.game_dir / "steamclient64.dll").exists()
    assert not (game.game_dir / "steam_appid.txt").exists()
    assert not (game.game_dir / "steam_settings").exists()
