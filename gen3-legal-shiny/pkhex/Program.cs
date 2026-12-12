// PKHeX legality pass for a Gen 3 save.
// Feeds every party and box slot through PKHeX.Core, rewrites illegal Pokemon
// from the encounter PKHeX matched, and fills empty National Dex slots the same
// way gen3-living-dex-sorter/PKHeX Fill does.
//
//   legalize.exe <save.sav> --report <afailed.txt> [--write]
using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using PKHeX.Core;

var path = args.FirstOrDefault(a => !a.StartsWith("--"));
if (path is null || !File.Exists(path))
{
    Console.Error.WriteLine("Usage: legalize <save.sav> --report <afailed.txt> [--write]");
    return 1;
}
bool write = args.Contains("--write");
string? report = null;
for (int i = 0; i < args.Length - 1; i++)
    if (args[i] == "--report")
        report = args[i + 1];

var sav = SaveUtil.GetSaveFile(path)!;
var strings = GameInfo.Strings;
int fixedCount = 0;
int filled = 0;
var rows = new List<string>();

bool Legal(PKM pk) => new LegalityAnalysis(pk).Valid;

void Note(string where, PKM pk)
{
    var la = new LegalityAnalysis(pk);
    if (la.Valid)
        return;
    var why = string.Join(" | ", la.Results.Where(c => !c.Valid).Select(c => c.Result.ToString()));
    rows.Add($"{where}\tspecies {pk.Species}\tpid {pk.PID:X8}\t{why}");
}

bool WurmpleOk(PKM pk, ushort target)
{
    if (target is not (266 or 267 or 268 or 269))
        return true;
    bool silcoon = target is 266 or 267;
    return (pk.PID % 10 <= 4) == silcoon;
}

PKM? FromEncounters(ushort species, byte level)
{
    var template = sav.BlankPKM;
    template.Species = species;
    template.Gender = template.GetSaneGender();
    GameVersion[] versionOrder = [sav.Version, GameVersion.FR, GameVersion.LG, GameVersion.E, GameVersion.R, GameVersion.S, GameVersion.CXD];
    var encounters = EncounterMovesetGenerator.GenerateEncounters(template, sav, ReadOnlyMemory<ushort>.Empty, versionOrder)
        .OrderBy(e => e.Species != species)
        .ThenBy(e => e is IEncounterEgg);
    foreach (var enc in encounters.Take(40))
    {
        var pk = enc.ConvertToPKM(sav);
        if (pk is not PK3)
            pk = EntityConverter.ConvertToType(pk, typeof(PK3), out _);
        if (pk is null || pk.IsEgg)
            continue;
        if (pk.Species != species)
        {
            if (!WurmpleOk(pk, species))
                continue;
            pk.Species = species;
            if (!pk.IsNicknamed)
                pk.ClearNickname();
            pk.CurrentLevel = level;
            pk.RefreshAbility(pk.AbilityNumber >> 1);
            pk.ResetPartyStats();
        }
        pk.RefreshChecksum();
        if (Legal(pk))
            return pk;
    }
    return null;
}

bool Filtered(string value)
{
    WordFilterType kind = default;
    int index = 0;
    return WordFilter.IsFiltered(value, EntityContext.Gen3, out kind, out index);
}

void ClearFilter(PKM pk)
{
    if (!pk.IsNicknamed)
        pk.ClearNickname();
    else
        pk.IsNicknamed = false;
    pk.ClearNickname();
    var rng = Random.Shared;
    for (int n = 0; n < 40; n++)
    {
        var name = new char[rng.Next(4, 8)];
        for (int i = 0; i < name.Length; i++)
            name[i] = (i % 2 == 0) ? "BCDFGHJKLMNPRSTVW"[rng.Next(17)] : "AEIOU"[rng.Next(5)];
        var text = new string(name);
        if (Filtered(text))
            continue;
        pk.OriginalTrainerName = text;
        pk.RefreshChecksum();
        if (!Filtered(pk.OriginalTrainerName) && Legal(pk))
            return;
    }
}

PKM? Repair(PKM pk)
{
    if (Legal(pk))
        return pk;
    var la = new LegalityAnalysis(pk);
    bool filtered = la.Results.Any(c => c.Result.ToString().StartsWith("WordFilter"));
    if (filtered)
    {
        var named = pk.Clone();
        ClearFilter(named);
        if (Legal(named))
            return named;
    }
    if (la.EncounterMatch is IEncounterConvertible conv && la.EncounterMatch is not EncounterInvalid)
    {
        var plain = conv.ConvertToPKM(sav);
        if (plain is PK3 && Legal(plain))
            return plain;
        for (int n = 0; n < 24; n++)
        {
            var fresh = conv.ConvertToPKM(sav);
            if (fresh is not PK3)
                continue;
            if (fresh.Species != pk.Species)
            {
                if (!WurmpleOk(fresh, pk.Species))
                    continue;
                fresh.Species = pk.Species;
                if (!fresh.IsNicknamed)
                    fresh.ClearNickname();
            }
            fresh.CurrentLevel = pk.CurrentLevel >= 80 ? pk.CurrentLevel : (byte)80;
            if (la.EncounterMatch is EncounterEgg3)
                fresh.MetLevel = 0;
            fresh.RefreshChecksum();
            if (Legal(fresh))
                return fresh;
        }
    }
    return FromEncounters(pk.Species, pk.CurrentLevel >= 80 ? pk.CurrentLevel : (byte)80);
}

