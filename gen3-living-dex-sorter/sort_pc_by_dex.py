"""
Sort a FireRed / LeafGreen (Gen 3) PC into National Dex order, with gaps.

  Box 1 slot 1 = #1 Bulbasaur ... Box 13 slot 26 = #386 Deoxys.
  Missing species leave an empty slot.

What it does:
  1. Makes a timestamped backup of the .sav next to it.
  2. Deletes corrupt Pokemon (Bad Eggs / failed checksum / unknown species).
  3. Puts the best copy of each species in its dex slot (shiny > non-egg > first found).
  4. Fills the 34 slots after #386 with duplicates (shinies first).
  5. Exports any duplicates that still don't fit as .pk3 files (import back with PKHeX).
  6. Re-reads the written save and verifies it.

The party is not touched. Close mGBA before running (and don't load a savestate after).

Usage:
  python sort_pc_by_dex.py                      # uses the .sav in this folder
  python sort_pc_by_dex.py path/to/game.sav
  python sort_pc_by_dex.py --dry-run            # show what would happen, write nothing
  python sort_pc_by_dex.py --overflow-dir "My Overflow"

Extra steps (run after the sort, in this order):
  --import-ruby [RUBY.sav]   copy species you don't have from a Ruby/Sapphire save into their dex slots
                             (default: ../Work/Poke Editor/POKEMON_RUBY_AXVE00.SAV); see import_from_ruby.py
  --fill-missing             fill the remaining empty dex slots with legal encounters from PKHeX's
                             encounter database (pre-evolutions are evolved and set to Lv80);
                             uses "PKHeX Fill/fill_missing.exe"
  --no-sort                  skip the sort itself

  python sort_pc_by_dex.py --import-ruby --fill-missing     # sort + import + fill, i.e. a full dex
"""

import argparse
import os
import re
import shutil
import struct
import subprocess
import sys
from collections import defaultdict
from datetime import datetime

SECTOR = 0x1000
SIGNATURE = 0x08012025
SECTION_SIZES = {0: 3884, 1: 3968, 2: 3968, 3: 3968, 4: 3848, 5: 3968, 6: 3968,
                 7: 3968, 8: 3968, 9: 3968, 10: 3968, 11: 3968, 12: 3968, 13: 2000}
BOX_SLOTS = 420
MON_SIZE = 80
DEX_MAX = 386
# The game folder (this script lives in a subfolder of it).
GAME_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_SAVE = os.path.join(GAME_DIR, "Pokemon - Leaf Green Version (U) (V1.1).sav")

