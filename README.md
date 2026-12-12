# Pokémon save tools

Tools for editing Pokémon Gen 2 and Gen 3 saves, and for moving saves on and off real cartridges.
Most tools are Python with a drag-and-drop window. The legality checks use [PKHeX.Core](https://github.com/kwsch/PKHeX).

| Folder | What it does | Games |
|---|---|---|
| [gen2-shiny-inject-and-cart](gen2-shiny-inject-and-cart/) | Adds legal shiny Pokémon owned by the save's trainer. Reads and writes real cartridges through an N64 Transfer Pak, including the in-game clock. | Gold, Silver, Crystal |
| [gen3-legal-shiny](gen3-legal-shiny/) | Makes every Pokémon in a save shiny and PKHeX-legal. | Ruby, Sapphire, Emerald, FireRed, LeafGreen |
| [gen3-living-dex-sorter](gen3-living-dex-sorter/) | Sorts the PC into National Dex order. Can also import missing species from a Ruby/Sapphire save and fill the remaining gaps with legal encounters. | FireRed, LeafGreen |
| [gen3-batteryless-save-inject](gen3-batteryless-save-inject/) | Puts a save inside a batteryless-patched `.gba` for flash or reproduction carts. | Ruby, Sapphire, Emerald, FireRed, LeafGreen |
| [CHEATS.md](CHEATS.md) | LeafGreen v1.1 cheat combinations for mGBA, which work with the `.cheats` files here. | LeafGreen |

Each folder has its own README with details.

## Setup

1. **Python 3.10+** on Windows. The windows need `tkinterdnd2`:
   ```
   pip install -r requirements.txt
   ```
2. **PKHeX.Core**: download it with
   ```
   python setup_pkhex.py
   ```
   This puts `PKHeX.Core.dll` 26.10.18 where the helpers expect it. It isn't kept in git (19 MB).
3. **.NET 10 runtime** runs the PKHeX helpers. The **.NET 10 SDK** is needed only to rebuild them.
4. For `gen3-living-dex-sorter --fill-missing`, build `fill_missing.exe` once (see that folder's README). It is a 92 MB self-contained file, too large for git.

## Not included

ROMs, saves, PKHeX, and mGBA aren't in this repository; `.gitignore` keeps them out. Use your own legally dumped games and saves. Tools that write a save make a backup first, but keep your own copies too.

## Licenses

- `gen2-shiny-inject-and-cart/cart/raphnet/` is from the raphnet-tech adapter manager and is GPL v3 (see the `LICENSE` there).
- PKHeX.Core is GPL v3.
