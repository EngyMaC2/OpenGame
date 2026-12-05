"""User-facing exception hierarchy."""

from __future__ import annotations


class LauncherError(Exception):
    """Base class for expected errors that should be shown without a traceback."""


class ConfigError(LauncherError):
    """Invalid or unreadable configuration / games database."""


class GameNotFoundError(LauncherError):
    """Requested game is not present in games.json."""


class ToolNotFoundError(LauncherError):
    """Steamless or Goldberg files could not be located."""


class PrepareError(LauncherError):
    """A game could not be prepared."""


class NotPreparedError(LauncherError):
    """The game has no active prepare manifest."""


class SteamlessError(LauncherError):
    """Steamless could not be started."""
