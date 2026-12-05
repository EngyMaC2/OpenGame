"""CLI integration tests."""

from __future__ import annotations

from launcher.cli import main
from tests.helpers import fake_steamless_run, write_config_files


def _run(config, *arguments):
    return main(["--config", str(config.config_path), *arguments])


def test_list_shows_games(config, game, capsys):
    write_config_files(config, [game])

    code = _run(config, "list")
    output = capsys.readouterr().out

    assert code == 0
    assert "Test Game" in output
    assert "480" in output
    assert "нет" in output


def test_prepare_and_run_via_cli(monkeypatch, config, game, capsys):
    write_config_files(config, [game])
    fake, _ = fake_steamless_run()
    monkeypatch.setattr("launcher.steamless.subprocess.run", fake)

    code = _run(config, "prepare", "Test", "Game")
    output = capsys.readouterr().out
    assert code == 0
    assert "подготовлена" in output
    assert (game.game_dir / "steam_appid.txt").is_file()

    class FakeProcess:
        pid = 4321

    monkeypatch.setattr("launcher.runner.subprocess.Popen", lambda *a, **k: FakeProcess())
    code = _run(config, "run", "test game")
    output = capsys.readouterr().out

    assert code == 0
    assert "PID 4321" in output


def test_prepare_full_offline_via_cli(monkeypatch, config, game, capsys):
    write_config_files(config, [game])
    fake, _ = fake_steamless_run()
    monkeypatch.setattr("launcher.steamless.subprocess.run", fake)

    code = _run(config, "prepare", "Test Game", "--full-offline")
    capsys.readouterr()

    assert code == 0
    settings = game.game_dir / "steam_settings"
    for name in ("offline.txt", "disable_networking.txt", "disable_overlay.txt"):
        assert (settings / name).is_file()


def test_unknown_game_returns_error(config, game, capsys):
    write_config_files(config, [game])

    code = _run(config, "prepare", "No", "Such", "Game")
    output = capsys.readouterr().out

    assert code == 1
    assert "не найдена" in output


def test_run_without_prepare_returns_error(config, game, capsys):
    write_config_files(config, [game])

    code = _run(config, "run", "Test Game")
    output = capsys.readouterr().out

    assert code == 1
    assert "не подготовлена" in output


def test_strip_via_cli(monkeypatch, config, game, capsys):
    write_config_files(config, [game])
    fake, _ = fake_steamless_run()
    monkeypatch.setattr("launcher.steamless.subprocess.run", fake)

    code = _run(config, "strip", "Test Game")
    output = capsys.readouterr().out

    assert code == 0
    assert "полностью переведена" in output
    settings = game.game_dir / "steam_settings"
    for name in ("offline.txt", "disable_networking.txt", "disable_overlay.txt"):
        assert (settings / name).is_file()


def test_restore_via_cli(monkeypatch, config, game, capsys):
    write_config_files(config, [game])
    fake, _ = fake_steamless_run()
    monkeypatch.setattr("launcher.steamless.subprocess.run", fake)

    assert _run(config, "prepare", "Test Game") == 0
    capsys.readouterr()

    code = _run(config, "restore", "Test Game")
    output = capsys.readouterr().out

    assert code == 0
    assert "восстановлена" in output
    assert (game.game_dir / "steam_api64.dll").read_bytes() == b"original-steam-api64"


def test_doctor_reports_tools(config, game, capsys):
    write_config_files(config, [game])
    config.backup_dir.mkdir(parents=True, exist_ok=True)

    code = _run(config, "doctor")
    output = capsys.readouterr().out

    assert code == 0
    assert "[OK] Steamless CLI" in output
    assert "[OK] Goldberg x64" in output
    assert "Test Game" in output


def test_invalid_config_returns_usage_error(tmp_path, capsys):
    bad_config = tmp_path / "bad.json"
    bad_config.write_text("{broken", encoding="utf-8")

    code = main(["--config", str(bad_config), "list"])
    captured = capsys.readouterr()

    assert code == 2
    assert "Ошибка конфигурации" in captured.err


def test_prepare_all_via_cli(monkeypatch, config, game, capsys):
    write_config_files(config, [game])
    fake, _ = fake_steamless_run()
    monkeypatch.setattr("launcher.steamless.subprocess.run", fake)

    code = _run(config, "prepare-all")
    output = capsys.readouterr().out

    assert code == 0
    assert "[OK" in output
    assert "Итого" in output
