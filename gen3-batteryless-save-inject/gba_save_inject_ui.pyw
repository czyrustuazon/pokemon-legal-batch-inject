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

import gba_save_inject as tool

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
        self.title("GBA save inject")
        self.geometry("560x480")
        self.minsize(480, 360)
        self.configure(bg="#1c1c1c")
        self.jobs: queue.Queue = queue.Queue()
        self.busy = False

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
        self.write("Drop the .gba with it, or leave the only ROM next to the save.\n")
        self.write("Results go in the out folder next to this tool. The original ROM is not changed.\n")
        self.write("LeafGreen (U) is patched automatically. The other games need a ROM that already keeps its save at the end of the file.\n\n")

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
            self.start(Path(path), None)

    def _dropped(self, event) -> None:
        paths = [Path(p) for p in _split_drop(event.data)]
        savs = [p for p in paths if p.suffix.lower() == ".sav"]
        roms = [p for p in paths if p.suffix.lower() == ".gba"]
        if len(savs) != 1:
            self.write("Drop one .sav. A .gba can be dropped with it.\n")
            return
        self.start(savs[0], roms[0] if roms else None)

    def start(self, sav: Path, rom: Path | None) -> None:
        if self.busy:
            self.write("Already working.\n")
            return
        self.busy = True
        self.go.configure(state="disabled")
        self.drop.configure(text=sav.name)
        self.write(f"\n{sav}\n")
        threading.Thread(target=self._run, args=(sav, rom), daemon=True).start()

    def _run(self, sav: Path, rom: Path | None) -> None:
        try:
            if rom is None:
                rom = tool.find_rom(sav)
            self.jobs.put(tool.inject(sav, rom) + "\n")
        except SystemExit as exc:
            self.jobs.put(f"{exc}\n")
        except Exception:
            self.jobs.put(traceback.format_exc())
        self.jobs.put(None)

    def _poll(self) -> None:
        try:
            while True:
                item = self.jobs.get_nowait()
                if item is None:
                    self.busy = False
                    self.go.configure(state="normal")
                else:
                    self.write(item)
        except queue.Empty:
            pass
        self.after(100, self._poll)


if __name__ == "__main__":
    App().mainloop()