void Store(PKM pk, int box, int slot)
{
    sav.SetBoxSlotAtIndex(pk, box, slot, EntityImportSettings.None);
}

// Empty National Dex slots (box/slot N = species N), same rule as fill_missing.
var owned = new HashSet<ushort>();
foreach (var pk in sav.GetAllPKM())
    if (pk.Species != 0)
        owned.Add(pk.Species);
GameVersion[] versionOrder = [sav.Version, GameVersion.FR, GameVersion.E, GameVersion.R, GameVersion.S, GameVersion.CXD];
if (write)
{
    for (ushort species = 1; species <= 386; species++)
    {
        int index = species - 1;
        int box = index / sav.BoxSlotCount;
        int slot = index % sav.BoxSlotCount;
        if (box >= sav.BoxCount)
            break;
        if (owned.Contains(species) || sav.GetBoxSlotAtIndex(box, slot).Species != 0)
            continue;
        var template = sav.BlankPKM;
        template.Species = species;
        template.Gender = template.GetSaneGender();
        var encounters = EncounterMovesetGenerator.GenerateEncounters(template, sav, ReadOnlyMemory<ushort>.Empty, versionOrder)
            .OrderBy(e => e.Species != species)
            .ThenBy(e => e is IEncounterEgg)
            .ThenBy(e => Array.IndexOf(versionOrder, e.Version) is var i && i < 0 ? 99 : i);
        foreach (var enc in encounters)
        {
            var pk = enc.ConvertToPKM(sav);
            if (pk is not PK3)
                pk = EntityConverter.ConvertToType(pk, typeof(PK3), out _);
            if (pk is null || pk.IsEgg)
                continue;
            if (pk.Species != species)
            {
                if (!WurmpleOk(pk, species))
                    continue;
                pk.Species = species;
                if (!pk.IsNicknamed)
                    pk.ClearNickname();
                pk.CurrentLevel = 80;
                pk.RefreshAbility(pk.AbilityNumber >> 1);
                pk.ResetPartyStats();
            }
            pk.RefreshChecksum();
            if (!Legal(pk))
                continue;
            sav.SetBoxSlotAtIndex(pk, box, slot, EntityImportSettings.All);
            owned.Add(species);
            filled++;
            Console.WriteLine($"filled #{species:000} {strings.Species[species]} from {enc.LongName}");
            break;
        }
    }
}

for (int i = 0; i < sav.PartyCount; i++)
{
    var pk = sav.GetPartySlotAtIndex(i);
    if (pk.Species == 0)
        continue;
    var where = $"party {i + 1}";
    if (Legal(pk))
        continue;
    var better = Repair(pk);
    if (write && better is not null && Legal(better))
    {
        sav.SetPartySlotAtIndex(better, i, EntityImportSettings.None);
        fixedCount++;
        Console.WriteLine($"{where} species {pk.Species} fixed");
    }
    else
        Note(where, better ?? pk);
}

for (int box = 0; box < sav.BoxCount; box++)
{
    for (int slot = 0; slot < sav.BoxSlotCount; slot++)
    {
        var pk = sav.GetBoxSlotAtIndex(box, slot);
        if (pk.Species == 0)
            continue;
        var where = $"box {box + 1} slot {slot + 1}";
        if (Legal(pk))
            continue;
        var better = Repair(pk);
        if (write && better is not null && Legal(better))
        {
            Store(better, box, slot);
            fixedCount++;
            Console.WriteLine($"{where} species {pk.Species} fixed");
        }
        else
            Note(where, better ?? pk);
    }
}

if (write)
{
    var stamp = DateTime.Now.ToString("yyyy-MM-dd HHmmss");
    var backup = Path.Combine(Path.GetDirectoryName(path)!, Path.GetFileNameWithoutExtension(path) + $" - BACKUP before pkhex legalize {stamp}.sav");
    File.Copy(path, backup);
    File.WriteAllBytes(path, sav.Write().ToArray());
    Console.WriteLine($"Backup: {backup}");
    // Reload and report whatever PKHeX still rejects, including PID 0.
    rows.Clear();
    var check = SaveUtil.GetSaveFile(path)!;
    for (int i = 0; i < check.PartyCount; i++)
    {
        var pk = check.GetPartySlotAtIndex(i);
        if (pk.Species != 0)
            Note($"party {i + 1}", pk);
    }
    for (int box = 0; box < check.BoxCount; box++)
        for (int slot = 0; slot < check.BoxSlotCount; slot++)
        {
            var pk = check.GetBoxSlotAtIndex(box, slot);
            if (pk.Species != 0)
                Note($"box {box + 1} slot {slot + 1}", pk);
        }
}

if (report is not null)
    File.WriteAllText(report, rows.Count == 0 ? "" : string.Join(Environment.NewLine, rows) + Environment.NewLine);
Console.WriteLine(rows.Count == 0
    ? $"No legality failures found. fixed {fixedCount}, filled {filled}."
    : $"There are {rows.Count} failures. fixed {fixedCount}, filled {filled}.");
return rows.Count == 0 ? 0 : 2;
