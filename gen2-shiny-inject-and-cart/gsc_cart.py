"""Read and write a real Gold, Silver, or Crystal cartridge through an N64 Transfer Pak
on a raphnet-tech N64-to-USB adapter (V3 / advXarch).

  python gsc_cart.py info                 what cartridge is in the Transfer Pak
  python gsc_cart.py backup               copy the cartridge's save to cart_backups/
  python gsc_cart.py write <save.sav>     put a save on the cartridge (backs up first, verifies after)
  python gsc_cart.py time                 show the in-game day and time
  python gsc_cart.py time "Fri 20:34"     set the in-game day and time

The hardware work is done by cart/tpak.exe, built from raphnet's library (GPL v3).
This file adds the safety rules:

- Nothing is read or written until the cartridge header reads correctly twice in a
  row with identical bytes. A dirty or loose cartridge gives garbled or changing
  bytes, and writing through it would corrupt the save.
- Every write is preceded by a backup, made from two identical reads of the cartridge.
- After writing, tpak.exe compares the cartridge with the file, and then the
  cartridge is read once more, separately, and compared again.
- Setting the time changes only the cartridge clock, never the save.
"""

from __future__ import annotations

import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
TPAK = HERE / "cart" / "tpak.exe"
BACKUP_DIR = HERE / "cart_backups"
SRAM_LEN = 0x8000

WEEKDAYS = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]

# The game shows the cartridge clock plus a start time stored in the save at
# new game (wStartDay/Hour/Minute/Second). Same place in Gold, Silver and Crystal.
START_TIME_AT = 0x2044
CHECK_VALUE_AT = 0x2008
CHECK_VALUE = 0x63
# The game folds the clock's day count back below 140 and clears daily timers
# when it is higher. 140 is a multiple of 7, so the weekday is unaffected.
RTC_DAY_LIMIT = 140

HINT = ("Reseat the cartridge in the Transfer Pak and the Transfer Pak in the controller, "
        "clean the cartridge contacts with isopropyl alcohol, and keep the controller still while it reads.")


# ---------------------------------------------------------------- tpak.exe

