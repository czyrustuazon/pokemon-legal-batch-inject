"""
Copy Pokemon from a Ruby/Sapphire save into a FireRed/LeafGreen PC that is sorted in National Dex order
(see sort_pc_by_dex.py), filling only the species Leaf Green doesn't have yet.

  - Each new species goes into its own dex slot (#N -> Box/slot N), so order and gaps are preserved.
  - Picks the best Ruby copy per species (shiny > non-egg > first found). Ruby PC and party are both read.
  - Marks imported species as seen + caught in the Leaf Green Pokedex (as a trade would).
  - The Ruby save is only read, never written.
  - Makes a timestamped backup of the Leaf Green save, then re-reads and verifies the result.

Usage:
  python import_from_ruby.py --dry-run
  python import_from_ruby.py
  python import_from_ruby.py path/to/ruby.sav path/to/leafgreen.sav
"""

import argparse
import os
import shutil
import struct
import sys
from datetime import datetime

from sort_pc_by_dex import (DEFAULT_SAVE, GAME_DIR, MON_SIZE, SECTION_SIZES, Gen3Save, get_slots, mgba_running,
                            read_mon, where)

DEFAULT_RUBY = os.path.join(GAME_DIR, "..", "Work", "Poke Editor", "POKEMON_RUBY_AXVE00.SAV")
PARTY_MON_SIZE = 100
# (section, offset) of the party count; the party follows 4 bytes later.
PARTY = {"rs": (1, 0x234), "frlg": (1, 0x34)}
# Pokedex flag arrays (49 bytes each): owned + seen in section 0, plus two extra copies of "seen".
DEX_OWNED = (0, 0x28)
DEX_SEEN = {"rs": [(0, 0x5C), (1, 0x938), (4, 0xC0C)], "frlg": [(0, 0x5C), (1, 0x5F8), (4, 0xB98)]}


def party_mons(save, game):
    sid, off = PARTY[game]
    base = save.sections[sid] + off
    count = min(struct.unpack_from("<I", save.data, base)[0], 6)
    mons = []
    for i in range(count):
        start = base + 4 + i * PARTY_MON_SIZE
        mon = read_mon(save.data[start:start + MON_SIZE], -1 - i)
        if mon:
            mons.append(mon)
    return mons


def all_mons(save, game):
    pc = [read_mon(raw, pos) for pos, raw in enumerate(get_slots(save.read_pc()))]
    return [m for m in pc + party_mons(save, game) if m and not m["corrupt"]]


def describe(pos):
    return f"party slot {-pos}" if pos < 0 else where(pos)


def set_dex_flag(save, sid, off, nat):
    i = nat - 1
    save.data[save.sections[sid] + off + i // 8] |= 1 << (i % 8)


def fix_checksum(save, sid):
    off = save.sections[sid]
    struct.pack_into("<H", save.data, off + 0xFF6, save._checksum(off, SECTION_SIZES[sid]))


def import_from_ruby(ruby_path, save_path, dry_run=False):
    """Copy species the save is missing from a Ruby/Sapphire save into their empty dex slots."""
    for path in (ruby_path, save_path):
        if not os.path.isfile(path):
            sys.exit(f"Save not found: {path}")
    if not dry_run and mgba_running():
        sys.exit("mGBA is running - close it first so it doesn't overwrite the save.")

    ruby, lg = Gen3Save(ruby_path), Gen3Save(save_path)
    lg_buf = lg.read_pc()
    lg_slots = get_slots(lg_buf)
    have = {m["national"] for m in all_mons(lg, "frlg")}

    best = {}
    for mon in all_mons(ruby, "rs"):
        nat = mon["national"]
        if nat in have:
            continue
        rank = (not mon["shiny"], mon["egg"], mon["pos"] < 0, abs(mon["pos"]))
        if nat not in best or rank < best[nat][0]:
            best[nat] = (rank, mon)

    imports = []
    for nat in sorted(best):
        mon = best[nat][1]
        if any(lg_slots[nat - 1]):
            print(f"  skip #{nat:03d} {mon['nick']}: its dex slot ({where(nat - 1)}) is occupied - run sort_pc_by_dex.py first")
            continue
        imports.append(mon)

    print(f"Leaf Green has {len(have)} species. Ruby has {len(best)} that Leaf Green doesn't.")
    for mon in imports:
        tags = " (shiny)" * mon["shiny"] + " (egg)" * mon["egg"]
        print(f"  #{mon['national']:03d} {mon['nick']}{tags}  Ruby {describe(mon['pos'])} -> LG {where(mon['national'] - 1)}")

    if dry_run or not imports:
        print("Dry run - nothing written." if dry_run else "Nothing to import.")
        return 0

    stem, ext = os.path.splitext(save_path)
    backup = f"{stem} - BACKUP before Ruby import {datetime.now().strftime('%Y-%m-%d %H%M%S')}{ext}"
    shutil.copy2(save_path, backup)
    print(f"Backup: {backup}")

    for mon in imports:
        i = mon["national"] - 1
        lg_buf[4 + i * MON_SIZE: 4 + (i + 1) * MON_SIZE] = mon["raw"]
    lg.write_pc(lg_buf)

    touched = {DEX_OWNED[0]}
    for mon in imports:
        if mon["egg"]:
            continue
        set_dex_flag(lg, *DEX_OWNED, mon["national"])
        for sid, off in DEX_SEEN["frlg"]:
            set_dex_flag(lg, sid, off, mon["national"])
            touched.add(sid)
    for sid in touched:
        fix_checksum(lg, sid)
    open(save_path, "wb").write(lg.data)

    # Verify by reading the file back (Gen3Save re-checks every section checksum).
    check = get_slots(Gen3Save(save_path).read_pc())
    bad = [m["national"] for m in imports if check[m["national"] - 1] != m["raw"]]
    before = sum(1 for r in lg_slots if any(r))
    count = sum(1 for r in check if any(r))
    if bad or count != before + len(imports):
        shutil.copy2(backup, save_path)
        sys.exit(f"Verification failed (bad={bad}, count={count}); restored backup.")
    print(f"Done: imported {len(imports)} Pokemon ({count} now in the PC), verified.")
    return len(imports)


def main():
    ap = argparse.ArgumentParser(description="Import species Leaf Green is missing from a Ruby save.")
    ap.add_argument("ruby", nargs="?", default=DEFAULT_RUBY)
    ap.add_argument("save", nargs="?", default=DEFAULT_SAVE)
    ap.add_argument("--dry-run", action="store_true", help="report only; don't write anything")
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    import_from_ruby(args.ruby, args.save, args.dry_run)


if __name__ == "__main__":
    main()