# Gen 3 stores Hoenn species in a different internal order (277..411) than the National Dex (252..386).
HOENN_INTERNAL = """TREECKO GROVYLE SCEPTILE TORCHIC COMBUSKEN BLAZIKEN MUDKIP MARSHTOMP SWAMPERT POOCHYENA
MIGHTYENA ZIGZAGOON LINOONE WURMPLE SILCOON BEAUTIFLY CASCOON DUSTOX LOTAD LOMBRE LUDICOLO SEEDOT NUZLEAF
SHIFTRY NINCADA NINJASK SHEDINJA TAILLOW SWELLOW SHROOMISH BRELOOM SPINDA WINGULL PELIPPER SURSKIT MASQUERAIN
WAILMER WAILORD SKITTY DELCATTY KECLEON BALTOY CLAYDOL NOSEPASS TORKOAL SABLEYE BARBOACH WHISCASH LUVDISC
CORPHISH CRAWDAUNT FEEBAS MILOTIC CARVANHA SHARPEDO TRAPINCH VIBRAVA FLYGON MAKUHITA HARIYAMA ELECTRIKE
MANECTRIC NUMEL CAMERUPT SPHEAL SEALEO WALREIN CACNEA CACTURNE SNORUNT GLALIE LUNATONE SOLROCK AZURILL SPOINK
GRUMPIG PLUSLE MINUN MAWILE MEDITITE MEDICHAM SWABLU ALTARIA WYNAUT DUSKULL DUSCLOPS ROSELIA SLAKOTH VIGOROTH
SLAKING GULPIN SWALOT TROPIUS WHISMUR LOUDRED EXPLOUD CLAMPERL HUNTAIL GOREBYSS ABSOL SHUPPET BANETTE SEVIPER
ZANGOOSE RELICANTH ARON LAIRON AGGRON CASTFORM VOLBEAT ILLUMISE LILEEP CRADILY ANORITH ARMALDO RALTS KIRLIA
GARDEVOIR BAGON SHELGON SALAMENCE BELDUM METANG METAGROSS REGIROCK REGICE REGISTEEL KYOGRE GROUDON RAYQUAZA
LATIAS LATIOS JIRACHI DEOXYS CHIMECHO""".split()
HOENN_NATIONAL = """TREECKO GROVYLE SCEPTILE TORCHIC COMBUSKEN BLAZIKEN MUDKIP MARSHTOMP SWAMPERT POOCHYENA
MIGHTYENA ZIGZAGOON LINOONE WURMPLE SILCOON BEAUTIFLY CASCOON DUSTOX LOTAD LOMBRE LUDICOLO SEEDOT NUZLEAF
SHIFTRY TAILLOW SWELLOW WINGULL PELIPPER RALTS KIRLIA GARDEVOIR SURSKIT MASQUERAIN SHROOMISH BRELOOM SLAKOTH
VIGOROTH SLAKING NINCADA NINJASK SHEDINJA WHISMUR LOUDRED EXPLOUD MAKUHITA HARIYAMA AZURILL NOSEPASS SKITTY
DELCATTY SABLEYE MAWILE ARON LAIRON AGGRON MEDITITE MEDICHAM ELECTRIKE MANECTRIC PLUSLE MINUN VOLBEAT ILLUMISE
ROSELIA GULPIN SWALOT CARVANHA SHARPEDO WAILMER WAILORD NUMEL CAMERUPT TORKOAL SPOINK GRUMPIG SPINDA TRAPINCH
VIBRAVA FLYGON CACNEA CACTURNE SWABLU ALTARIA ZANGOOSE SEVIPER LUNATONE SOLROCK BARBOACH WHISCASH CORPHISH
CRAWDAUNT BALTOY CLAYDOL LILEEP CRADILY ANORITH ARMALDO FEEBAS MILOTIC CASTFORM KECLEON SHUPPET BANETTE
DUSKULL DUSCLOPS TROPIUS CHIMECHO ABSOL WYNAUT SNORUNT GLALIE SPHEAL SEALEO WALREIN CLAMPERL HUNTAIL GOREBYSS
RELICANTH LUVDISC BAGON SHELGON SALAMENCE BELDUM METANG METAGROSS REGIROCK REGICE REGISTEEL LATIAS LATIOS
KYOGRE GROUDON RAYQUAZA JIRACHI DEOXYS""".split()
assert len(HOENN_INTERNAL) == len(HOENN_NATIONAL) == 135

# Substructure order (Growth, Attacks, EVs, Misc) indexed by PID % 24.
ORDERS = ["GAEM", "GAME", "GEAM", "GEMA", "GMAE", "GMEA", "AGEM", "AGME", "AEGM", "AEMG", "AMGE", "AMEG",
          "EGAM", "EGMA", "EAGM", "EAMG", "EMGA", "EMAG", "MGAE", "MGEA", "MAGE", "MAEG", "MEGA", "MEAG"]

CHARMAP = {0x00: " ", 0xAB: "!", 0xAC: "?", 0xAD: ".", 0xAE: "-", 0xB4: "'",
           0xB5: "♂", 0xB6: "♀", 0xB8: ",", 0xBA: "/"}
CHARMAP.update({0xA1 + i: str(i) for i in range(10)})
CHARMAP.update({0xBB + i: chr(65 + i) for i in range(26)})
CHARMAP.update({0xD5 + i: chr(97 + i) for i in range(26)})


def to_national(internal):
    if 1 <= internal <= 251:
        return internal
    if 277 <= internal <= 411:
        return 252 + HOENN_NATIONAL.index(HOENN_INTERNAL[internal - 277])
    return None


def decode_name(raw):
    out = ""
    for c in raw:
        if c == 0xFF:
            break
        out += CHARMAP.get(c, "?")
    return out


