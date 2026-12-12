// PKHeX side of gen2-shiny-inject-and-cart: Gold / Silver / Crystal saves (32 KB, no footer).
//
//   gsc_pkhex info     <save.sav>
//   gsc_pkhex check    <save.sav> [--report <file>]
//   gsc_pkhex generate <save.sav> <out.sav> --species all|1,25,150 [--plain 151,...]
//             [--level N] [--no-events] [--keep-illegal] [--manifest <file>] [--report <file>]
//
// generate builds each species from an encounter PKHeX knows for Gen 1 / Gen 2,
// gives it the save's trainer name and ID, makes it shiny (--plain: not shiny),
// and only stores it when PKHeX's LegalityAnalysis accepts it. A species that
// can never be the player's own (Mew, cartridge-era Celebi) is taken from a
// legal event instead and keeps the event's trainer, unless --no-events.
// Pokemon already in the save that PKHeX rejects are rebuilt in their slot
// (same species, at least the same level, same shininess) unless --keep-illegal.
// --manifest lists each placed slot with whether it is shiny and the player's.
//
// check runs LegalityAnalysis on every party and box slot and also reports
// whether each one is shiny and belongs to the save's trainer.
using System.Text;
using PKHeX.Core;

if (args.Length < 2)
    return Usage();
var command = args[0];
var path = args[1];
if (!File.Exists(path))
{
    Console.Error.WriteLine($"No such save: {path}");
    return 1;
}
string? Opt(string name)
{
    for (int i = 0; i < args.Length - 1; i++)
        if (args[i] == name)
            return args[i + 1];
    return null;
}

var loaded = SaveUtil.GetSaveFile(path);
if (loaded is not SAV2 sav)
{
    Console.Error.WriteLine("This is not a Gold, Silver, or Crystal save PKHeX can read.");
    return 1;
}
bool verbose = args.Contains("--verbose");
// Judge the save by its own era, as the PKHeX app does: a Game Boy cartridge
// save cannot hold 3DS Virtual Console-only Pokemon (such as the GS Ball Celebi),
// and Game Boy-era events count.
ParseSettings.InitFromSaveFileData(sav);
var strings = GameInfo.GetStrings(sav.Language == (int)LanguageID.Japanese ? "ja" : "en");

return command switch
{
    "info" => Info(),
    "check" => Check(sav, Opt("--report")),
    "generate" => Generate(),
    _ => Usage(),
};

static int Usage()
{
    Console.Error.WriteLine("usage: gsc_pkhex info|check|generate <save.sav> [...]");
    return 1;
}

int Info()
{
    Console.WriteLine($"version\t{sav.Version}");
    Console.WriteLine($"ot\t{sav.OT}");
    Console.WriteLine($"tid\t{sav.TID16}");
    Console.WriteLine($"language\t{(LanguageID)sav.Language}");
    Console.WriteLine($"party\t{sav.PartyCount}");
    int boxed = 0, free = 0;
    for (int b = 0; b < sav.BoxCount; b++)
        for (int s = 0; s < sav.BoxSlotCount; s++)
        {
            if (sav.GetBoxSlotAtIndex(b, s).Species == 0) free++;
            else boxed++;
        }
    Console.WriteLine($"boxed\t{boxed}");
    Console.WriteLine($"free\t{free}");
    return 0;
}

bool Owned(PKM pk, SAV2 s) => pk.OriginalTrainerName == s.OT && pk.TID16 == s.TID16;

string Describe(PKM pk) => $"#{pk.Species:000} {strings.Species[pk.Species]} Lv{pk.CurrentLevel}";

IEnumerable<(string Where, PKM Pk)> Slots(SAV2 s)
{
    for (int i = 0; i < s.PartyCount; i++)
    {
        var pk = s.GetPartySlotAtIndex(i);
        if (pk.Species != 0)
            yield return ($"party {i + 1}", pk);
    }
    for (int b = 0; b < s.BoxCount; b++)
        for (int slot = 0; slot < s.BoxSlotCount; slot++)
        {
            var pk = s.GetBoxSlotAtIndex(b, slot);
            if (pk.Species != 0)
                yield return ($"box {b + 1} slot {slot + 1}", pk);
        }
}

