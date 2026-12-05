"""Shared helpers for the test suite."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

from launcher.config import AppConfig, Game


def make_pe(machine: int = 0x8664, payload: bytes = b"") -> bytes:
    """Build a minimal PE header with the requested machine type."""

    header = bytearray(0x40)
    header[0:2] = b"MZ"
    header[0x3C:0x40] = (0x40).to_bytes(4, "little")
    return bytes(header) + b"PE\0\0" + machine.to_bytes(2, "little") + payload


def game_entry(game: Game) -> dict[str, Any]:
    return {
        "name": game.name,
        "game_dir": str(game.game_dir),
        "exe": game.exe,
        "app_id": game.app_id,
        "engine": game.engine,
        "use_steamless": game.use_steamless,
        "use_goldberg": game.use_goldberg,
    }


def write_games_file(path: Path, games: list[Game]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps({"games": [game_entry(game) for game in games]}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def write_config_files(config: AppConfig, games: list[Game]) -> None:
    config.config_path.parent.mkdir(parents=True, exist_ok=True)
    config.config_path.write_text(
        json.dumps(config.to_dict(), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    write_games_file(config.games_file, games)


def fake_steamless_run(
    output_name: str = "Game.exe.unpacked.exe",
    content: bytes = b"unpacked-exe",
    returncode: int = 0,
    create_output: bool = True,
):
    """Return a subprocess.run replacement that emulates Steamless."""

    calls: list[dict[str, Any]] = []

    def fake_run(command, **kwargs):
        calls.append({"command": list(command), "kwargs": kwargs})
        if create_output:
            target = Path(command[1])
            (target.parent / output_name).write_bytes(content)
        return subprocess.CompletedProcess(command, returncode, stdout="steamless", stderr="")

    return fake_run, calls