def read_mon(raw, pos):
    """Decode an 80-byte boxed Pokemon. Returns None for an empty slot."""
    if not any(raw):
        return None
    pid, otid = struct.unpack_from("<II", raw, 0)
    key = pid ^ otid
    data = b"".join(struct.pack("<I", struct.unpack_from("<I", raw, 32 + i)[0] ^ key) for i in range(0, 48, 4))
    order = ORDERS[pid % 24]
    species = struct.unpack_from("<H", data, order.index("G") * 12)[0]
    ivword = struct.unpack_from("<I", data, order.index("M") * 12 + 4)[0]
    checksum_ok = struct.unpack_from("<H", raw, 28)[0] == sum(struct.unpack("<24H", data)) & 0xFFFF
    national = to_national(species)
    return {
        "raw": bytes(raw),
        "pos": pos,
        "national": national,
        "nick": decode_name(raw[8:18]),
        "egg": bool((ivword >> 30) & 1),
        "shiny": ((otid & 0xFFFF) ^ (otid >> 16) ^ (pid & 0xFFFF) ^ (pid >> 16)) < 8,
        "corrupt": bool(raw[0x13] & 1) or not checksum_ok or national is None,
    }


def where(pos):
    return f"Box {pos // 30 + 1} slot {pos % 30 + 1}"


class Gen3Save:
    def __init__(self, path):
        self.data = bytearray(open(path, "rb").read())
        if len(self.data) < 0x20000:
            sys.exit(f"{path} is not a 128 KB Gen 3 save")
        # Two save slots; the one with the higher save index is current.
        indexes = []
        for base in (0, 0xE000):
            sig, index = struct.unpack_from("<II", self.data, base + 0xFF8)
            indexes.append(index if sig == SIGNATURE else -1)
        base = 0 if indexes[0] >= indexes[1] else 0xE000
        self.sections = {}
        for i in range(14):
            off = base + i * SECTOR
            sid, chk, sig = struct.unpack_from("<HHI", self.data, off + 0xFF4)
            if sig != SIGNATURE or sid not in SECTION_SIZES:
                sys.exit("Save looks corrupt (bad sector signature); aborting")
            if self._checksum(off, SECTION_SIZES[sid]) != chk:
                sys.exit(f"Save section {sid} fails its checksum; aborting")
            self.sections[sid] = off

    def _checksum(self, off, size):
        total = sum(struct.unpack_from(f"<{size // 4}I", self.data, off)) & 0xFFFFFFFF
        return ((total >> 16) + (total & 0xFFFF)) & 0xFFFF

    def read_pc(self):
        return bytearray(b"".join(self.data[self.sections[s]:self.sections[s] + SECTION_SIZES[s]] for s in range(5, 14)))

    def write_pc(self, buf):
        p = 0
        for sid in range(5, 14):
            off, size = self.sections[sid], SECTION_SIZES[sid]
            self.data[off:off + size] = buf[p:p + size]
            struct.pack_into("<H", self.data, off + 0xFF6, self._checksum(off, size))
            p += size


def get_slots(buf):
    return [buf[4 + i * MON_SIZE: 4 + (i + 1) * MON_SIZE] for i in range(BOX_SLOTS)]


def mgba_running():
    if os.name != "nt":
        return False
    try:
        out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq mGBA.exe"], capture_output=True, text=True).stdout
        return "mGBA.exe" in out
    except OSError:
        return False


def unique_path(path):
    stem, ext = os.path.splitext(path)
    n = 2
    while os.path.exists(path):
        path = f"{stem} ({n}){ext}"
        n += 1
    return path


