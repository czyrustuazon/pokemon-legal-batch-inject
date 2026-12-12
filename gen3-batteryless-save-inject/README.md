# Gen 3 batteryless save inject

Puts a Gen 3 save inside a `.gba` ROM, for flash carts and reproduction carts that keep the save in the ROM's flash instead of on a battery-backed chip.

Ruby, Sapphire, Emerald, FireRed, and LeafGreen ROMs are 16 MB. A batteryless patch keeps the 128 KB save at `0xFC0000`, just before the end of the ROM, and this tool writes your save into that slot.

- **LeafGreen (U)** v1.0/v1.1 is patched automatically if needed. The patch is `patch_bpge.bin`.
- **Other games** work only if the ROM is already batteryless-patched with its save at `0xFC0000`.
- Saves of 32 KB, 64 KB, or 128 KB are accepted. A smaller save is padded with what the ROM's slot already holds.

## Use

Double-click `gba_save_inject_ui.pyw` and drop a `.sav` onto the window. The ROM is found automatically: it must be the only `.gba` next to the save, or the only one in this folder.

Command line:

```
python gba_save_inject.py "<save>.sav"              # finds the ROM
python gba_save_inject.py "<save>.sav" "<game>.gba"
```

Results go in `out/`. The original ROM is not changed.

- `<ROM name> (With Save).gba` is the ROM with the save inside. Flash this to the cart.
- `<game>00.SAV` and `<game>01.SAV` (for example `POKEMON_LEAF_BPGE00.SAV`) are copies of the save, named the way some flash carts expect.
