"""Gen 3 encounter match, using PKHeX's slot tables and evolution data.

A Pokémon matches when its version, met location, and met level fit a wild
slot, a stationary or gift, a hatched egg, or an event (met location 255).
The slot species may be an earlier stage of the stored species.
"""

from __future__ import annotations

import struct
from functools import lru_cache
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE / "pkhex_data"
UNDiscovered = 15
BABIES = {172, 173, 174, 175, 236, 238, 239, 240, 298, 360}

# species, level, location, versions, fateful, egg gift
# Versions follow PKHeX: 1 Ruby, 2 Sapphire, 3 Emerald, 4 FireRed, 5 LeafGreen.
STATICS = (
    (243, 50, 101, (4, 5), False, False),
    (244, 50, 101, (4, 5), False, False),
    (245, 50, 101, (4, 5), False, False),
    (1, 5, 88, (4, 5), False, False),
    (4, 5, 88, (4, 5), False, False),
    (7, 5, 88, (4, 5), False, False),
    (138, 5, 96, (4, 5), False, False),
    (140, 5, 96, (4, 5), False, False),
    (142, 5, 96, (4, 5), False, False),
    (106, 25, 98, (4, 5), False, False),
    (107, 25, 98, (4, 5), False, False),
    (129, 5, 104, (4, 5), False, False),
    (131, 25, 134, (4, 5), False, False),
    (133, 25, 94, (4, 5), False, False),
    (175, 5, 253, (4, 5), False, True),
    (143, 30, 112, (4, 5), False, False),
    (143, 30, 116, (4, 5), False, False),
    (101, 34, 142, (4, 5), False, False),
    (97, 30, 176, (4, 5), False, False),
    (144, 50, 139, (4, 5), False, False),
    (145, 50, 142, (4, 5), False, False),
    (146, 50, 175, (4, 5), False, False),
    (150, 70, 141, (4, 5), False, False),
    (249, 70, 174, (4, 5), True, False),
    (250, 70, 174, (4, 5), True, False),
    (63, 9, 94, (4,), False, False),
    (35, 8, 94, (4,), False, False),
    (123, 25, 94, (4,), False, False),
    (147, 18, 94, (4,), False, False),
    (137, 26, 94, (4,), False, False),
    (386, 30, 187, (4,), True, False),
    (63, 7, 94, (5,), False, False),
    (35, 12, 94, (5,), False, False),
    (127, 18, 94, (5,), False, False),
    (147, 24, 94, (5,), False, False),
    (137, 18, 94, (5,), False, False),
    (386, 30, 187, (5,), True, False),
    (252, 5, 16, (1, 2, 3), False, False),
    (255, 5, 16, (1, 2, 3), False, False),
    (258, 5, 16, (1, 2, 3), False, False),
    (345, 20, 10, (1, 2, 3), False, False),
    (347, 20, 10, (1, 2, 3), False, False),
    (351, 25, 34, (1, 2, 3), False, False),
    (374, 5, 13, (1, 2, 3), False, False),
    (360, 5, 253, (1, 2, 3), False, True),
    (352, 30, 34, (1, 2, 3), False, False),
    (352, 30, 35, (1, 2, 3), False, False),
    (100, 25, 62, (1, 2, 3), False, False),
    (377, 40, 82, (1, 2, 3), False, False),
    (378, 40, 81, (1, 2, 3), False, False),
    (379, 40, 83, (1, 2, 3), False, False),
    (384, 70, 85, (1, 2, 3), False, False),
    (381, 40, 16, (1,), False, False),
    (380, 50, 73, (1,), False, False),
    (383, 45, 72, (1,), False, False),
    (101, 30, 66, (1,), False, False),
    (380, 40, 16, (2,), False, False),
    (381, 50, 73, (2,), False, False),
    (382, 45, 72, (2,), False, False),
    (101, 30, 66, (2,), False, False),
    (380, 40, 16, (3,), False, False),
    (381, 40, 16, (3,), False, False),
    (382, 70, 203, (3,), False, False),
    (383, 70, 205, (3,), False, False),
    (101, 30, 197, (3,), False, False),
    (152, 5, 0, (3,), False, False),
    (155, 5, 0, (3,), False, False),
    (158, 5, 0, (3,), False, False),
    (185, 40, 58, (3,), False, False),
    (380, 50, 73, (3,), True, False),
    (381, 50, 73, (3,), True, False),
    (151, 30, 201, (3,), True, False),
    (249, 70, 211, (3,), True, False),
    (250, 70, 211, (3,), True, False),
    (386, 30, 200, (3,), True, False),
)


def _linker_spans(data: bytes, width: int) -> list[tuple[int, int]]:
    count = struct.unpack_from("<H", data, 2)[0]
    spans = []
    for i in range(count):
        start = struct.unpack_from("<I" if width == 4 else "<H", data, 4 + i * width)[0]
        end = struct.unpack_from("<I" if width == 4 else "<H", data, 4 + (i + 1) * width)[0]
        spans.append((start, end))
    return spans


def _load_slots(name: str, swarm: bool = False) -> dict[int, list[tuple[int, int, int]]]:
    data = (DATA / name).read_bytes()
    by_loc: dict[int, list[tuple[int, int, int]]] = {}
    size = 14 if swarm else 10
    for start, end in _linker_spans(data, 4):
        area = data[start:end]
        if len(area) < 4:
            continue
        location = area[0]
        body = area[4:]
        slots = by_loc.setdefault(location, [])
        for off in range(0, len(body) - (size - 1), size):
            species = struct.unpack_from("<H", body, off)[0]
            level_min = body[off + 4]
            level_max = body[off + 5]
            slots.append((species, level_min, level_max))
    return by_loc