int Check(SAV2 s, string? report)
{
    int illegal = 0, notShiny = 0, notOwned = 0, total = 0;
    var rows = new List<string>();
    foreach (var (where, pk) in Slots(s))
    {
        total++;
        var la = new LegalityAnalysis(pk);
        var flags = new List<string>();
        if (!la.Valid)
        {
            illegal++;
            var why = string.Join("; ", la.Results.Where(r => !r.Valid).Select(r => $"{r.Identifier}: {r.Result}"));
            flags.Add($"ILLEGAL ({why})");
        }
        if (!pk.IsShiny) { notShiny++; flags.Add("not shiny"); }
        if (!Owned(pk, s)) { notOwned++; flags.Add($"OT {pk.OriginalTrainerName}/{pk.TID16:00000}"); }
        var line = $"{where,-16} {Describe(pk),-22} {(flags.Count == 0 ? "legal, shiny, yours" : string.Join(", ", flags))}";
        Console.WriteLine(line);
        if (flags.Count != 0)
            rows.Add(line);
    }
    Console.WriteLine();
    Console.WriteLine($"{total} Pokemon: {illegal} illegal, {notShiny} not shiny, {notOwned} not yours ({s.OT} {s.TID16:00000}).");
    if (report is not null)
        File.WriteAllText(report, string.Join(Environment.NewLine, rows) + (rows.Count > 0 ? Environment.NewLine : ""));
    return illegal == 0 ? 0 : 2;
}

int Generate()
{
    if (args.Length < 3)
        return Usage();
    var outPath = args[2];
    var speciesArg = Opt("--species") ?? "all";
    var plainArg = Opt("--plain") ?? "";
    bool events = !args.Contains("--no-events");
    int wantLevel = int.TryParse(Opt("--level"), out var lv) ? Math.Clamp(lv, 1, 100) : 1;

    // (species, shiny) in the order they are placed.
    var requested = new List<(ushort Species, bool Shiny)>();
    if (speciesArg.Equals("all", StringComparison.OrdinalIgnoreCase))
    {
        var have = Slots(sav).Select(x => x.Pk.Species).ToHashSet();
        for (ushort sp = 1; sp <= 251; sp++)
            if (!have.Contains(sp))
                requested.Add((sp, true));
    }
    else if (!speciesArg.Equals("none", StringComparison.OrdinalIgnoreCase) && !ParseList(speciesArg, true, requested))
        return 1;
    // Non-shiny requests are skipped when the save already holds a non-shiny
    // one of that species, so running again does not pile up duplicates.
    var plainList = new List<(ushort Species, bool Shiny)>();
    if (!plainArg.Equals("none", StringComparison.OrdinalIgnoreCase) && !ParseList(plainArg, false, plainList))
        return 1;
    var plainHave = Slots(sav).Where(x => !x.Pk.IsShiny).Select(x => x.Pk.Species).ToHashSet();
    foreach (var entry in plainList)
    {
        if (plainHave.Add(entry.Species))
            requested.Add(entry);
        else
            Console.WriteLine($"already has a non-shiny #{entry.Species:000} {strings.Species[entry.Species]}");
    }

    var skipped = new List<string>();
    var manifest = new List<string>();
    int added = 0, shinyCount = 0, ownCount = 0, replaced = 0;

    // Rebuild Pokemon already in the save that fail the save's own era rules
    // (e.g. a Virtual Console-only Celebi in a cartridge save), in the same slot.
    if (!args.Contains("--keep-illegal"))
    {
        foreach (var (where, old) in Slots(sav).ToList())
        {
            if (new LegalityAnalysis(old).Valid)
                continue;
            var fix = Build(old.Species, Math.Max(wantLevel, old.CurrentLevel), old.IsShiny, events, out var why);
            if (fix is null)
            {
                skipped.Add($"{where} #{old.Species:000} {strings.Species[old.Species]} is illegal and could not be rebuilt: {why}");
                continue;
            }
            var parts = where.Split(' ');
            if (parts[0] == "party")
                sav.SetPartySlotAtIndex(fix, int.Parse(parts[1]) - 1, EntityImportSettings.All);
            else
                sav.SetBoxSlotAtIndex(fix, int.Parse(parts[1]) - 1, int.Parse(parts[3]) - 1, EntityImportSettings.All);
            replaced++;
            bool mine = Owned(fix, sav);
            manifest.Add($"{where}\t{(fix.IsShiny ? 1 : 0)}\t{(mine ? 1 : 0)}");
            var who = mine ? $"{sav.OT} {sav.TID16:00000}" : $"event OT {fix.OriginalTrainerName} {fix.TID16:00000}";
            Console.WriteLine($"{where,-16} {Describe(fix),-22} REPLACED illegal one: {(fix.IsShiny ? "shiny" : "not shiny")}, {who}  ({why})");
        }
    }

    var free = new Queue<(int Box, int Slot)>();
    for (int b = 0; b < sav.BoxCount; b++)
        for (int s = 0; s < sav.BoxSlotCount; s++)
            if (sav.GetBoxSlotAtIndex(b, s).Species == 0)
                free.Enqueue((b, s));

    foreach (var (species, shiny) in requested)
    {
        if (free.Count == 0)
        {
            skipped.Add($"#{species:000} {strings.Species[species]}: the boxes are full");
            continue;
        }
        var pk = Build(species, wantLevel, shiny, events, out var source);
        if (pk is null)
        {
            skipped.Add($"#{species:000} {strings.Species[species]}: {source}");
            continue;
        }
        var (box, slot) = free.Dequeue();
        sav.SetBoxSlotAtIndex(pk, box, slot, EntityImportSettings.All);
        sav.SetSeen(species, true);
        sav.SetCaught(species, true);
        added++;
        bool own = Owned(pk, sav);
        if (pk.IsShiny) shinyCount++;
        if (own) ownCount++;
        manifest.Add($"box {box + 1} slot {slot + 1}\t{(pk.IsShiny ? 1 : 0)}\t{(own ? 1 : 0)}");
        var who = own ? $"{sav.OT} {sav.TID16:00000}" : $"event OT {pk.OriginalTrainerName} {pk.TID16:00000}";
        var note = pk.IsShiny == shiny ? "" : (shiny ? "  [no legal shiny exists]" : "  [no legal non-shiny exists]");
        Console.WriteLine($"box {box + 1,2} slot {slot + 1,2}  {Describe(pk),-22} {(pk.IsShiny ? "shiny" : "not shiny")}, {who}  ({source}){note}");
    }

    File.WriteAllBytes(outPath, sav.Write().ToArray());
    if (Opt("--manifest") is { } mf)
        File.WriteAllLines(mf, manifest);
    Console.WriteLine();
    Console.WriteLine($"Added {added} Pokemon: {shinyCount} shiny, {ownCount} belong to {sav.OT} ({sav.TID16:00000}), {added - ownCount} keep their event trainer.");
    if (replaced > 0)
        Console.WriteLine($"Replaced {replaced} illegal Pokemon with legal ones in the same slot.");
    foreach (var line in skipped)
        Console.WriteLine($"skipped {line}");

    // Reload what was written and run the full checker on it.
    Console.WriteLine();
    Console.WriteLine("Legality check of the written save:");
    var again = SaveUtil.GetSaveFile(outPath) as SAV2;
    if (again is null)
    {
        Console.Error.WriteLine("The written save could not be read back.");
        return 1;
    }
    return Check(again, Opt("--report"));
}

