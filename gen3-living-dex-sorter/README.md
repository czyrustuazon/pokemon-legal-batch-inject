# Gen 3 living dex sorter

Turns a FireRed/LeafGreen PC into a living dex: one of each species, in National Dex order.

- Box 1 slot 1 is #001 Bulbasaur and Box 13 slot 26 is #386 Deoxys. A missing species leaves its slot empty.
- The best copy of each species goes in its slot: shiny first, then a non-egg, then the first one found.
- Duplicates fill the 34 slots after #386, shinies first. Any that still don't fit are exported as `.pk3` files to `Overflow PK3/`, which you can import back with PKHeX.
- Corrupt entries (Bad Eggs, failed checksums, unknown species) are removed.
- The party isn't touched.

## Use

Close mGBA first. Afterwards, load the in-game save, not an older savestate. Every step backs up the `.sav` before writing, and the result is re-read and verified.

Run the scripts from this folder. With no save given, they use `Pokemon - Leaf Green Version (U) (V1.1).sav` in the parent folder.

| Command | What it does |
|---|---|
| `python sort_pc_by_dex.py` | Sort the PC into National Dex order |
| `python sort_pc_by_dex.py --import-ruby [RUBY.sav]` | Then copy species you don't have from a Ruby/Sapphire save into their dex slots |
| `python sort_pc_by_dex.py --fill-missing` | Then fill remaining gaps with legal encounters from PKHeX's encounter database (pre-evolutions are evolved and set to Lv80) |
| `python sort_pc_by_dex.py --import-ruby --fill-missing` | All three, in that order |
| `python sort_pc_by_dex.py path/to/game.sav` | Use a different save |

Options:

- `--dry-run` shows what would happen without writing.
- `--no-sort` skips the sort; the PC must already be sorted.
- `--overflow-dir DIR` puts the exported `.pk3` files somewhere else.

`import_from_ruby.py` can also run on its own: `python import_from_ruby.py [ruby.sav] [leafgreen.sav] [--dry-run]`. It reads the Ruby PC and party but never writes to the Ruby save. Imported species are marked seen and caught in the LeafGreen Pokédex, as a trade would. Without a path, the default Ruby save is `../Work/Poke Editor/POKEMON_RUBY_AXVE00.SAV`, relative to the parent folder.

## Building fill_missing.exe

`--fill-missing` uses `PKHeX Fill/fill_missing.exe`. It is a self-contained single-file build of `PKHeX Fill/Program.cs`, about 92 MB, so it isn't kept in git. To build it you need the .NET 10 SDK; PKHeX.Core comes from NuGet:

```
cd "PKHeX Fill"
dotnet publish -c Release -r win-x64 --self-contained -p:PublishSingleFile=true -o .
```

Run on its own, `fill_missing.exe <save.sav>` is a dry run; add `--write` to write (it makes a backup first).
