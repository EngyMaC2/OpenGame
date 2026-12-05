"""Optional minimal Tkinter GUI for the launcher."""

from __future__ import annotations

import logging
import queue
import threading

from .config import AppConfig, Game, load_games
from .errors import LauncherError
from .logging_setup import LOGGER_NAME
from .runner import is_prepared, prepare_game, restore_game, run_game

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
        self.log_queue: "queue.Queue[str]" = queue.Queue()

        self.root = tk.Tk()
        self.root.title("OpenGame Launcher")
        self.root.geometry("1000x640")
        self.root.minsize(760, 480)

        self.handler = _QueueHandler(self.log_queue)
        self.handler.setFormatter(logging.Formatter("%(asctime)s | %(levelname)s | %(message)s", "%H:%M:%S"))
        logging.getLogger(LOGGER_NAME).addHandler(self.handler)

        self._build()
        self._refresh()
        self.root.after(200, self._poll_logs)
        self.root.protocol("WM_DELETE_WINDOW", self._close)

    def _build(self) -> None:
        tk = self.tk
        top = tk.Frame(self.root, padx=8, pady=6)
        top.pack(fill="x")
        tk.Label(top, text="Игры:", font=("Segoe UI", 10, "bold")).pack(side="left")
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
        self.listbox.bind("<Double-Button-1>", lambda _event: self._on_run())
        paned.add(left, minsize=320, stretch="always")

        right = tk.Frame(paned)
        log_scroll = tk.Scrollbar(right)
        log_scroll.pack(side="right", fill="y")
        self.log_text = tk.Text(right, wrap="word", state="disabled", background="#111", foreground="#ddd")
        self.log_text.pack(side="left", fill="both", expand=True)
        log_scroll.configure(command=self.log_text.yview)
        self.log_text.configure(yscrollcommand=log_scroll.set)
        paned.add(right, minsize=380, stretch="always")

        buttons = tk.Frame(self.root, padx=8, pady=8)
        buttons.pack(fill="x")
        self.buttons: list = []
        for label, command in (
            ("Подготовить", self._on_prepare),
            ("Запустить", self._on_run),
            ("Восстановить", self._on_restore),
            ("Подготовить все", self._on_prepare_all),
            ("Обновить", self._refresh),
            ("Выход", self._close),
        ):
            button = tk.Button(buttons, text=label, command=command, width=16)
            button.pack(side="left", padx=3)
            self.buttons.append(button)

    def _refresh(self) -> None:
        selection = self.listbox.curselection()
        self.listbox.delete(0, "end")
        for game in self.games:
            status = "подготовлена" if is_prepared(self.config, game) else "не подготовлена"
            self.listbox.insert("end", f"{game.name}  —  {status}  [AppID {game.app_id}]")
        if selection and selection[0] < len(self.games):
            self.listbox.selection_set(selection[0])
        if not self.games:
            self.listbox.insert("end", "Список игр пуст — заполните games.json")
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

    def _on_prepare_all(self) -> None:
        if self.games:
            self._start("prepare-all", None)

    def _start(self, action: str, game: Game | None) -> None:
        if self.busy:
            return
        self.busy = True
        self.status.set("Выполняется...")
        for button in self.buttons:
            button.configure(state="disabled")

        def worker() -> None:
            try:
                if action == "prepare" and game is not None:
                    prepare_game(self.config, game)
                elif action == "restore" and game is not None:
                    restore_game(self.config, game)
                elif action == "run" and game is not None:
                    run_game(self.config, game)
                elif action == "prepare-all":
                    for item in self.games:
                        try:
                            prepare_game(self.config, item)
                        except LauncherError as exc:
                            logger.error("Не удалось подготовить '%s': %s", item.name, exc)
            except LauncherError as exc:
                logger.error("%s", exc)
            except Exception:  # noqa: BLE001 - keep the UI alive
                logger.exception("Непредвиденная ошибка.")
            finally:
                self.root.after(0, self._finish)

        threading.Thread(target=worker, daemon=True).start()

    def _finish(self) -> None:
        self.busy = False
        for button in self.buttons:
            button.configure(state="normal")
        self.status.set("Готово")
        self._refresh()

    def _poll_logs(self) -> None:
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
        logging.getLogger(LOGGER_NAME).removeHandler(self.handler)
        self.root.destroy()

    def run(self) -> None:
        self.root.mainloop()


def run_gui(config: AppConfig) -> int:
    try:
        import tkinter as tk
    except ImportError:
        print(
            "Tkinter не установлен. Установите пакет python3-tk (Linux) "
            "или используйте CLI-команды."
        )
        return 1

    try:
        games = load_games(config.games_file)
    except LauncherError as exc:
        print(f"Не удалось загрузить список игр: {exc}")
        return 1

    try:
        _LauncherApp(tk, config, games).run()
    except tk.TclError as exc:
        print(f"Не удалось открыть окно Tkinter: {exc}")
        return 1
    return 0
