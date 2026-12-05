"""Tests for Steamless discovery and invocation."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from launcher.errors import SteamlessError, ToolNotFoundError
from launcher.steamless import find_steamless_cli, find_unpacked_output, run_steamless
from tests.helpers import fake_steamless_run


def test_find_prefers_release_and_newest_framework(tools):
    older_release = tools["steamless_root"] / "Steamless.CLI" / "bin" / "Release" / "net6.0"
    older_release.mkdir(parents=True)
    (older_release / "Steamless.CLI.exe").write_bytes(b"older-release")

    found = find_steamless_cli(tools["steamless_root"])

    assert found == tools["steamless_release"]


def test_find_accepts_direct_cli_path(tools):
    assert find_steamless_cli(tools["steamless_release"]) == tools["steamless_release"]


def test_missing_steamless_root_raises(tmp_path):
    with pytest.raises(ToolNotFoundError, match="Steamless"):
        find_steamless_cli(tmp_path / "missing")


def test_missing_cli_raises_with_hint(tmp_path):
    root = tmp_path / "Steamless-master"
    root.mkdir()

    with pytest.raises(ToolNotFoundError, match="Steamless.CLI.exe"):
        find_steamless_cli(root)


def _make_cli(tmp_path: Path) -> Path:
    cli = tmp_path / "Steamless.CLI.exe"
    cli.write_bytes(b"cli")
    return cli


def test_run_steamless_returns_output(tmp_path, monkeypatch):
    cli = _make_cli(tmp_path)
    target = tmp_path / "Game.exe"
    target.write_bytes(b"MZ")
    fake, calls = fake_steamless_run()
    monkeypatch.setattr("launcher.steamless.subprocess.run", fake)

    output = run_steamless(cli, target, timeout=5)

    assert output == tmp_path / "Game.exe.unpacked.exe"
    assert output.read_bytes() == b"unpacked-exe"
    assert calls[0]["command"] == [str(cli), str(target)]
    assert calls[0]["kwargs"]["cwd"] == str(tmp_path)
    assert calls[0]["kwargs"]["timeout"] == 5


def test_run_steamless_detects_underscore_naming(tmp_path, monkeypatch):
    cli = _make_cli(tmp_path)
    target = tmp_path / "Game.exe"
    target.write_bytes(b"MZ")
    fake, _ = fake_steamless_run(output_name="Game_unpacked.exe")
    monkeypatch.setattr("launcher.steamless.subprocess.run", fake)

    output = run_steamless(cli, target)

    assert output == tmp_path / "Game_unpacked.exe"


def test_nonzero_exit_without_output_is_not_fatal(tmp_path, monkeypatch):
    cli = _make_cli(tmp_path)
    target = tmp_path / "Game.exe"
    target.write_bytes(b"MZ")
    fake, _ = fake_steamless_run(returncode=1, create_output=False)
    monkeypatch.setattr("launcher.steamless.subprocess.run", fake)

    assert run_steamless(cli, target) is None


def test_timeout_is_not_fatal(tmp_path, monkeypatch):
    cli = _make_cli(tmp_path)
    target = tmp_path / "Game.exe"
    target.write_bytes(b"MZ")

    def fake_run(command, **kwargs):
        raise subprocess.TimeoutExpired(command, 1)

    monkeypatch.setattr("launcher.steamless.subprocess.run", fake_run)

    assert run_steamless(cli, target, timeout=1) is None


def test_missing_target_raises(tmp_path):
    cli = _make_cli(tmp_path)

    with pytest.raises(SteamlessError, match="не найден"):
        run_steamless(cli, tmp_path / "Missing.exe")


def test_missing_cli_raises(tmp_path):
    target = tmp_path / "Game.exe"
    target.write_bytes(b"MZ")

    with pytest.raises(SteamlessError, match="Steamless.CLI.exe"):
        run_steamless(tmp_path / "Missing.exe", target)


def test_find_unpacked_output_ignores_target_and_old_files(tmp_path):
    target = tmp_path / "Game.exe"
    target.write_bytes(b"MZ")
    stale = tmp_path / "Game_unpacked.exe"
    stale.write_bytes(b"stale")

    assert find_unpacked_output(target, since=10**12) is None
