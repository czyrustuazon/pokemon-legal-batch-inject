// Fill the empty National Dex slots of a dex-sorted FRLG PC (Box/slot N = #N) using PKHeX's
// Encounter Database logic: for each missing species, generate the encounters PKHeX lists for it,
// convert one to a Pokemon with the save's trainer info, and if the encounter is a pre-evolution,
// change the species to the target and set level 80. Only legal results are kept.
//
// Usually run through sort_pc_by_dex.py --fill-missing. Directly:
//   fill_missing.exe <save.sav>            dry run
//   fill_missing.exe <save.sav> --write    write (makes a backup first)
//
// Build: dotnet publish -c Release -r win-x64 --self-contained -p:PublishSingleFile=true -o .
using PKHeX.Core;

var path = args.FirstOrDefault(a => !a.StartsWith("--"));
if (path is null || !File.Exists(path))
{
    Console.Error.WriteLine("Usage: fill_missing <save.sav> [--write]");
    return 1;
}
bool write = args.Contains("--write");

var sav = (SAV3)SaveUtil.GetSaveFile(path)!;
Console.WriteLine($"Loaded {sav.Version} save: {sav.OT} ({sav.DisplayTID:00000})");

var owned = new HashSet<ushort>();
foreach (var pk in sav.GetAllPKM())
    if (pk.Species != 0) owned.Add(pk.Species);

// Prefer encounters from the save's own game, then the other Gen 3 games.
GameVersion[] versionOrder = [sav.Version, GameVersion.FR, GameVersion.E, GameVersion.R, GameVersion.S, GameVersion.CXD];

var strings = GameInfo.Strings;
int added = 0;
var failed = new List<string>();
var filledSlots = new List<int>();

for (ushort species = 1; species <= 386; species++)
{
    int slot = species - 1;
    if (owned.Contains(species) || sav.GetBoxSlotAtIndex(slot).Species != 0)
        continue;

    var name = strings.Species[species];
    var template = sav.BlankPKM;
    template.Species = species;
    template.Gender = template.GetSaneGender();

    var encounters = EncounterMovesetGenerator.GenerateEncounters(template, sav, ReadOnlyMemory<ushort>.Empty, versionOrder)
        .OrderBy(e => e.Species != species)                // no evolving needed first
        .ThenBy(e => e is IEncounterEgg)                   // avoid eggs
        .ThenBy(e => Array.IndexOf(versionOrder, e.Version) is var i && i < 0 ? 99 : i);

    PKM? result = null;
    IEncounterable? used = null;
    foreach (var enc in encounters)
    {
        var pk = enc.ConvertToPKM(sav);
        if (pk is not PK3)  // Colosseum/XD encounters come out as CK3/XK3
            pk = EntityConverter.ConvertToType(pk, typeof(PK3), out _);
        if (pk is null || pk.IsEgg)
            continue;
        if (pk.Species != species)
        {
            pk.Species = species;
            if (!pk.IsNicknamed)
                pk.ClearNickname();
            pk.CurrentLevel = 80;
            pk.RefreshAbility(pk.AbilityNumber >> 1);
            pk.ResetPartyStats();
        }
        pk.RefreshChecksum();
        var la = new LegalityAnalysis(pk);
        if (!la.Valid)
            continue;
        result = pk;
        used = enc;
        break;
    }

    if (result is null)
    {
        failed.Add($"#{species:000} {name}");
        continue;
    }

    var how = used!.Species == species ? $"Lv{result.CurrentLevel}" : $"from {strings.Species[used.Species]}, now Lv80";
    Console.WriteLine($"  #{species:000} {name,-11} {used.Version,-4} {used.LongName} ({how}) -> Box {slot / 30 + 1} slot {slot % 30 + 1}");
    if (write)
        sav.SetBoxSlotAtIndex(result, slot, EntityImportSettings.All);
    filledSlots.Add(slot);
    added++;
}

Console.WriteLine($"{added} filled; {failed.Count} with no legal encounter: {string.Join(", ", failed)}");

if (write)
{
    var stamp = DateTime.Now.ToString("yyyy-MM-dd HHmmss");
    var backup = Path.Combine(Path.GetDirectoryName(path)!, Path.GetFileNameWithoutExtension(path) + $" - BACKUP before encounter fill {stamp}.sav");
    File.Copy(path, backup);
    Console.WriteLine($"Backup: {backup}");
    File.WriteAllBytes(path, sav.Write().ToArray());

    // Verify: reload and re-check legality of everything in the dex slots.
    var check = (SAV3)SaveUtil.GetSaveFile(path)!;
    var bad = new List<string>();
    for (int i = 0; i < 386; i++)
    {
        var pk = check.GetBoxSlotAtIndex(i);
        if (pk.Species == 0) continue;
        if (pk.Species != i + 1) bad.Add($"slot {i + 1} has {strings.Species[pk.Species]}");
        else if (filledSlots.Contains(i) && !new LegalityAnalysis(pk).Valid) bad.Add($"#{i + 1:000} {strings.Species[pk.Species]} not legal");
    }
    if (bad.Count != 0)
    {
        File.Copy(backup, path, true);
        Console.Error.WriteLine("Verification failed, restored backup: " + string.Join("; ", bad));
        return 2;
    }
    Console.WriteLine($"Verified: {check.GetAllPKM().Count(p => p.Species != 0)} Pokemon, all in their dex slots and legal.");
}
else
{
    Console.WriteLine("Dry run - nothing written.");
}
return 0;
