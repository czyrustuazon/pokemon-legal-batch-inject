"""Put a Gen 3 .sav inside a .gba and write the result to out/.

Retail Ruby, Sapphire, Emerald, FireRed, and LeafGreen are 16 MB. The
batteryless patch keeps the 128 KB save at 0xFC0000, just before the end of
the ROM. A LeafGreen (U) patch is included. The other four games are injected
when the ROM already has that same save slot. The source ROM is left as it is.
"""

from __future__ import annotations

import struct
import sys
from pathlib import Path

SAVE_SLOT = 0xFC0000
SAVE_LEN = 0x20000
ROM_LEN = 0x1000000
STUB = 0xFBF790
STUB_MARK = bytes.fromhex("04020008")

# Internal code -> cartridge save name.
CART_NAMES = {
    "BPGE": "POKEMON_LEAF_BPGE",
    "BPRE": "POKEMON_FIRE_BPRE",
    "AXVE": "POKEMON_RUBY_AXVE",
    "AXPE": "POKEMON_SAPP_AXPE",
    "BPEE": "POKEMON_EMER_BPEE",
}
GAME_NAMES = {
    "BPGE": "LeafGreen",
    "BPRE": "FireRed",
    "AXVE": "Ruby",
    "AXPE": "Sapphire",
    "BPEE": "Emerald",
}
OUT_DIR = Path(__file__).resolve().parent / "out"


def rom_code(rom: bytes) -> str:
    return rom[0xAC:0xB0].decode("ascii", "replace")


def rom_title(rom: bytes) -> str:
    return rom[0xA0:0xAC].split(b"\x00")[0].decode("ascii", "replace").strip()


def is_patched(rom: bytes) -> bool:
    return len(rom) >= STUB + 4 and rom[STUB:STUB + 4] == STUB_MARK


def _load_patch() -> list[tuple[int, bytes, bytes]]:
    blob = Path(__file__).with_name("patch_bpge.bin").read_bytes()
    count = struct.unpack_from("<I", blob, 0)[0]
    pos = 4
    recs = []
    for _ in range(count):
        off, length = struct.unpack_from("<IH", blob, pos)
        pos += 6
        old = blob[pos:pos + length]
        pos += length
        new = blob[pos:pos + length]
        pos += length
        recs.append((off, old, new))
    return recs


# v1.1's save code is 0x70 bytes later than the dump this patch was taken from.
V11_SHIFT = 0x70


def _where(rom: bytes, off: int, old: bytes) -> int | None:
    if rom[off:off + len(old)] == old:
        return off
    if 0x10000 <= off < 0xF00000:
        moved = off + V11_SHIFT
        if rom[moved:moved + len(old)] == old:
            return moved
    # The other dump stores 0x03007FFC at 0x6EC. v1.1 stores that same pointer at 0x700.
    if off == 0x6EC and old == b"\xFC" and rom[0x700:0x704] == b"\xFC\x7F\x00\x03":
        return 0x700
    return None


def apply_leafgreen_patch(rom: bytearray) -> None:
    """Redirect a LeafGreen (U) ROM so it reads the save at 0xFC0000."""
    if rom_code(rom) != "BPGE":
        raise SystemExit("The included patch is for LeafGreen (BPGE) only.")
    if is_patched(rom):
        return
    for off, old, new in _load_patch():
        dest = _where(rom, off, old)
        if dest is None:
            raise SystemExit(
                "This LeafGreen ROM does not match a supported (U) dump. "
                "Use a 16 MB LeafGreen (U) ROM, v1.0 or v1.1."
            )
        rom[dest:dest + len(new)] = new


def find_rom(sav_path: Path) -> Path:
    """Use the only .gba next to the save, or the only one beside this script."""
    folders = []
    for folder in (sav_path.parent, Path(__file__).resolve().parent):
        if folder not in folders:
            folders.append(folder)
    found = []
    for folder in folders:
        found.extend(sorted(folder.glob("*.gba")))
    unique = []
    for path in found:
        if path not in unique:
            unique.append(path)
    if len(unique) != 1:
        names = ", ".join(p.name for p in unique) or "none"
        raise SystemExit(f"Drop the .gba with the save. ROMs found beside them: {names}")
    return unique[0]


def inject(sav_path: Path, rom_path: Path, out_dir: Path | None = None) -> str:
    sav = sav_path.read_bytes()
    if len(sav) not in (0x8000, 0x10000, SAVE_LEN):
        raise SystemExit(f"{sav_path.name} is {len(sav)} bytes. Gen 3 saves are 32 KB, 64 KB, or 128 KB.")
    rom = bytearray(rom_path.read_bytes())
    if len(rom) < ROM_LEN:
        raise SystemExit(f"{rom_path.name} is smaller than a retail 16 MB Gen 3 ROM.")
    code = rom_code(rom)
    if code not in CART_NAMES:
        raise SystemExit(f"{rom_path.name} is {code}, not Ruby, Sapphire, Emerald, FireRed, or LeafGreen.")
    if not is_patched(rom):
        if code == "BPGE":
            apply_leafgreen_patch(rom)
        else:
            raise SystemExit(
                f"{rom_path.name} has no save slot yet. LeafGreen (U) can be patched automatically. "
                f"{GAME_NAMES[code]} needs a ROM that already keeps its save at 0xFC0000."
            )
    slot = rom[SAVE_SLOT:SAVE_SLOT + SAVE_LEN]
    payload = sav
    if len(payload) < SAVE_LEN:
        payload = payload + slot[len(payload):]
    rom[SAVE_SLOT:SAVE_SLOT + SAVE_LEN] = payload
    folder = out_dir or OUT_DIR
    folder.mkdir(parents=True, exist_ok=True)
    stored = sav if len(sav) == SAVE_LEN else payload
    written = []
    rom_out = folder / f"{rom_path.stem} (With Save).gba"
    rom_out.write_bytes(rom)
    written.append(str(rom_out))
    for end in ("00.SAV", "01.SAV"):
        dest = folder / f"{CART_NAMES[code]}{end}"
        dest.write_bytes(stored)
        written.append(str(dest))
    return f"{GAME_NAMES[code]} written to\n" + "\n".join(written)


def main() -> None:
    if len(sys.argv) < 2:
        raise SystemExit("usage: gba_save_inject.py <save.sav> [game.gba]")
    sav_path = Path(sys.argv[1])
    rom_path = Path(sys.argv[2]) if len(sys.argv) >= 3 else find_rom(sav_path)
    print(inject(sav_path, rom_path))


if __name__ == "__main__":
    main()
