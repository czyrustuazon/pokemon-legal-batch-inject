# Gen 3 legal shiny

Makes every Pokémon in a Ruby, Sapphire, Emerald, FireRed, or LeafGreen save shiny, and checks each one with PKHeX's legality analysis.

## Use

Double-click `gba_shiny_ui.pyw` and drop a `.sav` onto the window. It changes the save in place:

1. Every wild and stationary Pokémon is regenerated as a shiny. It gets a Method 1 PID (the GBA RNG pattern PKHeX checks) and new IVs from the same seed. Hatched Pokémon keep their IVs.
2. Each shiny gets its own trainer name, trainer ID, and secret ID. These come from the game's own ID generator, because one secret ID can't make every nature Method-1 shiny.
3. PKHeX checks every Pokémon. Any it rejects is moved onto a legal encounter.

What isn't made shiny:

- In-game trades, fateful events, and anything met at the event location (255) are left alone.
- Colosseum/XD Pokémon that can be bred become hatched eggs (met level 0) and are made shiny the same way.
- Colosseum/XD legendaries are replaced with the English event of that species from PKHeX's Gen 3 gift list. Those events are shiny-locked, so these stay non-shiny.

Before writing, a backup is made beside the save. The backups are removed once PKHeX accepts every Pokémon. Any Pokémon still failing are listed in `afailed.txt` in this folder.

## Command line

```
python gba_legal_shiny.py "<save>.sav"                     # regenerate as shiny, OT AURUM / TID 12345
python gba_legal_shiny.py "<save>.sav" --ot NAME --tid 54321
python gba_legal_shiny.py "<save>.sav" --random-trainers   # unique OT, TID and SID per shiny
python gba_legal_shiny.py "<save>.sav" --fix-encounters    # only move failing Pokémon onto legal encounters
python gba_legal_shiny.py "<save>.sav" --repair            # only fix what PKHeX reported
#   --seed N   repeatable random choices
```

Each run ends with a PKHeX audit written to `afailed.txt`.

## Files

| File | Purpose |
|---|---|
| `gba_legal_shiny.py` | The tool |
| `gba_shiny_ui.pyw` | The drag-and-drop window |
| `encounter3.py` | Gen 3 encounter matching (wild slots, statics, eggs, events) |
| `pkhex_data/` | Encounter slot tables and evolution data exported from PKHeX |
| `personal_g3.bin`, `move_pp_g3.bin` | Gen 3 species and move data |
| `pkhex/legalize.exe` | PKHeX.Core legality pass, compiled from `pkhex/Program.cs`. It runs with `dotnet exec` and needs `pkhex/PKHeX.Core.dll` (run `python setup_pkhex.py` in the repo root) and the .NET 10 runtime. |