def _load_evos() -> tuple[dict[int, list[int]], dict[int, int]]:
    data = (DATA / "evos_g3.pkl").read_bytes()
    forward: dict[int, list[tuple[int, int]]] = {}
    for index, (start, end) in enumerate(_linker_spans(data, 2)):
        chunk = data[start:end]
        methods = []
        for off in range(0, len(chunk) - 7, 8):
            species = struct.unpack_from("<H", chunk, off + 4)[0]
            level = chunk[off + 7]
            methods.append((species, level))
        forward[index] = methods
    reverse: dict[int, list[int]] = {}
    for src, methods in forward.items():
        for dst, _level in methods:
            reverse.setdefault(dst, []).append(src)
    min_level = {species: 1 for species in range(387)}
    changed = True
    while changed:
        changed = False
        for src, methods in forward.items():
            for dst, level in methods:
                need = max(min_level.get(src, 1), level or min_level.get(src, 1))
                if min_level.get(dst, 1) < need:
                    min_level[dst] = need
                    changed = True
    return reverse, min_level


@lru_cache(maxsize=1)
def _tables():
    slots = {
        1: _load_slots("encounter_r.pkl"),
        2: _load_slots("encounter_s.pkl"),
        3: _load_slots("encounter_e.pkl"),
        4: _load_slots("encounter_fr.pkl"),
        5: _load_slots("encounter_lg.pkl"),
    }
    swarm = _load_slots("encounter_rse_swarm.pkl", swarm=True)
    for version in (1, 2, 3):
        for location, rows in swarm.items():
            slots[version].setdefault(location, []).extend(rows)
    reverse, min_level = _load_evos()
    personal = (HERE / "personal_g3.bin").read_bytes()
    return slots, reverse, min_level, personal


def _origins(species: int, reverse: dict[int, list[int]]) -> set[int]:
    seen = {species}
    pending = [species]
    while pending:
        current = pending.pop()
        for src in reverse.get(current, ()):
            if src not in seen and src:
                seen.add(src)
                pending.append(src)
    return seen


def _level(species: int, exp: int, personal: bytes) -> int:
    import gba_legal_shiny as game

    rate = personal[species * 0x1C + 0x13]
    lo, hi = 1, 100
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if game.exp_for(mid, rate) <= exp:
            lo = mid
        else:
            hi = mid - 1
    return lo


def _hatch_ok(location: int, version: int) -> bool:
    # PKHeX EggHatchLocation3. Bits: Ruby/Sapphire, Emerald, FireRed/LeafGreen.
    flags = (DATA / "hatch3.bin").read_bytes()
    if location < 0 or location >= len(flags):
        return False
    if version in (1, 2):
        mask = 1
    elif version == 3:
        mask = 2
    elif version in (4, 5):
        mask = 4
    else:
        return False
    return (flags[location] & mask) != 0


def _breedable(species: int, personal: bytes) -> bool:
    if species in BABIES:
        return True
    egg1 = personal[species * 0x1C + 0x14]
    egg2 = personal[species * 0x1C + 0x15]
    return egg1 != UNDiscovered and egg2 != UNDiscovered


def suggest_met(species: int, version: int, level: int) -> tuple | None:
    """A legal met version, location, and level for this species, or ('event',).

    The level in the result is the level the Pokémon must be at least. Callers
    raise experience when the current level is below an evolution.
    """
    slots, reverse, min_level, _personal = _tables()
    origins = _origins(species, reverse)
    need = max(level, min_level.get(species, 1))
    order = [version] + [v for v in (1, 2, 3, 4, 5) if v != version]
    for ver in order:
        table = slots.get(ver)
        if not table:
            continue
        for location, rows in table.items():
            for enc_species, lo, hi in rows:
                if enc_species not in origins or lo > need:
                    continue
                met_level = hi if hi <= need else lo
                return ver, location, met_level, need
    for enc_species, loc, st_level, versions, fateful, is_egg in STATICS:
        if fateful or is_egg or enc_species not in origins:
            continue
        if st_level > need:
            continue
        ver = version if version in versions else versions[0]
        return ver, loc, st_level, max(need, st_level)
    return ("event",)


def encounter_problem(
    species: int,
    version: int,
    met: int,
    met_level: int,
    exp: int,
    fateful: bool,
    egg_flag: bool,
) -> str | None:
    """Empty when PKHeX can match an encounter. Otherwise the failure text."""
    if met == 255:
        return None
    slots, reverse, min_level, personal = _tables()
    if egg_flag:
        return None
    origins = _origins(species, reverse)
    level = _level(species, exp, personal)
    if level < min_level.get(species, 1):
        return "unable to match an encounter"

    if met_level == 0 and not fateful and _hatch_ok(met, version):
        bases = [sp for sp in origins if not reverse.get(sp)]
        if any(_breedable(sp, personal) for sp in bases):
            return None

    if version == 15:
        return None
    if version not in slots:
        return "unable to match an encounter"

    for enc_species, level_min, level_max, fate, is_egg in _static_rows(version):
        if fate != fateful or enc_species not in origins:
            continue
        if is_egg:
            if met == 253 and met_level == 0:
                return None
            continue
        if met == level_min and met_level == level_max:
            return None

    if fateful:
        return "unable to match an encounter"

    for enc_species, lo, hi in slots[version].get(met, ()):
        if enc_species in origins and lo <= met_level <= hi:
            return None
    return "unable to match an encounter"


def _static_rows(version: int):
    for species, level, location, versions, fateful, is_egg in STATICS:
        if version in versions:
            yield species, location, level, fateful, is_egg
