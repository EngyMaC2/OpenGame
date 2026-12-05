# AGENTS.md

## Project

OpenGame is a Python 3.10+ offline launcher for legally owned Steam games. It
wraps Steamless (SteamStub removal) and Goldberg (Steam API emulation) behind a
small Tkinter app and a CLI.

- Entry point: `python OpenGame.py`
- Package: `launcher/`
- Tests: `tests/`
- Config: `launcher/config.json`
- Game list: `launcher/games.json`

## Useful commands

```bash
python -m pytest -q
python -m launcher doctor
python -m launcher list
python -m launcher strip "Example Game"
python OpenGame.py --console
```

## Git workflow

- After finishing a task, commit the intended changes and push them to the
  current feature branch on GitHub.
- If an open pull request exists for the branch, update it; do not create a
  duplicate PR.
- Never push directly to `main` or `master`.
- Run the test suite before committing code changes.
