"""Tests for the single-file friendly console bootstrap."""

from __future__ import annotations

from launcher.app import run_console


def test_console_mode_with_empty_games(config, monkeypatch, capsys):
    monkeypatch.setattr("builtins.input", lambda *args, **kwargs: "n")

    assert run_console(config) == 0
    output = capsys.readouterr().out
    assert "Список игр пуст" in output


def test_console_mode_exits_on_zero(config, game, monkeypatch, capsys):
    from tests.helpers import write_config_files

    write_config_files(config, [game])
    answers = iter(["0"])
    monkeypatch.setattr("builtins.input", lambda *args, **kwargs: next(answers))

    assert run_console(config) == 0
    output = capsys.readouterr().out
    assert "Test Game" in output
    assert "не подготовлена" in output
