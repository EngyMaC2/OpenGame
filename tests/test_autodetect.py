"""Tests for automatic Steamless/Goldberg discovery."""

from __future__ import annotations

import json
import os
from dataclasses import replace
from pathlib import Path

import pytest

from launcher.app import build_config
from launcher.autodetect import (
    autodetect_config,
    discover_goldberg,
    discover_steamless,
)


def test_discover_steamless_in_nested_folder(tmp_path):
    cli_dir = (
        tmp_path
        / "tools"
        / "Steamless-master"
        / "Steamless.CLI"
        / "bin"
        / "Release"
        / "net8.0"
    )
    cli_dir.mkdir(parents=True)
    (cli_dir / "Steamless.CLI.exe").write_bytes(b"cli")

    assert discover_steamless(tmp_path) == tmp_path / "tools" / "Steamless-master"


def test_discover_goldberg(tmp_path):
    release = tmp_path / "goldberg_emulator-master" / "release"
    release.mkdir(parents=True)
    (release / "steam_api64.dll").write_bytes(b"dll")

    assert discover_goldberg(tmp_path) == tmp_path / "goldberg_emulator-master"


def test_discover_returns_none_when_tools_are_missing(tmp_path):
    assert discover_steamless(tmp_path) is None
    assert discover_goldberg(tmp_path) is None


def test_autodetect_updates_stale_tool_paths(tmp_path, tools):
    config = replace(
        build_config_base(tmp_path),
        steamless_dir=tmp_path / "missing" / "Steamless",
        goldberg_dir=tmp_path / "missing" / "Goldberg",
    )

    changed = autodetect_config(config, tmp_path)

    assert changed is True
    assert config.steamless_dir == tools["steamless_root"]
    assert config.goldberg_dir == tools["goldberg_root"]


def test_autodetect_keeps_valid_config(tmp_path, config):
    changed = autodetect_config(config, tmp_path)

    assert changed is False
    assert config.steamless_dir.name == "Steamless-master"
    assert config.goldberg_dir.name == "goldberg_emulator-master"


def test_autodetect_relocates_orphaned_runtime_dirs(tmp_path, config):
    project_root = tmp_path / "project"
    config = replace(
        config,
        backup_dir=tmp_path / "gone" / "backups",
        log_dir=tmp_path / "gone" / "logs",
        games_file=tmp_path / "gone" / "games.json",
    )

    changed = autodetect_config(config, project_root)

    assert changed is True
    assert config.backup_dir == project_root / "launcher" / "backups"
    assert config.log_dir == project_root / "launcher" / "logs"
    assert config.games_file == project_root / "launcher" / "games.json"


@pytest.mark.skipif(os.name == "nt", reason="POSIX-only path relocation")
def test_autodetect_relocates_windows_paths_on_posix(tmp_path, config):
    project_root = tmp_path / "project"
    config = replace(
        config,
        backup_dir=Path(r"D:\OPENGAME\launcher\backups"),
        log_dir=Path(r"D:\OPENGAME\launcher\logs"),
    )

    changed = autodetect_config(config, project_root)

    assert changed is True
    assert config.backup_dir == project_root / "launcher" / "backups"
    assert config.log_dir == project_root / "launcher" / "logs"


def test_build_config_detects_and_saves_paths(tmp_path, tools):
    config_path = tmp_path / "launcher" / "config.json"
    config_path.parent.mkdir()
    config_path.write_text(
        json.dumps(
            {
                "steamless_dir": "missing-steamless",
                "goldberg_dir": "missing-goldberg",
                "backup_dir": "backups",
                "log_dir": "logs",
                "games_file": "games.json",
            }
        ),
        encoding="utf-8",
    )

    config = build_config(tmp_path, config_path)

    assert config.steamless_dir == tools["steamless_root"]
    assert config.goldberg_dir == tools["goldberg_root"]
    saved = json.loads(config_path.read_text(encoding="utf-8"))
    assert saved["steamless_dir"] == str(tools["steamless_root"])
    assert saved["goldberg_dir"] == str(tools["goldberg_root"])


def build_config_base(tmp_path):
    from launcher.config import AppConfig

    return AppConfig(
        config_path=tmp_path / "launcher" / "config.json",
        steamless_dir=tmp_path / "Steamless-master",
        goldberg_dir=tmp_path / "goldberg_emulator-master",
        backup_dir=tmp_path / "backups",
        log_dir=tmp_path / "logs",
        games_file=tmp_path / "games.json",
        steamless_timeout=10,
    )
