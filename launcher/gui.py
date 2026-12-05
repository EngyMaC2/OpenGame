"""Lightweight Tkinter UI for OpenGame Launcher."""

from __future__ import annotations

import logging
import queue
import threading
from pathlib import Path

from .config import AppConfig, Game, append_game, load_games
from .errors import LauncherError, ToolNotFoundError
from .goldberg import find_goldberg_dlls
from .logging_setup import LOGGER_NAME
from .runner import (
    is_prepared,
    prepare_game,
    restore_game,
    run_game,
    strip_game,
)
from .steamless import find_steamless_cli

logger = logging.getLogger(__name__)


class _QueueHandler(logging.Handler):
    def __init__(self, log_queue: "queue.Queue[str]") -> None:
        super().__init__()
        self.log_queue = log_queue

    def emit(self, record: logging.LogRecord) -> None:
        try:
            self.log_queue.put(self.format(record))
        except Exception:  # noqa: BLE001 - logging must never break the UI
            pass


class _LauncherApp:
    def __init__(self, tk, config: AppConfig, games: list[Game]) -> None:
        self.tk = tk
        self.config = config
        self.games = games
        self.busy = False
        self.closed = False
        self.log_queue: "queue.Queue[str]" = queue.Queue()
        self.tools_status = self._detect_tools()

        self.root = tk.Tk()
        self.root.title("OpenGame Launcher")
        self.root.geometry("960x600")
        self.root.minsize(760, 480)

        self.handler = _QueueHandler(self.log_queue)
        self.handler.setFormatter(
            logging.Formatter("%(asctime)s | %(levelname)s | %(message)s", "%H:%M:%S")
        )
        logging.getLogger(LOGGER_NAME).addHandler(self.handler)

        self._build()
        self._refresh()
        self.root.after(200, self._poll_logs)
        self.root.protocol("WM_DELETE_WINDOW", self._close)

    def _build(self) -> None:
        tk = self.tk
        top = tk.Frame(self.root, padx=8, pady=6)
        top.pack(fill="x")
        tk.Label(
            top,
            text="Выберите игру и нажмите «Подготовить и запустить»",
            font=("Segoe UI", 10, "bold"),
        ).pack(side="left")
        self.status = tk.StringVar(value="Готово")
        tk.Label(top, textvariable=self.status, anchor="e").pack(side="right")

        paned = tk.PanedWindow(self.root, orient="horizontal", sashrelief="raised")
        paned.pack(fill="both", expand=True, padx=8, pady=4)

        left = tk.Frame(paned)
        scroll = tk.Scrollbar(left)
        scroll.pack(side="right", fill="y")
        self.listbox = tk.Listbox(left, yscrollcommand=scroll.set, activestyle="dotbox")
        self.listbox.pack(side="left", fill="both", expand=True)
        scroll.configure(command=self.listbox.yview)
        self.listbox.bind("<Double-Button-1>", lambda _event: self._on_prepare_and_run())
        paned.add(left, minsize=320, stretch="always")

        right = tk.Frame(paned)
        log_scroll = tk.Scrollbar(right)
        log_scroll.pack(side="right", fill="y")
        self.log_text = tk.Text(
            right, wrap="word", state="disabled", background="#111", foreground="#ddd"
        )
        self.log_text.pack(side="left", fill="both", expand=True)
        log_scroll.configure(command=self.log_text.yview)
        self.log_text.configure(yscrollcommand=log_scroll.set)
        paned.add(right, minsize=380, stretch="always")

        actions = tk.Frame(self.root, padx=8, pady=6)
        actions.pack(fill="x")
        self.buttons: list = []
        self.primary = tk.Button(
            actions,
            text="Подготовить и запустить",
            command=self._on_prepare_and_run,
            width=24,
            bg="#1f6f3f",
            fg="white",
            activebackground="#2e8b57",
            activeforeground="white",
        )
        self.primary.pack(side="left", padx=3)
        self.buttons.append(self.primary)
        for label, command, width in (
            ("Запустить", self._on_run, 12),
            ("Подготовить", self._on_prepare, 14),
            ("Полная очистка", self._on_strip, 18),
            ("Восстановить", self._on_restore, 14),
        ):
            button = tk.Button(actions, text=label, command=command, width=width)
            button.pack(side="left", padx=3)
            self.buttons.append(button)

        secondary = tk.Frame(self.root, padx=8, pady=4)
        secondary.pack(fill="x")
        for label, command, width in (
            ("Добавить игру", self._on_add_game, 16),
            ("Обновить", self._refresh, 12),
            ("Выход", self._close, 12),
        ):
            button = tk.Button(secondary, text=label, command=command, width=width)
            button.pack(side="left", padx=3)
            self.buttons.append(button)
        self.tools_var = tk.StringVar(value=self.tools_status)
        tk.Label(secondary, textvariable=self.tools_var, anchor="e").pack(side="right")

    def _detect_tools(self) -> str:
        parts: list[str] = []
        try:
            find_steamless_cli(self.config.steamless_dir)
            parts.append("Steamless: OK")
        except ToolNotFoundError:
            parts.append("Steamless: не найден")

        for arch in ("x64", "x86"):
            try:
                find_goldberg_dlls(self.config.goldberg_dir, arch)
                parts.append(f"Goldberg {arch}: OK")
                break
            except ToolNotFoundError:
                continue
        else:
            parts.append("Goldberg: не найден")
        return " | ".join(parts)

    def _refresh(self) -> None:
        selection = self.listbox.curselection()
        selected_index = selection[0] if selection else 0
        self.listbox.delete(0, "end")
        for game in self.games:
            status = "подготовлена" if is_prepared(self.config, game) else "не подготовлена"
            self.listbox.insert("end", f"{game.name}  —  {status}  [AppID {game.app_id}]")
        if self.games:
            if selected_index >= len(self.games):
                selected_index = 0
            self.listbox.selection_set(selected_index)
            self.listbox.see(selected_index)
        else:
            self.listbox.insert("end", "Список игр пуст — нажмите «Добавить игру»")
        self.status.set(f"Игр: {len(self.games)}")

    def _selected_game(self) -> Game | None:
        selection = self.listbox.curselection()
        if not selection or not self.games:
            self.status.set("Сначала выберите игру в списке")
            return None
        index = selection[0]
        if index >= len(self.games):
            return None
        return self.games[index]

    def _on_prepare_and_run(self) -> None:
        game = self._selected_game()
        if game is not None:
            self._start("prepare-run", game)

    def _on_prepare(self) -> None:
        game = self._selected_game()
        if game is not None:
            self._start("prepare", game)

    def _on_run(self) -> None:
        game = self._selected_game()
        if game is not None:
            self._start("run", game)

    def _on_restore(self) -> None:
        game = self._selected_game()
        if game is not None:
            self._start("restore", game)

    def _on_strip(self) -> None:
        game = self._selected_game()
        if game is None:
            return
        from tkinter import messagebox

        confirmed = messagebox.askyesno(
            "Полная очистка",
            f"Выполнить полную очистку '{game.name}'?\n\n"
            "Будут созданы offline.txt, disable_networking.txt и disable_overlay.txt. "
            "Оригинальные EXE/DLL сохранятся в бэкапе.",
            parent=self.root,
        )
        if confirmed:
            self._start("strip", game)

    def _on_add_game(self) -> None:
        from tkinter import filedialog, messagebox, simpledialog

        selected = filedialog.askopenfilename(
            title="Выберите .exe игры",
            filetypes=(("Исполняемые файлы", "*.exe"), ("Все файлы", "*.*")),
        )
        if not selected:
            return
        exe_path = Path(selected)
        name = simpledialog.askstring(
            "Название игры",
            "Введите название игры:",
            initialvalue=exe_path.stem,
            parent=self.root,
        )
        if not name:
            return
        app_id = simpledialog.askinteger(
            "Steam AppID",
            "Введите числовой AppID (из URL страницы игры в Steam):",
            parent=self.root,
            minvalue=0,
            maxvalue=2**31 - 1,
        )
        if app_id is None:
            return
        use_steamless = messagebox.askyesno(
            "Steamless",
            "Снимать защиту SteamStub через Steamless?",
            parent=self.root,
        )
        use_goldberg = messagebox.askyesno(
            "Goldberg",
            "Установить эмулятор Goldberg?",
            parent=self.root,
        )
        try:
            game = append_game(
                self.config,
                name=name,
                exe_path=exe_path,
                app_id=app_id,
                use_steamless=use_steamless,
                use_goldberg=use_goldberg,
            )
        except LauncherError as exc:
            messagebox.showerror("Ошибка", str(exc), parent=self.root)
            return

        self.games = load_games(self.config.games_file)
        self._refresh()
        for index, item in enumerate(self.games):
            if item.name == game.name:
                self.listbox.selection_clear(0, "end")
                self.listbox.selection_set(index)
                self.listbox.see(index)
                break
        self.status.set(f"Добавлена игра: {game.name}")

    def _start(self, action: str, game: Game | None) -> None:
        if self.busy:
            return
        self.busy = True
        self.status.set("Выполняется...")
        for button in self.buttons:
            button.configure(state="disabled")

        def worker() -> None:
            try:
                if action == "prepare-run" and game is not None:
                    if not is_prepared(self.config, game):
                        prepare_game(self.config, game)
                    run_game(self.config, game)
                elif action == "prepare" and game is not None:
                    prepare_game(self.config, game)
                elif action == "strip" and game is not None:
                    apply_bypass = bool(self.config.steam_api_bypass_dll)
                    if apply_bypass and not self.config.steam_api_bypass_dll.is_file():
                        logger.warning(
                            "Steam API Check Bypass не найден: %s. Пропускаю.",
                            self.config.steam_api_bypass_dll,
                        )
                        apply_bypass = False
                    strip_game(self.config, game, apply_bypass=apply_bypass)
                elif action == "restore" and game is not None:
                    restore_game(self.config, game)
                elif action == "run" and game is not None:
                    run_game(self.config, game)
            except LauncherError as exc:
                logger.error("%s", exc)
            except Exception:  # noqa: BLE001 - keep the UI alive
                logger.exception("Непредвиденная ошибка.")
            finally:
                try:
                    self.root.after(0, self._finish)
                except Exception:  # noqa: BLE001 - window may already be closed
                    pass

        threading.Thread(target=worker, daemon=True).start()

    def _finish(self) -> None:
        if self.closed:
            return
        self.busy = False
        for button in self.buttons:
            button.configure(state="normal")
        self.status.set("Готово")
        self._refresh()

    def _poll_logs(self) -> None:
        if self.closed:
            return
        lines: list[str] = []
        for _ in range(200):
            try:
                lines.append(self.log_queue.get_nowait())
            except queue.Empty:
                break
        if lines:
            self.log_text.configure(state="normal")
            self.log_text.insert("end", "\n".join(lines) + "\n")
            self.log_text.configure(state="disabled")
            self.log_text.see("end")
        self.root.after(200, self._poll_logs)

    def _close(self) -> None:
        if self.closed:
            return
        self.closed = True
        logging.getLogger(LOGGER_NAME).removeHandler(self.handler)
        self.root.destroy()

    def run(self) -> None:
        self.root.mainloop()


def run_gui(config: AppConfig, games: list[Game] | None = None) -> int:
    try:
        import tkinter as tk
    except ImportError:
        print(
            "Tkinter не установлен. Установите пакет python3-tk (Linux) "
            "или используйте консольный режим."
        )
        return 1

    try:
        games = games if games is not None else load_games(config.games_file)
    except LauncherError as exc:
        print(f"Не удалось загрузить список игр: {exc}")
        return 1

    try:
        _LauncherApp(tk, config, games).run()
    except tk.TclError as exc:
        print(f"Не удалось открыть окно Tkinter: {exc}")
        return 1
    return 0
