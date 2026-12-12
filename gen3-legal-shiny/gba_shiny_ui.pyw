"""Double-click this file, then drop a Gen 3 .sav onto the window."""

from __future__ import annotations

import queue
import sys
import threading
import traceback
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, scrolledtext
from tkinterdnd2 import DND_FILES, TkinterDnD

import gba_legal_shiny as tool

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))


def _split_drop(data: str) -> list[str]:
    files = []
    token = ""
    quoted = False
    for ch in data:
        if ch == "{":
            quoted = True
            token = ""
        elif ch == "}":
            quoted = False
            files.append(token)
            token = ""
        elif ch == " " and not quoted:
            if token:
                files.append(token)
                token = ""
        else:
            token += ch
    if token:
        files.append(token)
    return files


class App(TkinterDnD.Tk):
    def __init__(self):
        super().__init__()
        self.title("Gen 3 shiny save")
        self.geometry("560x480")
        self.minsize(480, 360)
        self.configure(bg="#1c1c1c")
        self.jobs: queue.Queue = queue.Queue()
        self.busy = False
        self.path: Path | None = None

        self.drop = tk.Label(
            self,
            text="Drop a .sav here",
            bg="#2a2a2a",
            fg="#f2f2f2",
            font=("Segoe UI", 16),
            relief="ridge",
            bd=2,
            height=4,
        )
        self.drop.pack(fill="x", padx=16, pady=(16, 8))

        buttons = tk.Frame(self, bg="#1c1c1c")
        buttons.pack(fill="x", padx=16, pady=8)
        self.go = tk.Button(buttons, text="Browse for a save…", command=self.browse, font=("Segoe UI", 10))
        self.go.pack(side="left")

        self.log = scrolledtext.ScrolledText(
            self, height=12, bg="#111111", fg="#d0d0d0", font=("Consolas", 9), relief="flat"
        )
        self.log.pack(fill="both", expand=True, padx=16, pady=(0, 16))
        self.write("Drop a Ruby, Sapphire, Emerald, FireRed, or LeafGreen save.\n")
        self.write("Events and in-game trades are left alone. Backups beside the save are removed when every Pokemon passes.\n\n")

        self.drop.drop_target_register(DND_FILES)
        self.drop.dnd_bind("<<Drop>>", self._dropped)
        self.after(100, self._poll)

    def write(self, text: str) -> None:
        self.log.insert("end", text)
        self.log.see("end")

    def browse(self) -> None:
        path = filedialog.askopenfilename(
            title="Gen 3 save",
            filetypes=[("GBA save", "*.sav"), ("All files", "*.*")],
            initialdir=str(HERE),
        )
        if path:
            self.start(Path(path))

    def start(self, path: Path) -> None:
        if self.busy:
            self.write("Already working.\n")
            return
        if path.suffix.lower() != ".sav":
            self.write(f"Not a .sav: {path.name}\n")
            return
        self.busy = True
        self.path = path
        self.go.configure(state="disabled")
        self.drop.configure(text=path.name)
        self.write(f"\n{path}\n")
        threading.Thread(target=self._run, args=(path, True, True, False), daemon=True).start()

    def _run(self, path: Path, regenerate: bool, randomize: bool, fix: bool) -> None:
        try:
            if regenerate:
                tool.rewrite(path, "AURUM", 12345)
                self.jobs.put("Every Pokemon was regenerated as its own shiny.\n")
                if randomize:
                    tool.randomize_trainers(path, None)
                    self.jobs.put("Each shiny has its own trainer name, trainer ID, and secret ID.\n")
            failures = tool.fix_encounters(path, None)
            self.jobs.put("PKHeX checked every Pokemon and fixed what it rejected.\n")
            if failures:
                self.jobs.put(f"There are {failures} failures. See afailed.txt\n")
            else:
                self.jobs.put("No legality failures found.\n")
            self.jobs.put("Done.\n")
        except Exception:
            self.jobs.put(traceback.format_exc() + "\n")
        finally:
            self.jobs.put(None)

    def _poll(self) -> None:
        try:
            while True:
                item = self.jobs.get_nowait()
                if item is None:
                    self.busy = False
                    self.go.configure(state="normal")
                    self.drop.configure(text="Drop a .sav here")
                else:
                    self.write(item)
        except queue.Empty:
            pass
        self.after(100, self._poll)

    def _dropped(self, event) -> None:
        files = _split_drop(event.data)
        if files:
            self.start(Path(files[0]))


if __name__ == "__main__":
    App().mainloop()