def sort_pc(save_path, overflow_dir, dry_run=False):
    if not os.path.isfile(save_path):
        sys.exit(f"Save not found: {save_path}")
    if not dry_run and mgba_running():
        sys.exit("mGBA is running - close it first so it doesn't overwrite the sorted save.")

    save = Gen3Save(save_path)
    buf = save.read_pc()

    groups, corrupt = defaultdict(list), []
    for pos, raw in enumerate(get_slots(buf)):
        mon = read_mon(raw, pos)
        if mon is None:
            continue
        (corrupt if mon["corrupt"] else groups[mon["national"]]).append(mon)

    new_slots = [bytes(MON_SIZE)] * BOX_SLOTS
    extras = []
    for nat, mons in groups.items():
        mons.sort(key=lambda m: (not m["shiny"], m["egg"], m["pos"]))
        new_slots[nat - 1] = mons[0]["raw"]
        extras += mons[1:]

    extras.sort(key=lambda m: (not m["shiny"], m["national"], m["pos"]))
    room = BOX_SLOTS - DEX_MAX
    kept, overflow = extras[:room], extras[room:]
    kept.sort(key=lambda m: (m["national"], m["pos"]))
    for i, mon in enumerate(kept):
        new_slots[DEX_MAX + i] = mon["raw"]

    total = sum(len(m) for m in groups.values()) + len(corrupt)
    print(f"Found {total} Pokemon: {len(groups)} species, {len(extras)} duplicates, {len(corrupt)} corrupt")
    for mon in corrupt:
        print(f"  delete corrupt: '{mon['nick']}' ({where(mon['pos'])})")
    print(f"{len(kept)} duplicates go after #{DEX_MAX} (Box 13 slot 27 onward)")
    for mon in overflow:
        print(f"  export: #{mon['national']:03d} {mon['nick']}{' (shiny)' if mon['shiny'] else ''} ({where(mon['pos'])})")

    if dry_run:
        print("Dry run - nothing written.")
        return

    stamp = datetime.now().strftime("%Y-%m-%d %H%M%S")
    stem, ext = os.path.splitext(save_path)
    backup = f"{stem} - BACKUP {stamp}{ext}"
    shutil.copy2(save_path, backup)
    print(f"Backup: {backup}")

    if overflow:
        os.makedirs(overflow_dir, exist_ok=True)
        for mon in overflow:
            name = re.sub(r"[^A-Za-z0-9]+", "", mon["nick"]) or "mon"
            path = unique_path(os.path.join(overflow_dir, f"{mon['national']:03d} - {name} (from {where(mon['pos'])}).pk3"))
            open(path, "wb").write(mon["raw"])
        print(f"Exported {len(overflow)} to {overflow_dir}")

    for i, raw in enumerate(new_slots):
        buf[4 + i * MON_SIZE: 4 + (i + 1) * MON_SIZE] = raw
    save.write_pc(buf)
    open(save_path, "wb").write(save.data)

    # Verify by reading the file back (Gen3Save re-checks every section checksum).
    check = get_slots(Gen3Save(save_path).read_pc())
    misplaced = [i for i in range(DEX_MAX) if any(check[i]) and read_mon(check[i], i)["national"] != i + 1]
    count = sum(1 for r in check if any(r))
    expected = len(groups) + len(kept)
    if misplaced or count != expected:
        shutil.copy2(backup, save_path)
        sys.exit(f"Verification failed (misplaced={misplaced}, count={count}/{expected}); restored backup.")
    print(f"Done: {count} Pokemon in the PC, verified.")



def fill_missing(save_path, dry_run=False):
    """Fill empty dex slots with legal encounters via PKHeX.Core (PKHeX Fill/fill_missing.exe)."""
    exe = os.path.join(os.path.dirname(os.path.abspath(__file__)), "PKHeX Fill", "fill_missing.exe")
    if not os.path.isfile(exe):
        sys.exit(f"Not found: {exe}")
    if not dry_run and mgba_running():
        sys.exit("mGBA is running - close it first so it doesn't overwrite the save.")
    sys.stdout.flush()
    result = subprocess.run([exe, save_path] + ([] if dry_run else ["--write"]))
    if result.returncode != 0:
        sys.exit(f"fill_missing.exe failed (exit {result.returncode})")


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    ap = argparse.ArgumentParser(description="Sort a FRLG PC into National Dex order with gaps.")
    ap.add_argument("save", nargs="?", default=DEFAULT_SAVE)
    ap.add_argument("--overflow-dir", default=os.path.join(here, "Overflow PK3"))
    ap.add_argument("--dry-run", action="store_true", help="report only; don't write anything")
    ap.add_argument("--import-ruby", nargs="?", const="default", metavar="RUBY_SAV",
                    help="after sorting, copy species this save lacks from a Ruby/Sapphire save")
    ap.add_argument("--fill-missing", action="store_true",
                    help="after sorting (and importing), fill remaining empty dex slots with legal encounters")
    ap.add_argument("--no-sort", action="store_true", help="skip the sort step (PC must already be sorted)")
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")

    if not args.no_sort:
        sort_pc(args.save, args.overflow_dir, args.dry_run)
    if args.import_ruby:
        from import_from_ruby import DEFAULT_RUBY, import_from_ruby
        print("\n== Import from Ruby ==")
        import_from_ruby(DEFAULT_RUBY if args.import_ruby == "default" else args.import_ruby, args.save, args.dry_run)
    if args.fill_missing:
        print("\n== Fill missing from encounters ==")
        fill_missing(args.save, args.dry_run)


if __name__ == "__main__":
    main()