def _tpak(*args: str, timeout: int = 600) -> tuple[bool, dict[str, str], str]:
    if not TPAK.exists():
        raise SystemExit(f"Missing {TPAK}. Build it with: sh cart/build.sh")
    try:
        proc = subprocess.run([str(TPAK), *args], capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=timeout,
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except subprocess.TimeoutExpired:
        raise SystemExit("The Transfer Pak stopped answering. Nothing more was done.\n" + HINT)
    fields: dict[str, str] = {}
    for line in proc.stdout.splitlines():
        key, _, rest = line.strip().partition(" ")
        if key.isupper() and key not in fields:
            fields[key] = rest.strip()
    return proc.returncode == 0 and "ERROR" not in fields, fields, proc.stdout


def _fail(fields: dict[str, str], what: str) -> SystemExit:
    reason = fields.get("ERROR", "no answer from the adapter")
    if "no raphnet adapter" in reason:
        return SystemExit(f"{what}: {reason}. Plug the raphnet adapter into the PC (N64 mode) and try again.")
    return SystemExit(f"{what}: {reason}.\n{HINT}")


def game_of(title: str) -> str | None:
    if title.startswith(("POKEMON_GLD", "POKEMON_SLV")):
        return "Gold/Silver"
    if title.startswith("PM_CRYSTAL"):
        return "Crystal"
    return None


def cart_info() -> dict:
    """Read the header twice; both reads must pass the header checksum and match byte for byte."""
    reads = []
    for _ in range(2):
        ok, fields, _out = _tpak("info", timeout=60)
        if not ok:
            raise _fail(fields, "Could not read the cartridge")
        reads.append(fields)
    if reads[0].get("HEADER") != reads[1].get("HEADER"):
        raise SystemExit("The cartridge header read differently twice in a row, so the connection is unreliable.\n" + HINT)
    f = reads[0]
    title = "".join(ch for ch in f.get("TITLE", "") if ch.isprintable()).strip()
    info = {"title": title, "type": f.get("TYPE", ""), "ram": int(f.get("RAM", "0")), "game": game_of(title)}
    return info


def require_pokemon_cart() -> dict:
    info = cart_info()
    if not info["game"]:
        raise SystemExit(f"The cartridge is '{info['title']}', not Pokemon Gold, Silver, or Crystal.")
    if info["ram"] != SRAM_LEN:
        raise SystemExit(f"The cartridge reports {info['ram']} bytes of save RAM, expected {SRAM_LEN}.")
    return info


def describe(info: dict) -> str:
    return f"{info['title']} ({info['game'] or 'not a Gold/Silver/Crystal cartridge'}), {info['type']}, save RAM {info['ram']} bytes"


# ---------------------------------------------------------------- save RAM

def _read_ram(dest: Path) -> bytes:
    ok, fields, _out = _tpak("backup", str(dest))
    if not ok or not dest.exists():
        raise _fail(fields, "Reading the cartridge save failed")
    data = dest.read_bytes()
    if len(data) != SRAM_LEN:
        raise SystemExit(f"Read {len(data)} bytes from the cartridge, expected {SRAM_LEN}.")
    return data


def read_twice() -> bytes:
    with tempfile.TemporaryDirectory() as tmp:
        a = _read_ram(Path(tmp) / "a.sav")
        b = _read_ram(Path(tmp) / "b.sav")
    if a != b:
        raise SystemExit("Two reads of the cartridge save differ, so the connection is unreliable. Nothing was written.\n" + HINT)
    return a


def backup(label: str = "") -> tuple[Path, dict]:
    """Copy the cartridge's save to cart_backups/, from two identical reads."""
    info = require_pokemon_cart()
    data = read_twice()
    BACKUP_DIR.mkdir(exist_ok=True)
    stamp = datetime.now().strftime("%Y-%m-%d %H%M%S")
    name = f"{info['title'][:11]} - CART BACKUP{(' ' + label) if label else ''} {stamp}.sav"
    path = BACKUP_DIR / name
    path.write_bytes(data)
    return path, info


def write_save(sav_path: Path) -> str:
    """Write a save to the cartridge: check it, back up the cartridge, write, verify, re-read."""
    import gsc_save_inject as tool

    sram, _footer = tool.split_save(sav_path.read_bytes())
    game = tool.detect(sram)  # also proves the save's checksum is right
    name, tid = tool.trainer(sram)

    backup_path, info = backup("before write")
    if info["game"] != game:
        raise SystemExit(f"The save is {game} but the cartridge is {info['title']} ({info['game']}). Nothing was written.\n"
                         f"(Cartridge save backed up to {backup_path})")

    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "write.sav"
        src.write_bytes(sram)
        ok, fields, _out = _tpak("write", str(src))
        if not ok:
            raise SystemExit(f"Writing failed: {fields.get('ERROR', 'no answer from the adapter')}.\n"
                             f"The cartridge's previous save is in {backup_path}.\n{HINT}")
        again = _read_ram(Path(tmp) / "check.sav")
    if again != sram:
        raise SystemExit(f"The written save verified, but a second read of the cartridge differs.\n"
                         f"The cartridge's previous save is in {backup_path}.\n{HINT}")
    return (f"Cartridge: {describe(info)}\n"
            f"Wrote {sav_path.name} ({game} save of {name}, {tid:05}).\n"
            f"Verified twice: by tpak right after writing, and by a separate read of the whole cartridge.\n"
            f"The cartridge's previous save: {backup_path}\n"
            f"The cartridge clock was not changed.")


# ---------------------------------------------------------------- clock

def _parse_rtc(fields: dict[str, str]) -> dict:
    sec, minute, hour, daylo, dh = (int(x) for x in fields["RTC"].split())
    save = bytes(int(x, 16) for x in fields["SAVE2000"].split())
    if save[CHECK_VALUE_AT - 0x2000] != CHECK_VALUE:
        raise SystemExit("The cartridge has no valid save, so the in-game time can't be worked out.")
    sd, sh, sm, ss = save[START_TIME_AT - 0x2000:START_TIME_AT - 0x2000 + 4]
    return {"rtc": (daylo | (dh & 1) << 8, hour, minute, sec), "halted": bool(dh & 0x40),
            "carry": bool(dh & 0x80), "start": (sd, sh, sm, ss)}


def game_time(rtc: tuple[int, int, int, int], start: tuple[int, int, int, int]) -> tuple[int, int, int, int]:
    """(weekday, hour, minute, second) as the game computes it (FixTime in the disassembly)."""
    d, h, m, s = rtc
    sd, sh, sm, ss = start
    s2 = ss + s
    c = s2 >= 60
    m2 = sm + m + c
    c = m2 >= 60
    h2 = sh + h + c
    c = h2 >= 24
    day = (sd + (d & 0xFF) + c) & 0xFF
    return day % 7, h2 % 24, m2 % 60, s2 % 60


def fmt(t: tuple[int, int, int, int]) -> str:
    return f"{WEEKDAYS[t[0]]} {t[1]:02}:{t[2]:02}"


def read_time() -> tuple[dict, dict]:
    info = require_pokemon_cart()
    ok, fields, _out = _tpak("rtc", timeout=60)
    if not ok:
        raise _fail(fields, "Reading the cartridge clock failed")
    return info, _parse_rtc(fields)


def show_time() -> str:
    info, st = read_time()
    lines = [f"Cartridge: {describe(info)}", f"In-game time: {fmt(game_time(st['rtc'], st['start']))}"]
    if st["halted"] or st["carry"]:
        lines.append("The cartridge clock is stopped or has overflowed; the game will probably ask to reset the time.")
    return "\n".join(lines)


def parse_when(text: str) -> tuple[int, int, int]:
    """'Fri 20:34', 'friday 8:05' -> (weekday, hour, minute)."""
    parts = text.replace(",", " ").split()
    if len(parts) != 2 or ":" not in parts[1]:
        raise SystemExit("Give the time as a day and 24-hour time, e.g. \"Fri 20:34\".")
    day = parts[0].lower()
    matches = [i for i, w in enumerate(WEEKDAYS) if w.lower().startswith(day[:3]) and len(day) >= 2]
    if len(matches) != 1:
        raise SystemExit(f"Unknown day '{parts[0]}'.")
    hh, _, mm = parts[1].partition(":")
    try:
        hour, minute = int(hh), int(mm)
    except ValueError:
        raise SystemExit(f"Unknown time '{parts[1]}'.")
    if not (0 <= hour < 24 and 0 <= minute < 60):
        raise SystemExit(f"Unknown time '{parts[1]}'.")
    return matches[0], hour, minute


def plan_rtc(weekday: int, hour: int, minute: int, start, current_day: int) -> tuple[int, int, int, int]:
    """Cartridge clock values (day, hour, minute, second) that make the game show weekday hour:minute:00.

    The day is the first one at or after the clock's current day (so time moves
    forward and daily events aren't confused), kept below the game's 140-day limit."""
    sd, sh, sm, ss = start
    s = (60 - ss) % 60
    c = ss + s >= 60
    m = (minute - sm - c) % 60
    c = sm + m + c >= 60
    h = (hour - sh - c) % 24
    c = sh + h + c >= 24
    days = [d for d in range(RTC_DAY_LIMIT) if ((sd + d + c) & 0xFF) % 7 == weekday]
    later = [d for d in days if d >= current_day]
    d = (later or days)[0]
    return d, h, m, s


def set_time(when: str) -> str:
    weekday, hour, minute = parse_when(when)
    info, st = read_time()
    before = fmt(game_time(st["rtc"], st["start"]))
    d, h, m, s = plan_rtc(weekday, hour, minute, st["start"], st["rtc"][0])
    ok, fields, _out = _tpak("rtcset", str(d), str(h), str(m), str(s), timeout=60)
    if not ok:
        raise _fail(fields, "Setting the cartridge clock failed")
    after = _parse_rtc(fields)
    now = game_time(after["rtc"], after["start"])
    if (now[0], now[1], now[2]) != (weekday, hour, minute) or after["halted"] or after["carry"]:
        raise SystemExit(f"The clock was written but reads back as {fmt(now)}"
                         f"{' (stopped)' if after['halted'] else ''}. Try again.\n{HINT}")
    return (f"Cartridge: {describe(info)}\n"
            f"In-game time was {before}, now {fmt(now)}. The clock is running.\n"
            f"Only the cartridge clock changed; the save was not touched.")


# ---------------------------------------------------------------- command line

def main(argv: list[str]) -> None:
    cmd = argv[0] if argv else ""
    if cmd == "info":
        print(describe(cart_info()))
    elif cmd == "backup":
        path, info = backup()
        print(f"Cartridge: {describe(info)}\nBacked up to {path}")
    elif cmd == "write" and len(argv) == 2:
        print(write_save(Path(argv[1])))
    elif cmd == "time" and len(argv) == 1:
        print(show_time())
    elif cmd == "time" and len(argv) == 2:
        print(set_time(argv[1]))
    else:
        print(__doc__)
        raise SystemExit(2)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        main(sys.argv[1:])
    except SystemExit as exc:
        if isinstance(exc.code, str):
            print(exc.code, file=sys.stderr)
            raise SystemExit(1)
        raise
