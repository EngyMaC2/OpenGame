#!/usr/bin/env python3
"""One-file entry point for OpenGame Launcher.

Run ``python OpenGame.py``, choose a game in the window and press
«Подготовить и запустить». Steamless and Goldberg are discovered automatically.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from launcher.app import main  # noqa: E402


def cli() -> int:
    parser = argparse.ArgumentParser(
        description="OpenGame Launcher — выберите игру и запустите её офлайн."
    )
    parser.add_argument(
        "--console",
        action="store_true",
        help="Консольный режим без графического окна.",
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=None,
        metavar="PATH",
        help="Путь к config.json (по умолчанию launcher/config.json).",
    )
    args = parser.parse_args()
    return main(PROJECT_ROOT, console_only=args.console, config_path=args.config)


if __name__ == "__main__":
    raise SystemExit(cli())