bool ParseList(string text, bool shiny, List<(ushort, bool)> into)
{
    foreach (var part in text.Split(',', StringSplitOptions.RemoveEmptyEntries | StringSplitOptions.TrimEntries))
    {
        if (ushort.TryParse(part, out var n) && n is >= 1 and <= 251)
        {
            into.Add((n, shiny));
            continue;
        }
        int idx = Array.FindIndex(strings.Species.ToArray(), x => x.Equals(part, StringComparison.OrdinalIgnoreCase));
        if (idx is >= 1 and <= 251)
            into.Add(((ushort)idx, shiny));
        else
        {
            Console.Error.WriteLine($"Not a Gen 2 species: {part}");
            return false;
        }
    }
    return true;
}

// Order of preference:
//   1. the player's own Pokemon, explained by PKHeX with an encounter from the save's game group
//   2. the player's own Pokemon, from any encounter PKHeX accepts
//   3. (events on) a legal event Pokemon, which keeps the event's trainer name and ID
// Within each, the requested shininess must match; step 3 falls back to the
// other shininess when the event only exists one way (fixed DVs, always-shiny).
PKM? Build(ushort species, int wantLevel, bool wantShiny, bool events, out string source)
{
    var template = new PK2 { Species = species };
    template.Gender = template.GetSaneGender();
    GameVersion[] order = [GameVersion.SI, GameVersion.GD, GameVersion.C, GameVersion.RD, GameVersion.BU, GameVersion.GN, GameVersion.YW];
    var encounters = EncounterMovesetGenerator.GenerateEncounters(template, sav, ReadOnlyMemory<ushort>.Empty, order)
        .OrderBy(e => e is IFixedTrainer { IsFixedTrainer: true })
        .ThenBy(VersionRank)
        .ThenBy(e => e.LevelMin)
        .ThenBy(e => e.Species != species)
        .Take(80)
        .ToList();
    if (encounters.Count == 0)
    {
        source = "PKHeX knows no Gen 1 / Gen 2 encounter for it";
        return null;
    }
    string last = "no encounter could be made legal and yours";
    var plans = new List<(bool Own, bool Strict, bool Shiny)>
    {
        (true, true, wantShiny),
        (true, false, wantShiny),
    };
    if (events)
    {
        plans.Add((false, false, wantShiny));
        plans.Add((false, false, !wantShiny));
    }
    foreach (var (own, strict, shiny) in plans)
    foreach (var enc in encounters)
    {
        for (int attempt = 0; attempt < 4; attempt++)
        {
            var pk = MakeFrom(enc, species, wantLevel, strict, own, shiny);
            if (pk is null)
                break;
            if (pk.IsShiny != shiny || Owned(pk, sav) != own)
                continue;
            var la = new LegalityAnalysis(pk);
            if (Accepted(la, enc, strict))
            {
                source = Source(la.EncounterMatch);
                return pk;
            }
            last = $"{enc.LongName}: " + string.Join("; ", la.Results.Where(r => !r.Valid).Select(r => r.Result.ToString()));
        }
    }
    source = last;
    return null;
}

