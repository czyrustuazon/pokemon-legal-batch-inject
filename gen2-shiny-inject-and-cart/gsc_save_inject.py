"""Inject shiny Pokemon that belong to the save's own trainer into a Gold, Silver, or Crystal save.

  python gsc_save_inject.py <save.sav>                         every species the save does not have yet (shiny)
                                                               plus a non-shiny event Mew and Celebi
  python gsc_save_inject.py <save.sav> --species Pikachu,6,Lugia --level 30
  python gsc_save_inject.py <save.sav> --check                 legality check only, nothing is written

Real cartridge, through an N64 Transfer Pak on a raphnet adapter (see gsc_cart.py):
  python gsc_save_inject.py --cart-info
  python gsc_save_inject.py --cart-backup
  python gsc_save_inject.py <save.sav> --to-cart                put the save on the cartridge
  python gsc_save_inject.py --cart-time "Fri 20:34"            set the in-game day and time

Each Pokemon is built by PKHeX (pkhex/gsc_pkhex.exe) from a real Gen 1 / Gen 2
encounter. It gets the trainer name and trainer ID stored in the save and
shiny DVs, and it is only stored when PKHeX's legality check accepts it. The
written save is then checked twice: by PKHeX, and by the byte-level checks in
this file (checksums, shiny DVs, owner, level and experience).

The source save is left as it is. The result goes in out/ with the same file
name, ready to replace the save next to the ROM. Emulator clock data after the
32 KB of SRAM (mGBA, VBA) is kept.
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT_DIR = HERE / "out"
PKHEX = HERE / "pkhex" / "gsc_pkhex.exe"
SRAM_LEN = 0x8000

# ---------------------------------------------------------------- layout

# International (English / European) offsets.
LAYOUTS = {
    "Gold/Silver": dict(
        party=0x288A, cur_box_no=0x2724, cur_box=0x2D6C,
        sums=[(0x2D69, [(0x2009, 0x2D68)]),
              (0x7E6D, [(0x0C6B, 0x17EC), (0x3D96, 0x3F3F), (0x7E39, 0x7E6C)])],
    ),
    "Crystal": dict(
        party=0x2865, cur_box_no=0x2700, cur_box=0x2D10,
        sums=[(0x2D0D, [(0x2009, 0x2B82)]),
              (0x1F0D, [(0x1209, 0x1D82)])],
    ),
}
TID_AT = 0x2009
NAME_AT = 0x200B
BOX_LEN = 0x450
BOX_SLOTS = 20
BOXES = 14

CHARS = {0x7F: " ", 0x9A: "(", 0x9B: ")", 0x9C: ":", 0x9D: ";", 0x9E: "[", 0x9F: "]",
         0xE3: "-", 0xE6: "?", 0xE7: "!", 0xE8: ".", 0xEF: "♂", 0xF5: "♀", 0xF4: ","}
CHARS.update({0x80 + i: chr(ord("A") + i) for i in range(26)})
CHARS.update({0xA0 + i: chr(ord("a") + i) for i in range(26)})
CHARS.update({0xF6 + i: str(i) for i in range(10)})

# Growth rate per species 1..251 (0 medium fast, 3 medium slow, 4 fast, 5 slow),
# taken from PKHeX PersonalTable.C.
_GROWTH = (
    "33333333300000033300000000003333334400440033300000000000055333333333333553330000"
    "00000000055333000000055000000055400000055000005555500000000005555555553333333333"
    "00004444055044440033334403333433000003040000003044003530000554004555500005400000"
    "54555555553"
)
assert len(_GROWTH) == 251


def growth(species: int) -> int:
    return int(_GROWTH[species - 1]) if 1 <= species <= len(_GROWTH) else 0


def exp_at(level: int, rate: int) -> int:
    n = level
    if rate == 4:
        return 4 * n ** 3 // 5
    if rate == 5:
        return 5 * n ** 3 // 4
    if rate == 3:
        return max(0, 6 * n ** 3 // 5 - 15 * n ** 2 + 100 * n - 140)
    return n ** 3


def text(raw: bytes) -> str:
    out = []
    for b in raw:
        if b == 0x50:
            break
        out.append(CHARS.get(b, "?"))
    return "".join(out)


def is_shiny(dv: bytes) -> bool:
    atk, de = dv[0] >> 4, dv[0] & 15
    spe, spc = dv[1] >> 4, dv[1] & 15
    return de == 10 and spe == 10 and spc == 10 and atk in (2, 3, 6, 7, 10, 11, 14, 15)


# ---------------------------------------------------------------- save reading

def split_save(data: bytes) -> tuple[bytes, bytes]:
    if len(data) < SRAM_LEN:
        raise SystemExit(f"The save is {len(data)} bytes. Gold, Silver, and Crystal saves are 32 KB.")
    return data[:SRAM_LEN], data[SRAM_LEN:]


def checksum(sram: bytes, ranges) -> int:
    return sum(sum(sram[a:b + 1]) for a, b in ranges) & 0xFFFF


def detect(sram: bytes) -> str:
    for name, lay in LAYOUTS.items():
        at, ranges = lay["sums"][0]
        if int.from_bytes(sram[at:at + 2], "little") == checksum(sram, ranges):
            return name
    raise SystemExit("No Gold, Silver, or Crystal checksum matches. Only English / European saves are read here.")


# Where each piece of the main save block (0x2009-0x2D68) is copied in the
# backup block: (main start, main end exclusive, backup start).
BACKUP_MAP = {
    "Gold/Silver": [(0x2009, 0x222F, 0x15C7), (0x222F, 0x23D9, 0x3D96),
                    (0x23D9, 0x2D35, 0x0C6B), (0x2D35, 0x2D69, 0x7E39)],
    "Crystal": [(0x2009, 0x2B83, 0x1209)],
}


def sync_backup(sram: bytes, game: str) -> bytes:
    """Copy the main block into the backup block and give both the same checksum, as the game does when saving."""
    out = bytearray(sram)
    for start, end, dest in BACKUP_MAP[game]:
        out[dest:dest + end - start] = out[start:end]
    (at1, ranges1), (at2, ranges2) = LAYOUTS[game]["sums"]
    out[at1:at1 + 2] = checksum(out, ranges1).to_bytes(2, "little")
    out[at2:at2 + 2] = checksum(out, ranges2).to_bytes(2, "little")
    return bytes(out)


def trainer(sram: bytes) -> tuple[str, int]:
    return text(sram[NAME_AT:NAME_AT + 11]), int.from_bytes(sram[TID_AT:TID_AT + 2], "big")


def _list(sram: bytes, at: int, cap: int, size: int, where: str):
    count = sram[at]
    if count > cap:
        return
    data = at + 2 + cap
    ots = data + cap * size
    nicks = ots + cap * 11
    for i in range(count):
        mon = sram[data + i * size:data + (i + 1) * size]
        yield f"{where} {i + 1}", mon, sram[ots + i * 11:ots + i * 11 + 11], sram[nicks + i * 11:nicks + i * 11 + 11]


def pokemon(sram: bytes, game: str):
    lay = LAYOUTS[game]
    yield from _list(sram, lay["party"], 6, 48, "party")
    current = sram[lay["cur_box_no"]] & 0x7F
    for box in range(BOXES):
        at = lay["cur_box"] if box == current else (0x4000 + box * BOX_LEN if box < 7 else 0x6000 + (box - 7) * BOX_LEN)
        yield from _list(sram, at, BOX_SLOTS, 32, f"box {box + 1} slot")


# ---------------------------------------------------------------- byte-level checker

def check_bytes(sram: bytes, keep: set[tuple[str, bytes]] = frozenset(),
                expect: dict[str, tuple[bool, bool]] | None = None) -> tuple[list[str], list[str]]:
    """Byte-level checks that do not depend on PKHeX.

    Returns (errors, notes). Errors make a save fail: a bad checksum, an unknown
    species, a level outside 1-100 or one that does not match the experience,
    or empty / repeated / unknown moves. Notes are Pokemon that are not shiny
    or not the trainer's own; they are errors too unless the same Pokemon is
    in `keep` (what the save held before the injection) or `expect` says so:
    expect maps an injected slot to (shiny, the trainer's own) as the injector
    reported it, e.g. a non-shiny Mew requested on purpose or an event Mew that
    keeps its event trainer. Those must then match exactly.
    """
    expect = expect or {}
    game = detect(sram)
    errors, notes = [], []
    for at, ranges in LAYOUTS[game]["sums"]:
        if int.from_bytes(sram[at:at + 2], "little") != checksum(sram, ranges):
            errors.append(f"checksum at 0x{at:04X} does not match")
    name, tid = trainer(sram)
    for where, mon, ot, _nick in pokemon(sram, game):
        species, level = mon[0], mon[0x1F]
        label = f"{where}: #{species:03}"
        if not 1 <= species <= 251:
            errors.append(f"{label} is not a Gen 2 species")
            continue
        if not 1 <= level <= 100:
            errors.append(f"{label} has level {level}")
        else:
            exp = int.from_bytes(mon[0x08:0x0B], "big")
            rate = growth(species)
            if not (exp_at(level, rate) <= exp and (level == 100 or exp < exp_at(level + 1, rate))):
                errors.append(f"{label} level {level} does not match its experience {exp}")
        moves = [m for m in mon[2:6] if m]
        if not moves or len(set(moves)) != len(moves) or any(m > 251 for m in moves):
            errors.append(f"{label} has an empty, repeated, or unknown move")
        owner = (text(ot), int.from_bytes(mon[6:8], "big"))
        mine = owner == (name, tid)
        shiny = is_shiny(mon[0x15:0x17])
        if where in expect:
            want_shiny, want_mine = expect[where]
            if shiny != want_shiny:
                errors.append(f"{label} should {'' if want_shiny else 'not '}be shiny")
            if mine != want_mine:
                errors.append(f"{label} should {'' if want_mine else 'not '}belong to {name} {tid:05}")
            if not mine:
                notes.append(f"{label} keeps its event trainer {owner[0]} {owner[1]:05}")
            if not shiny:
                notes.append(f"{label} is not shiny, as requested")
            continue
        odd = []
        if not mine:
            odd.append(f"belongs to {owner[0]} {owner[1]:05}")
        if not shiny:
            odd.append("is not shiny")
        if odd:
            msg = f"{label} " + " and ".join(odd)
            (notes if (where, bytes(mon)) in keep else errors).append(msg)
    return errors, notes


# ---------------------------------------------------------------- PKHeX

def run_pkhex(*args: str) -> tuple[int, str]:
    if not PKHEX.exists():
        raise SystemExit(f"Missing {PKHEX}. Build pkhex_src with: dotnet publish -c Release -o ../pkhex")
    proc = subprocess.run([str(PKHEX), *args], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    out = proc.stdout + (proc.stderr if proc.returncode not in (0, 2) else "")
    return proc.returncode, out.rstrip()


def check(sav_path: Path) -> str:
    """Legality report for every Pokemon in a save. Nothing is written."""
    sram, _ = split_save(sav_path.read_bytes())
    game = detect(sram)
    name, tid = trainer(sram)
    with tempfile.TemporaryDirectory() as tmp:
        raw = Path(tmp) / "sram.sav"
        raw.write_bytes(sram)
        code, report = run_pkhex("check", str(raw))
    everyone = {(w, bytes(m)) for w, m, _o, _n in pokemon(sram, game)}
    errors, notes = check_bytes(sram, keep=everyone)
    lines = [f"{game} save of {name} ({tid:05})", "", "PKHeX legality:", report, "", "Byte checks:"]
    lines += [f"  ERROR {e}" for e in errors] + [f"  note  {n}" for n in notes]
    if not errors and not notes:
        lines.append("  checksums, owner, shiny, level and experience all match")
    legal = code == 0 and not errors
    lines += ["", "Result: " + ("LEGAL" if legal else "PROBLEMS FOUND")]
    return "\n".join(lines)


def inject(sav_path: Path, species: str = "all", level: int = 1, in_place: bool = False,
           out_dir: Path | None = None, plain: str = "Mew,Celebi", events: bool = True,
           fix_illegal: bool = True) -> str:
    """Add `species` as shiny ('all' = every species missing, 'none' = nothing)
    and `plain` as non-shiny (default Mew and Celebi, from legal events; 'none'
    for nothing; skipped when the save already has a non-shiny one). With events, species that can never be the
    trainer's own (Mew, cartridge-era Celebi) come from a legal event and keep
    that event's trainer name and ID. With fix_illegal, Pokemon already in the
    save that fail PKHeX are rebuilt legally in their own slot."""
    if species.strip().lower() == "none":
        species = ""
    if plain.strip().lower() == "none":
        plain = ""
    data = sav_path.read_bytes()
    sram, footer = split_save(data)
    game = detect(sram)
    name, tid = trainer(sram)
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "in.sav"
        dst = Path(tmp) / "out.sav"
        src.write_bytes(sram)
        manifest = Path(tmp) / "placed.txt"
        extra = ([] if events else ["--no-events"]) + ([] if fix_illegal else ["--keep-illegal"])
        code, log = run_pkhex("generate", str(src), str(dst), "--species", species, "--plain", plain,
                              "--level", str(level), "--manifest", str(manifest), *extra)
        if not dst.exists():
            raise SystemExit(log or "PKHeX did not write a save.")
        new_sram = dst.read_bytes()
        expect = {}
        for line in manifest.read_text(encoding="utf-8").splitlines() if manifest.exists() else []:
            where, shiny, mine = line.split("\t")
            expect[where] = (shiny == "1", mine == "1")
    if len(new_sram) != SRAM_LEN:
        raise SystemExit(f"PKHeX wrote {len(new_sram)} bytes, expected {SRAM_LEN}. Nothing was saved.")
    if detect(new_sram) != game:
        raise SystemExit("PKHeX's save no longer reads as the same game. Nothing was saved.")
    # PKHeX updates only part of the backup copy; refresh all of it.
    new_sram = sync_backup(new_sram, game)

    # Second, independent pass over what PKHeX wrote. Every injected Pokemon
    # must be shiny and the trainer's own unless the injector reported it as a
    # requested non-shiny or an event; Pokemon the save already had are left
    # as they were.
    before = {(w, bytes(m)) for w, m, _o, _n in pokemon(sram, game)}
    errors, notes = check_bytes(new_sram, keep=before, expect=expect)
    if code != 0 or errors:
        detail = "\n".join(errors)
        raise SystemExit(f"{log}\n\nThe result failed the legality check, so nothing was saved.\n{detail}")

    result = new_sram + footer
    if in_place:
        stamp = datetime.now().strftime("%Y-%m-%d %H%M%S")
        backup = sav_path.with_name(f"{sav_path.stem} - BACKUP before shiny inject {stamp}{sav_path.suffix}")
        shutil.copy2(sav_path, backup)
        sav_path.write_bytes(result)
        where = f"{sav_path}\nBackup: {backup}"
    else:
        folder = out_dir or OUT_DIR
        folder.mkdir(parents=True, exist_ok=True)
        dest = folder / sav_path.name
        dest.write_bytes(result)
        where = str(dest)
    kept = "".join(f"\n  note: {n}" for n in notes)
    return (f"{game} save of {name} ({tid:05})\n\n{log}\n\n"
            f"Byte checks passed (checksums, owner, shiny, level, experience, moves).{kept}\n\n"
            f"Written to\n{where}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("save", type=Path, nargs="?")
    ap.add_argument("--species", default="all", help="'all' (default: every species not owned yet), 'none', or a comma list of names / dex numbers")
    ap.add_argument("--plain", default="Mew,Celebi", help="comma list of species to add NOT shiny, or 'none' (default: Mew,Celebi from legal events; skipped if the save already has a non-shiny one)")
    ap.add_argument("--keep-illegal", action="store_true", help="leave Pokemon PKHeX rejects alone instead of rebuilding them legally in their slot")
    ap.add_argument("--no-events", action="store_true", help="never fall back to event Pokemon that keep the event's trainer")
    ap.add_argument("--level", type=int, default=1, help="lowest level to use; each Pokemon is raised to its lowest legal level")
    ap.add_argument("--check", action="store_true", help="only run the legality checker")
    ap.add_argument("--in-place", action="store_true", help="replace the save itself (a backup is written beside it)")
    cart = ap.add_argument_group("cartridge (N64 Transfer Pak on a raphnet adapter, see gsc_cart.py)")
    cart.add_argument("--cart-info", action="store_true", help="show the cartridge in the Transfer Pak")
    cart.add_argument("--cart-backup", action="store_true", help="copy the cartridge's save to cart_backups/")
    cart.add_argument("--to-cart", action="store_true", help="write SAVE to the cartridge (backs up the cartridge first, verifies after)")
    cart.add_argument("--cart-time", nargs="?", const="", metavar="'DAY HH:MM'",
                      help="show the in-game time, or set it, e.g. --cart-time 'Fri 20:34' (changes only the cartridge clock)")
    a = ap.parse_args()
    if a.cart_info or a.cart_backup or a.to_cart or a.cart_time is not None:
        import gsc_cart
        if a.cart_info:
            print(gsc_cart.describe(gsc_cart.cart_info()))
        if a.cart_backup:
            path, _info = gsc_cart.backup()
            print(f"Backed up to {path}")
        if a.to_cart:
            if not a.save:
                ap.error("--to-cart needs a save file")
            print(gsc_cart.write_save(a.save))
        if a.cart_time is not None:
            print(gsc_cart.set_time(a.cart_time) if a.cart_time else gsc_cart.show_time())
        return
    if not a.save:
        ap.error("a save file is needed")
    if a.check:
        print(check(a.save))
    else:
        print(inject(a.save, a.species, a.level, a.in_place, plain=a.plain, events=not a.no_events,
                     fix_illegal=not a.keep_illegal))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
