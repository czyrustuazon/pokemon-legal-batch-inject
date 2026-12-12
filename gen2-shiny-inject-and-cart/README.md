# Gen 2 shiny inject and cartridge tools

Adds shiny Pokémon to a Pokémon Gold, Silver, or Crystal save (English/European).
Each one is owned by the trainer in the save: same trainer name, same trainer ID.
Each one must also pass a legality check before it is written.

## Use

Double-click `gsc_save_inject_ui.pyw` and drop a `.sav` onto the window.

- **Species** (shiny): `all` (the default) adds every species from #001 to #251 that the save doesn't have yet. You can also give a list, such as `Pikachu, 6, Lugia`, or `none`.
- **Not shiny**: species to add non-shiny. The default is `Mew, Celebi`, from legal events (see below). A species is skipped if the save already has a non-shiny one, so running again doesn't add duplicates. Clear the field to add none.
- **Rebuild Pokémon that fail the legality check** (on by default): a party or box Pokémon that PKHeX rejects is replaced in its own slot. The new one is the same species, at least the same level, with the same shininess.
- **Min level**: each Pokémon is raised to at least this level, or higher if its evolution needs it (Charizard is at least Lv36).
- By default the result goes in `out/` with the same file name. Copy it over the save next to the ROM. Tick **Replace the dropped save** to write straight into it instead. A timestamped backup is kept beside it.
- **Check legality only** reports on a save without changing it.

Command line:

```
python gsc_save_inject.py "<save>.sav"                           # all missing species shiny + non-shiny event Mew and Celebi
python gsc_save_inject.py "<save>.sav" --species "Pikachu,Lugia" --level 50
python gsc_save_inject.py "<save>.sav" --check                   # legality report only
python gsc_save_inject.py "<save>.sav" --species none --plain Mew   # just the non-shiny event Mew
python gsc_save_inject.py "<save>.sav" --plain none              # no non-shiny extras
python gsc_save_inject.py "<save>.sav" --in-place                # replace the save, keep a backup
#   --no-events     never use event Pokémon (they keep the event's trainer)
#   --keep-illegal  don't rebuild Pokémon that fail the legality check
```

## Real cartridge (N64 Transfer Pak)

The tool can read and write the save on a real Gold, Silver, or Crystal cartridge. You need a raphnet-tech N64-to-USB adapter (V3), an N64 controller, and an N64 Transfer Pak with the cartridge in it.

In the window, use the **Game Boy cartridge** section:

- **Cart info**: shows which cartridge is in the Transfer Pak.
- **Back up cart save**: copies the cartridge's save to `cart_backups/`.
- **Write a save to the cart…**: pick a `.sav`, often the one in `out/`, and confirm. The cartridge's current save is backed up to `cart_backups/` first.
- **Set time**: choose a day and a 24-hour time, such as Friday 20:34. **Read time** shows the current in-game time.

Command line:

```
python gsc_cart.py info
python gsc_cart.py backup
python gsc_cart.py write "out/<save>.sav"
python gsc_cart.py time                  # show the in-game time
python gsc_cart.py time "Fri 20:34"      # set it
```

The same commands are also `gsc_save_inject.py` options: `--cart-info`, `--cart-backup`, `<save> --to-cart`, and `--cart-time "Fri 20:34"`.

### Safety rules

- Nothing is read or written until the cartridge header reads correctly twice in a row, with identical bytes. A dirty or loose cartridge gives garbled or changing bytes, and writing through it would corrupt the save. If that happens, reseat the cartridge and the Transfer Pak, and clean the contacts with isopropyl alcohol.
- A save must pass its checksum, and it must be for the same game as the cartridge (Gold/Silver or Crystal).
- Every write starts with a backup made from two identical reads. Afterwards the cartridge is compared with the file twice: once right after writing, and again in a separate full read.
- Only the first 32 KB of a save is written. Emulator clock data after it is ignored.

### The in-game clock

The game shows the cartridge's clock plus a start time stored in the save. **Set time** changes only the cartridge clock, never the save, so the game shows the chosen day and time. The clock is moved forward to the next matching day, so daily events see a new day rather than time going backwards. Its day count stays below 140, so the game doesn't ask you to reset the clock. Writing a save doesn't change the clock.

### The cartridge helper

`cart/tpak.exe` does the hardware access. It is built from `cart/tpak.c` and raphnet's library in `cart/raphnet/`, taken from raphnet-tech adapter manager 2.1.34. That library is GPL v3 (`cart/raphnet/LICENSE`), so if you share `cart/`, share it under the GPL too. To rebuild it with MinGW gcc from Git Bash:

```
sh cart/build.sh
```

## How a Pokémon is made

`pkhex/gsc_pkhex.exe` uses PKHeX.Core to find a real Gen 1/Gen 2 encounter for the species. Encounters from the save's own game come first, then its paired game, then Crystal, then Red/Blue/Yellow. From that encounter it:

1. sets the trainer name and trainer ID from the save,
2. sets shiny DVs (Defense, Speed, and Special at 10, Attack 2/3/6/7/10/11/14/15),
3. raises the level until PKHeX accepts the evolution,
4. keeps the Pokémon only if PKHeX's `LegalityAnalysis` passes.

Legality follows the save's own era, the same way the PKHeX app does. A Game Boy cartridge save can't hold Pokémon that only exist on the 3DS Virtual Console, such as the international GS Ball Celebi. Game Boy–era events do count.

Some species can never be the player's own. The tool then takes a legal event and keeps that event's trainer name and ID:

| Species | Event | Shiny |
|---|---|---|
| Mew | Pokémon Center New York (Crystal), OT `PCNYa`–`d` | always shiny |
| Mew | Europe Tour (Red/Blue), OT `YOSHIRA` | never (fixed DVs). Use **Not shiny** |
| Celebi | Pokémon Center New York (Crystal), OT `PCNYa`–`d` | shiny or not. Both are added by default |

Use `--no-events` to skip these instead. Pokémon fill the first empty box slots, and the Pokédex is marked seen and caught.

## The legality checker

The written save is checked twice, and nothing is saved if either check fails:

- **PKHeX**: full `LegalityAnalysis` of every party and box Pokémon (encounter, moves, PP, level, DVs).
- **Byte checks** (`check_bytes` in `gsc_save_inject.py`, independent of PKHeX): both save checksums, species 1–251, level against experience, empty or repeated moves, and shiny DVs plus trainer name and ID for every injected Pokémon. The helper writes a manifest of each slot it filled: shiny or not, the player's or an event's. Every injected Pokémon must match that exactly.

Pokémon the save already had are left alone unless they fail the legality check (see the rebuild option). If they aren't shiny or belong to someone else, they're reported as notes.

## Save details

- Emulator clock data after the 32 KB of SRAM (mGBA, VBA) is kept.
- The game keeps a backup copy of its main data. PKHeX only updates part of it, so the tool rebuilds the whole backup from the main copy and sets both checksums, the same way the game does when you save.

## Rebuilding the PKHeX helper

`pkhex/gsc_pkhex.exe` needs `pkhex/PKHeX.Core.dll` and the .NET 10 runtime. Run `python setup_pkhex.py` in the repo root to download the DLL into `pkhex/` and `pkhex_src/`.

The source is in `pkhex_src/`. Rebuilding it needs the .NET 10 SDK:

```
cd pkhex_src
dotnet publish -c Release -o ../pkhex
```