// Legal; when strict, PKHeX must also explain it with an encounter from the
// same game group as the one it was built from.
bool Accepted(LegalityAnalysis la, IEncounterable built, bool strict) =>
    la.Valid && (!strict || VersionRank(la.EncounterMatch) <= VersionRank(built));

string Source(IEncounterable e) => e.LongName.Contains('(') ? e.LongName : $"{e.LongName} ({e.Version})";

// Prefer encounters from the save's own game, then its pair, then Crystal, then Gen 1.
int VersionRank(IEncounterable e)
{
    bool crystalSave = sav.Version == GameVersion.C;
    var v = e.Version;
    if (v == sav.Version || (!crystalSave && v == GameVersion.GS) || v == GameVersion.Gen2 && !crystalSave)
        return 0;
    if (v is GameVersion.GD or GameVersion.SI or GameVersion.GS)
        return crystalSave ? 2 : 1;
    if (v == GameVersion.C)
        return crystalSave ? 0 : 2;
    return 3;
}

PKM? MakeFrom(IEncounterable enc, ushort species, int wantLevel, bool strict, bool own, bool shiny)
{
    if (enc is not IEncounterConvertible conv)
        return null;
    PKM pk = conv.ConvertToPKM(sav);
    if (pk is not PK2)
        pk = EntityConverter.ConvertToType(pk, typeof(PK2), out _)!;
    if (pk is not PK2 pk2)
        return null;
    if (pk2.IsEgg)
    {
        pk2.IsEgg = false;
        pk2.CurrentLevel = 5;
        pk2.CurrentFriendship = pk2.PersonalInfo.BaseFriendship;
        pk2.MetLevel = 1;
    }
    if (own)
    {
        // Belongs to the player in this save.
        pk2.OriginalTrainerName = sav.OT;
        pk2.TID16 = sav.TID16;
        pk2.Language = sav.Language;
    }
    if (shiny)
        pk2.SetShiny();
    else if (pk2.IsShiny)
        pk2.IV_DEF = (pk2.IV_DEF + 1) & 15;
    if (pk2.Species != species)
        pk2.Species = species;
    pk2.ClearNickname();

    int start = Math.Max(wantLevel, pk2.CurrentLevel);
    for (int level = start; level <= 100; level++)
    {
        pk2.CurrentLevel = (byte)level;
        pk2.ResetPartyStats();
        pk2.HealPP();
        var check = new LegalityAnalysis(pk2);
        if (Accepted(check, enc, strict))
            return pk2;
        if (verbose && (level == start || level % 10 == 0))
            Console.Error.WriteLine($"  {enc.LongName} Lv{level}: " + string.Join("; ", check.Results.Where(r => !r.Valid).Select(r => $"{r.Identifier}: {r.Result}")));
        // Below the evolution level only a higher level helps; past it, stop.
        if (level >= start + 70)
            break;
    }
    pk2.CurrentLevel = (byte)start;
    pk2.ResetPartyStats();
    return pk2;
}
