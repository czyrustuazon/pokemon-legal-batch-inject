"""Double-click this file, then drop a Gold, Silver, or Crystal .sav onto the window."""

from __future__ import annotations

import queue
import sys
import threading
import traceback
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, scrolledtext
from tkinterdnd2 import DND_FILES, TkinterDnD

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import gsc_save_inject as tool


def tool_cart():
    import gsc_cart
    return gsc_cart

BG = "#1c1c1c"
FG = "#f2f2f2"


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
        self.title("GSC save inject")
        self.geometry("680x780")
        self.minsize(520, 420)
        self.configure(bg=BG)
        self.jobs: queue.Queue = queue.Queue()
        self.busy = False

        self.drop = tk.Label(self, text="Drop a .sav here", bg="#2a2a2a", fg=FG,
                             font=("Segoe UI", 16), relief="ridge", bd=2, height=3)
        self.drop.pack(fill="x", padx=16, pady=(16, 8))

        opts = tk.Frame(self, bg=BG)
        opts.pack(fill="x", padx=16, pady=4)
        tk.Label(opts, text="Species", bg=BG, fg=FG, font=("Segoe UI", 10)).grid(row=0, column=0, sticky="w")
        self.species = tk.StringVar(value="all")
        tk.Entry(opts, textvariable=self.species, width=44).grid(row=0, column=1, sticky="we", padx=8)
        tk.Label(opts, text="Min level", bg=BG, fg=FG, font=("Segoe UI", 10)).grid(row=0, column=2, sticky="w")
        self.level = tk.StringVar(value="1")
        tk.Spinbox(opts, from_=1, to=100, textvariable=self.level, width=5).grid(row=0, column=3, padx=(8, 0))
        tk.Label(opts, text="Shiny. all = every species the save is missing, none, or e.g. Pikachu, 6, Lugia",
                 bg=BG, fg="#9a9a9a", font=("Segoe UI", 8)).grid(row=1, column=1, sticky="w", padx=8)
        tk.Label(opts, text="Not shiny", bg=BG, fg=FG, font=("Segoe UI", 10)).grid(row=2, column=0, sticky="w", pady=(6, 0))
        self.plain = tk.StringVar(value="Mew, Celebi")
        tk.Entry(opts, textvariable=self.plain, width=44).grid(row=2, column=1, sticky="we", padx=8, pady=(6, 0))
        tk.Label(opts, text="Added non-shiny from legal events; skipped if the save already has a non-shiny one",
                 bg=BG, fg="#9a9a9a", font=("Segoe UI", 8)).grid(row=3, column=1, sticky="w", padx=8)
        opts.columnconfigure(1, weight=1)

        self.fix = tk.BooleanVar(value=True)
        tk.Checkbutton(self, text="Rebuild Pokemon the save already has that fail the legality check (same slot)",
                       variable=self.fix, bg=BG, fg=FG, selectcolor="#333333", activebackground=BG,
                       activeforeground=FG, font=("Segoe UI", 9)).pack(anchor="w", padx=12)
        self.in_place = tk.BooleanVar(value=False)
        tk.Checkbutton(self, text="Replace the dropped save (a backup is kept beside it). Off: write to the out folder.",
                       variable=self.in_place, bg=BG, fg=FG, selectcolor="#333333", activebackground=BG,
                       activeforeground=FG, font=("Segoe UI", 9)).pack(anchor="w", padx=12)

        buttons = tk.Frame(self, bg=BG)
        buttons.pack(fill="x", padx=16, pady=8)
        self.go = tk.Button(buttons, text="Browse and inject…", command=lambda: self.browse(False), font=("Segoe UI", 10))
        self.go.pack(side="left")
        self.chk = tk.Button(buttons, text="Check legality only…", command=lambda: self.browse(True), font=("Segoe UI", 10))
        self.chk.pack(side="left", padx=8)

        cart = tk.LabelFrame(self, text=" Game Boy cartridge (N64 Transfer Pak on the raphnet adapter) ",
                             bg=BG, fg=FG, font=("Segoe UI", 9))
        cart.pack(fill="x", padx=16, pady=(0, 8))
        row1 = tk.Frame(cart, bg=BG)
        row1.pack(fill="x", padx=8, pady=(6, 2))
        self.c_info = tk.Button(row1, text="Cart info", font=("Segoe UI", 10),
                                command=lambda: self.run_job("Cartridge info", lambda: tool_cart().describe(tool_cart().cart_info())))
        self.c_info.pack(side="left")
        self.c_backup = tk.Button(row1, text="Back up cart save", font=("Segoe UI", 10), command=self.cart_backup)
        self.c_backup.pack(side="left", padx=8)
        self.c_write = tk.Button(row1, text="Write a save to the cart…", font=("Segoe UI", 10), command=self.cart_write)
        self.c_write.pack(side="left")
        row2 = tk.Frame(cart, bg=BG)
        row2.pack(fill="x", padx=8, pady=(2, 8))
        tk.Label(row2, text="In-game time", bg=BG, fg=FG, font=("Segoe UI", 10)).pack(side="left")
        self.c_day = tk.StringVar(value="Friday")
        days = tk.OptionMenu(row2, self.c_day, "Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday")
        days.configure(width=10, font=("Segoe UI", 9))
        days.pack(side="left", padx=8)
        self.c_clock = tk.StringVar(value="20:34")
        tk.Entry(row2, textvariable=self.c_clock, width=6).pack(side="left")
        self.c_set = tk.Button(row2, text="Set time", font=("Segoe UI", 10), command=self.cart_set_time)
        self.c_set.pack(side="left", padx=8)
        self.c_read = tk.Button(row2, text="Read time", font=("Segoe UI", 10),
                                command=lambda: self.run_job("Reading the in-game time", lambda: tool_cart().show_time()))
        self.c_read.pack(side="left")
        self.buttons = [self.go, self.chk, self.c_info, self.c_backup, self.c_write, self.c_set, self.c_read]

        self.log = scrolledtext.ScrolledText(self, height=14, bg="#111111", fg="#d0d0d0",
                                             font=("Consolas", 9), relief="flat")
        self.log.pack(fill="both", expand=True, padx=16, pady=(0, 16))
        self.write("Drop a Gold, Silver, or Crystal save (English / European).\n")
        self.write("Every Pokemon added is shiny, carries the trainer name and ID from the save, and must pass PKHeX's legality check.\n")
        self.write("Mew and Celebi can never be the player's own on a cartridge save; they come from a legal event and keep its trainer.\n")
        self.write("Dropping a save injects. Use \"Check legality only\" to just inspect one.\n")
        self.write("Cartridge buttons need the raphnet adapter, a controller, a Transfer Pak and the cartridge. "
                   "Nothing is written until the cartridge reads back identically twice, "
                   "and the cartridge's save is always backed up to cart_backups first.\n\n")

        self.drop.drop_target_register(DND_FILES)
        self.drop.dnd_bind("<<Drop>>", self._dropped)
        self.after(100, self._poll)

    def write(self, text: str) -> None:
        self.log.insert("end", text)
        self.log.see("end")

    def browse(self, check_only: bool) -> None:
        path = filedialog.askopenfilename(
            title="Gold / Silver / Crystal save",
            filetypes=[("GBC save", "*.sav"), ("All files", "*.*")],
            initialdir=str(HERE.parent),
        )
        if path:
            self.start(Path(path), check_only)

    def _dropped(self, event) -> None:
        savs = [Path(p) for p in _split_drop(event.data) if p.lower().endswith(".sav")]
        if len(savs) != 1:
            self.write("Drop one .sav.\n")
            return
        self.start(savs[0], False)

    def run_job(self, title: str, func) -> None:
        if self.busy:
            self.write("Already working.\n")
            return
        self.busy = True
        for b in self.buttons:
            b.configure(state="disabled")
        self.write(f"\n{title}…\n")

        def work():
            try:
                self.jobs.put(f"{func()}\n")
            except SystemExit as exc:
                self.jobs.put(f"{exc}\n")
            except Exception:
                self.jobs.put(traceback.format_exc())
            self.jobs.put(None)

        threading.Thread(target=work, daemon=True).start()

    def cart_backup(self) -> None:
        def job():
            path, info = tool_cart().backup()
            return f"Cartridge: {tool_cart().describe(info)}\nBacked up to {path}"
        self.run_job("Backing up the cartridge save (two reads, compared)", job)

    def cart_write(self) -> None:
        path = filedialog.askopenfilename(
            title="Save to put on the cartridge",
            filetypes=[("GBC save", "*.sav"), ("All files", "*.*")],
            initialdir=str(HERE / "out"),
        )
        if not path:
            return
        sav = Path(path)
        if not messagebox.askyesno(
                "Write to cartridge",
                f"Replace the save on the cartridge with\n\n{sav.name}\n\n"
                "The cartridge's current save is backed up to cart_backups first, "
                "and the result is verified afterwards."):
            return
        self.run_job(f"Writing {sav} to the cartridge", lambda: tool_cart().write_save(sav))

    def cart_set_time(self) -> None:
        when = f"{self.c_day.get()} {self.c_clock.get().strip()}"
        try:
            tool_cart().parse_when(when)
        except SystemExit as exc:
            self.write(f"{exc}\n")
            return
        self.run_job(f"Setting the in-game time to {when}", lambda: tool_cart().set_time(when))

    def start(self, sav: Path, check_only: bool) -> None:
        if self.busy:
            self.write("Already working.\n")
            return
        try:
            level = max(1, min(100, int(self.level.get())))
        except ValueError:
            self.write("Min level must be a number from 1 to 100.\n")
            return
        species = self.species.get().strip() or "all"
        self.busy = True
        for b in self.buttons:
            b.configure(state="disabled")
        self.drop.configure(text=sav.name)
        self.write(f"\n{sav}\n")
        args = (sav, check_only, species, self.plain.get().strip(), level, self.in_place.get(), self.fix.get())
        threading.Thread(target=self._run, args=args, daemon=True).start()

    def _run(self, sav: Path, check_only: bool, species: str, plain: str, level: int,
             in_place: bool, fix: bool) -> None:
        try:
            if check_only:
                self.jobs.put(tool.check(sav) + "\n")
            else:
                self.jobs.put(tool.inject(sav, species, level, in_place, plain=plain, fix_illegal=fix) + "\n")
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
                    for b in self.buttons:
                        b.configure(state="normal")
                    self.drop.configure(text="Drop a .sav here")
                else:
                    self.write(item)
        except queue.Empty:
            pass
        self.after(100, self._poll)


if __name__ == "__main__":
    App().mainloop()
