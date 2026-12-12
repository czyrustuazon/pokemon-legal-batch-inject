"""Make a Gen 3 GBA save PKHeX-legal and shiny.

Works on Ruby, Sapphire, Emerald, FireRed, and LeafGreen saves.

  python gba_legal_shiny.py "Pokemon - Leaf Green Version (U) (V1.1).sav"

Wild and stationary Pokemon get a Method 1 PID (upper 16 bits of the GBA RNG,
which is what PKHeX checks) and new IVs from that same seed. Hatched Pokemon
keep their IVs. Every one of those is shiny under OT / visible ID, with its
own secret ID, because one secret ID cannot be Method-1 shiny for every nature.

Colosseum / XD Pokemon that can be bred are rewritten as hatched eggs (met
level 0) and made shiny the same way. Colosseum / XD legendaries are replaced
with the English event of that species from PKHeX's Gen 3 gift list. Those
events are shiny-locked, so they stay non-shiny.

In-game trades, fateful events, and anything already met at the event location
(255) are left alone. Backups written beside the save are removed when PKHeX accepts every Pokemon.
"""

from __future__ import annotations

import argparse
import random
import shutil
import subprocess
import struct
import sys
from pathlib import Path

from encounter3 import _hatch_ok, encounter_problem, suggest_met

MUL = 0x41C64E6D
ADD = 0x6073
MASK = 0xFFFFFFFF
ORDER = [
    "GAEM", "GAME", "GEAM", "GEMA", "GMAE", "GMEA",
    "AGEM", "AGME", "AEGM", "AEMG", "AMGE", "AMEG",
    "EGAM", "EGMA", "EAGM", "EAMG", "EMGA", "EMAG",
    "MGAE", "MGEA", "MAGE", "MAEG", "MEGA", "MEAG",
]
# PKHeX SpeciesConverter.Table3InternalToNational. The save stores the Gen 3
# internal index; National Dex is raw + this delta for indexes >= 277.
# Indexes 252..276 do not convert (PKHeX returns 0).
_T3_INTERNAL_TO_NATIONAL = (
    -25, -25, -25,
    -25, -25, -25, -25, -25, -25, -25, -25, -25, -25,
    -25, -25, -25, -25, -25, -25, -25, -25, -25, -25,
    -25, -11, -11, -11, -28, -28, -21, -21, 19, -31,
    -31, -28, -28, 7, 7, -15, -15, 35, 25, 25,
    -21, 3, -20, 16, 16, 45, 15, 15, 21, 21,
    -12, -12, -4, -4, -4, -39, -39, -28, -28, -17,
    -17, 22, 22, 22, -13, -13, 15, 15, -11, -11,
    -52, -26, -26, -42, -42, -52, -49, -49, -25, -25,
    0, -6, -6, -48, -77, -77, -77, -51, -51, -12,
    -77, -77, -77, -7, -7, -7, -17, -24, -24, -43,
    -45, -12, -78, -78, -78, -34, -73, -73, -43, -43,
    -43, -43, -112, -112, -112, -24, -24, -24, -24, -24,
    -24, -24, -24, -24, -22, -22, -22, -27, -27, -24,
    -24, -53,
)


def national_species(raw: int) -> int:
    """Gen 3 internal species index to National Dex, matching PKHeX GetNational3."""
    if raw < 252:
        return raw
    shift = raw - 277
    if shift < 0 or shift >= len(_T3_INTERNAL_TO_NATIONAL):
        return 0
    return raw + _T3_INTERNAL_TO_NATIONAL[shift]


# Fixed in-game trade PIDs (FRLG and RSE). Changing their OT fails PKHeX.
TRADE_PIDS = {
    0x00009CAE, 0x498A2E1D, 0x151943D7, 0x06341016, 0x5C77ECFA, 0x482CAC89,
    0x4C970B89, 0x00EECA15, 0x451308AB, 0x4C970B9E, 0x00EECA19,
    0x00009C40, 0x498A2E17, 0x4C970B7F, 0x00000084, 0x0000006F, 0x0000007F, 0x0000008B,
}
# species -> (ot, tid, sid, version, level, moves, shiny, fateful, gender)
# shiny: "never" uses PKHeX's regular anti-shiny BACD. "random" may be shiny.
# gender: "s7" = RandS7, "m" = male, "f" = female.
EVENTS = {
    144: ("10ANNIV", 6227, 0, 2, 70, (97, 170, 58, 115), "never", False, "s7"),
    145: ("10 ANIV", 6808, 0, 2, 70, (97, 197, 65, 268), "never", False, "s7"),
    146: ("10 ANIV", 6808, 0, 2, 70, (97, 203, 53, 219), "never", False, "s7"),
    243: ("10ANNIV", 6227, 0, 2, 70, (98, 209, 115, 242), "never", False, "s7"),
    244: ("10ANNIV", 6227, 0, 2, 70, (83, 23, 53, 207), "never", False, "s7"),
    245: ("10ANNIV", 6227, 0, 2, 70, (16, 62, 54, 243), "never", False, "s7"),
    249: ("10ANNIV", 6227, 0, 2, 70, (105, 56, 240, 129), "never", False, "s7"),
    250: ("10ANNIV", 6227, 0, 2, 70, (105, 126, 241, 129), "never", False, "s7"),
    251: ("10 ANIV", 10, 0, 2, 70, (246, 248, 226, 195), "never", False, "s7"),
    380: ("10ANNIV", 6227, 0, 2, 70, (296, 94, 105, 204), "never", False, "s7"),
    381: ("10ANNIV", 6227, 0, 2, 70, (295, 94, 105, 349), "never", False, "s7"),
    385: ("WISHMKR", 20043, 0, 2, 5, (273, 93, 156, 0), "random", False, "m"),
    386: ("DOEL", 28606, 0, 2, 70, (322, 105, 354, 63), "never", True, "s7"),
}
HATCH_FRLG = 146
HATCH_RSE = 32
UNDiscovered = 15
# Babies are Undiscovered as parents, and they are still legal hatched eggs.
BABIES = {172, 173, 174, 175, 236, 238, 239, 240, 298, 360}


def encode_name(name: str, width: int) -> bytes:
    out = bytearray()
    for ch in name:
        if "A" <= ch <= "Z":
            out.append(0xBB + ord(ch) - ord("A"))
        elif "a" <= ch <= "z":
            out.append(0xD5 + ord(ch) - ord("a"))
        elif ch == " ":
            out.append(0x00)
        elif ch.isdigit():
            out.append(0xA1 + int(ch))
        else:
            raise ValueError(name)
    if len(out) > width:
        raise ValueError(name)
    if len(out) < width:
        out.append(0xFF)
    while len(out) < width:
        out.append(0xFF)
    return bytes(out)


def advance(seed: int) -> int:
    return (seed * MUL + ADD) & MASK


def next16(seed: int) -> tuple[int, int]:
    seed = advance(seed)
    return seed, seed >> 16


def next15(seed: int) -> tuple[int, int]:
    seed = advance(seed)
    return seed, (seed >> 16) & 0x7FFF


def ivs_from_calls(iv1: int, iv2: int) -> tuple[int, int, int, int, int, int]:
    return (
        iv1 & 31, (iv1 >> 5) & 31, (iv1 >> 10) & 31,
        iv2 & 31, (iv2 >> 5) & 31, (iv2 >> 10) & 31,
    )


def shiny(pid: int, tid: int, sid: int) -> bool:
    return ((pid >> 16) ^ (pid & 0xFFFF) ^ tid ^ sid) < 8


def secret_for(pid: int, tid: int) -> int:
    return ((pid >> 16) ^ (pid & 0xFFFF) ^ tid) & 0xFFFF


def gender_of(ratio: int, pid: int) -> int:
    if ratio == 255:
        return 2
    if ratio == 254:
        return 1
    if ratio == 0:
        return 0
    return 1 if (pid & 0xFF) < ratio else 0


def gender_ok(ratio: int, gender: int, low: int) -> bool:
    return gender_of(ratio, low) == gender


def unown_form(pid: int) -> int:
    return (((pid & 0x03000000) >> 18) | ((pid & 0x00030000) >> 12) | ((pid & 0x00000300) >> 6) | (pid & 3)) % 28


def extra_ok(species: int, pid: int, form: int | None) -> bool:
    if species == 201 and unown_form(pid) != form:
        return False
    evo = pid % 10
    if species in (266, 267):
        return evo <= 4
    if species in (268, 269):
        return evo > 4
    return True


def section_checksum(sec: bytes) -> int:
    total = 0
    for i in range(0, 0xF80, 4):
        total = (total + struct.unpack_from("<I", sec, i)[0]) & MASK
    return ((total >> 16) + (total & 0xFFFF)) & 0xFFFF


def load_sections(data: bytes, base: int) -> dict[int, bytearray]:
    secs = {}
    for i in range(14):
        off = base + i * 0x1000
        sec = bytearray(data[off:off + 0x1000])
        sid = struct.unpack_from("<H", sec, 0xFF4)[0]
        secs[sid] = sec
    return secs


def active_base(data: bytes) -> int:
    idx0 = struct.unpack_from("<I", data, 0xFFC)[0]
    idx1 = struct.unpack_from("<I", data, 0xE000 + 0xFFC)[0]
    return 0 if idx0 >= idx1 else 0xE000


def decrypt(raw: bytes):
    pid, otid = struct.unpack_from("<II", raw, 0)
    key = pid ^ otid
    sub = bytearray(raw[32:80])
    for i in range(0, 48, 4):
        struct.pack_into("<I", sub, i, struct.unpack_from("<I", sub, i)[0] ^ key)
    csum = sum(struct.unpack_from("<H", sub, i)[0] for i in range(0, 48, 2)) & 0xFFFF
    if csum != struct.unpack_from("<H", raw, 0x1C)[0]:
        return None
    order = ORDER[pid % 24]
    blocks = {order[i]: bytearray(sub[i * 12:(i + 1) * 12]) for i in range(4)}
    return pid, otid, blocks


def pack_core(raw: bytearray, pid: int, tid: int, sid: int, ot: bytes, blocks: dict, language: int = 2) -> None:
    order = ORDER[pid % 24]
    plain = b"".join(blocks[c] for c in order)
    csum = sum(struct.unpack_from("<H", plain, i)[0] for i in range(0, 48, 2)) & 0xFFFF
    key = pid ^ (tid | (sid << 16))
    enc = bytearray(plain)
    for i in range(0, 48, 4):
        struct.pack_into("<I", enc, i, struct.unpack_from("<I", enc, i)[0] ^ key)
    struct.pack_into("<I", raw, 0, pid)
    struct.pack_into("<H", raw, 4, tid)
    struct.pack_into("<H", raw, 6, sid)
    raw[20:27] = ot
    raw[0x12] = language & 0xFF
    struct.pack_into("<H", raw, 0x1C, csum)
    raw[32:80] = enc


def write_ivs(misc: bytearray, ivs, egg: int, ability: int) -> None:
    hp, atk, def_, spe, spa, spd = ivs
    iv32 = (
        hp | (atk << 5) | (def_ << 10) | (spe << 15) | (spa << 20) | (spd << 25)
        | ((egg & 1) << 30) | ((ability & 1) << 31)
    )
    struct.pack_into("<I", misc, 4, iv32)


def exp_for(level: int, rate: int) -> int:
    n = level
    if rate == 0:
        return n ** 3
    if rate == 4:
        return 4 * n ** 3 // 5
    if rate == 5:
        return 5 * n ** 3 // 4
    if rate == 3:
        return (6 * n ** 3 // 5) - 15 * n * n + 100 * n - 140
    if rate == 1:
        if n < 50:
            return n ** 3 * (100 - n) // 50
        if n < 68:
            return n ** 3 * (150 - n) // 100
        if n < 98:
            return n ** 3 * ((1911 - 10 * n) // 3) // 500
        return n ** 3 * (160 - n) // 100
    if n < 15:
        return n ** 3 * (((n + 1) // 3) + 24) // 50
    if n < 36:
        return n ** 3 * (n + 14) // 50
    return n ** 3 * ((n // 2) + 32) // 50


def nature_mod(nature: int, stat: str) -> int:
    inc = [
        None, "atk", "atk", "atk", "atk", "def", None, "def", "def", "def",
        "spe", "spe", None, "spe", "spe", "spa", "spa", "spa", None, "spa",
        "spd", "spd", "spd", "spd", None,
    ][nature]
    dec = [
        None, "def", "spe", "spa", "spd", "atk", None, "spe", "spa", "spd",
        "atk", "def", None, "spa", "spd", "atk", "def", "spe", None, "spd",
        "atk", "def", "spe", "spa", None,
    ][nature]
    if stat == inc:
        return 110
    if stat == dec:
        return 90
    return 100


def calc_stats(personal: bytes, species: int, level: int, ivs, evs, nature: int):
    base = personal[species * 0x1C:species * 0x1C + 6]
    names = ["hp", "atk", "def", "spe", "spa", "spd"]
    out = []
    for i, name in enumerate(names):
        if species == 292 and name == "hp":
            out.append(1)
            continue
        if name == "hp":
            out.append(((2 * base[i] + ivs[i] + evs[i] // 4) * level) // 100 + level + 10)
        else:
            raw = ((2 * base[i] + ivs[i] + evs[i] // 4) * level) // 100 + 5
            out.append((raw * nature_mod(nature, name)) // 100)
    return out


def apply_party_stats(raw: bytearray, personal: bytes, species: int, level: int, ivs, evs, nature: int) -> None:
    hp, atk, def_, spe, spa, spd = calc_stats(personal, species, level, ivs, evs, nature)
    raw[0x54] = level & 0xFF
    struct.pack_into("<H", raw, 0x56, hp)
    struct.pack_into("<H", raw, 0x58, hp)
    struct.pack_into("<H", raw, 0x5A, atk)
    struct.pack_into("<H", raw, 0x5C, def_)
    struct.pack_into("<H", raw, 0x5E, spe)
    struct.pack_into("<H", raw, 0x60, spa)
    struct.pack_into("<H", raw, 0x62, spd)


def find_method1(nature, ability, ratio, gender, species, form, seed0, limit, used):
    """Method 1: two upper-half PID rolls, then two upper-15 IV rolls."""
    seed = seed0 & MASK
    for _ in range(limit):
        s1, low = next16(seed)
        if (low & 1) == ability and gender_ok(ratio, gender, low):
            s2, high = next16(s1)
            pid = (high << 16) | low
            if pid not in used and pid % 25 == nature and extra_ok(species, pid, form):
                _s3, iv1 = next15(s2)
                _s4, iv2 = next15(_s3)
                return pid, ivs_from_calls(iv1, iv2)
        seed = s1
    return None


def find_unown(form, nature, ability, seed0, limit, used):
    """Tanoby Unown stores the two PID calls in the opposite order from Method 1."""
    seed = seed0 & MASK
    for _ in range(limit):
        s1, high = next16(seed)
        if (high & 1) == (ability & 1):
            s2, low = next16(s1)
            pid = (high << 16) | low
            if (
                pid not in used
                and (pid & 0xFFFF) > 0xFF
                and pid % 25 == nature
                and unown_form(pid) == form
            ):
                s3, iv1 = next15(s2)
                _s4, iv2 = next15(s3)
                ivs = ivs_from_calls(iv1, iv2)
                # PKHeX prefers Method 1 when both patterns fit, then rejects Tanoby.
                if method1_matches(pid, ivs):
                    seed = s1
                    continue
                return pid, ivs
        seed = s1
    return None


def unown_method_matches(pid: int, ivs) -> bool:
    high = (pid >> 16) & 0xFFFF
    low = pid & 0xFFFF
    for origin in get_seeds(high << 16, low << 16):
        seed, got_high = next16(origin)
        seed, got_low = next16(seed)
        if got_high != high or got_low != low:
            continue
        seed, iv1 = next15(seed)
        _seed, iv2 = next15(seed)
        if ivs_from_calls(iv1, iv2) == tuple(ivs):
            return True
    return False


# 15-bit IV reversal. Same lattice as PKHeX LCRNGReversal.GetSeedsIVs.
_LAG0 = 0x67D3
_LAG1 = 0xC907
_IV_LOWER = 0x3443
_IV_UPPER = 0xC34E


def _iv_chunks(ivs) -> tuple[int, int]:
    hp, atk, def_, spe, spa, spd = ivs
    first = (hp | (atk << 5) | (def_ << 10)) << 16
    second = (spe | (spa << 5) | (spd << 10)) << 16
    return first & MASK, second & MASK


def iv_seeds(ivs) -> list[int]:
    """Seeds that produce these IVs as two consecutive 15-bit LCRNG calls."""
    first, second = _iv_chunks(ivs)
    tmp = ((((second - MUL * first) & MASK) >> 16) * _LAG1) & MASK
    lo = (((((tmp + _IV_LOWER) & MASK) >> 15) * _LAG0) & MASK)
    mi = (lo + _LAG0) & MASK
    up = (((((tmp + _IV_UPPER) & MASK) >> 15) * _LAG0) & MASK)
    found: list[int] = []

    def add(low: int) -> None:
        low %= _LAG1
        while low < 0x10000:
            seed = first | low
            nxt = advance(seed)
            if (nxt & 0x7FFF0000) == (second & 0x7FFF0000):
                origin = _prev(seed)
                found.append(origin)
                found.append(origin ^ 0x80000000)
            low += _LAG1

    add(lo)
    add(mi)
    if mi != up:
        add(up)
    return found


def bacd_match(pid: int, ivs, tid: int, sid: int) -> bool:
    """True when PKHeX would classify this PID as a BACD mystery gift (so an egg fails)."""
    idxor = (tid ^ sid) & 0xFFFF
    for origin in iv_seeds(ivs):
        state = origin
        for _ in range(3):
            B = state
            A = _prev(B)
            low = (B >> 16) & 0xFFFF
            natural = (A & 0xFFFF0000) | low
            if natural == pid:
                return True
            shiny_now = (idxor ^ (natural >> 16) ^ (natural & 0xFFFF)) < 8
            if not shiny_now:
                X = _prev(A)
                forced = ((X & 0xFFFF0000) | (idxor ^ (X >> 16))) & 0xFFFFFFF8
                forced |= low & 7
                if forced == pid:
                    return True
            else:
                rnd = (A >> 16) & 0xFFFF
                if rnd >= 8 and ((((rnd ^ idxor ^ low) & 0xFFFF) << 16) | low) == pid:
                    return True
                if ((natural + 8) & 0xFFFFFFF8) == pid:
                    return True
            state = advance(state)
    return False


def uncorrelate_ivs(ivs):
    """Shift one IV until the spread is not a Method 1/2/4 or BACD pair."""
    ivs = list(ivs)
    if not iv_seeds(ivs):
        return tuple(ivs)
    for stat in range(6):
        original = ivs[stat]
        for value in range(32):
            if value == original:
                continue
            ivs[stat] = value
            if not iv_seeds(ivs):
                return tuple(ivs)
        ivs[stat] = original
    return tuple(ivs)


def find_egg_pid(nature, ability, ratio, gender, species, form, used, ivs):
    # Low half must be above 0xFF. 0 is impossible outside Emerald, and 1..255
    # is the Gen 5 mystery-gift shiny PID pattern PKHeX checks first.
    for low in range(0x100, 65536):
        if (low & 1) != ability or not gender_ok(ratio, gender, low):
            continue
        for hi in range(4096):
            pid = (hi << 16) | low
            if pid in used or pid % 25 != nature or not extra_ok(species, pid, form):
                continue
            if method1_matches(pid, ivs):
                continue
            return pid
    return None


# PokéFinder / PKHeX LCRNG reversal (Admiral-Fish PokeRNG, PKHeX LCRNGReversal).
# GetSeeds(first << 16, second << 16) recovers the seed before two consecutive upper-16 outputs.
RMULT = 0xEEB9EB65
RADD = 0x0A3561A1
RLAG0 = 0x7ED7
RLAG1 = 0xD33
RLOWER = 0x50F5A0B
RUPPER = 0x50F40B4


def _prev(seed: int) -> int:
    return (seed * RMULT + RADD) & MASK


def get_seeds(first: int, second: int) -> list[int]:
    """Origin seeds whose next two upper-16 outputs are first, then second."""
    first &= MASK
    second &= MASK
    diff = (second * RMULT - first) & MASK
    tmp = (((diff >> 16) * RLAG0) & MASK)
    lo = ((tmp + RLOWER) & MASK) >> 16
    up = ((tmp + RUPPER) & MASK) >> 16
    if lo != up:
        return []
    out = []
    low = (lo * RLAG1) % RLAG0
    while low < 0x10000:
        seed = _prev(second | low)
        if (seed & 0xFFFF0000) == (first & 0xFFFF0000):
            out.append(_prev(seed))
        low += RLAG0
    return out


def rs_ids_ok(tid: int, sid: int) -> bool:
    """Ruby/Sapphire naming screen: secret ID, then trainer ID. PokéFinder generateRS."""
    return bool(get_seeds(sid << 16, tid << 16))


def frlge_ids_ok(tid: int, sid: int, limit: int = 200_000) -> bool:
    """FRLG/Emerald: the initial seed is the trainer ID. PokéFinder generateFRLGE."""
    seed = tid & 0xFFFF
    for _ in range(limit):
        seed, rolled = next16(seed)
        if rolled == sid:
            return True
    return False


def method1_matches(pid: int, ivs) -> bool:
    """True when this PID and these IVs are four consecutive upper-half rolls."""
    high = (pid >> 16) & 0xFFFF
    low = pid & 0xFFFF
    for origin in get_seeds(low << 16, high << 16):
        seed, got_low = next16(origin)
        seed, got_high = next16(seed)
        if got_low != low or got_high != high:
            continue
        seed, iv1 = next15(seed)
        _seed, iv2 = next15(seed)
        if ivs_from_calls(iv1, iv2) == tuple(ivs):
            return True
    return False


def method1_roamer_matches(pid: int, ivs) -> bool:
    """FRLG/RS roamer: Method 1 PID, then one call kept as 8 bits. Def/Spe/SpA/SpD are 0."""
    hp, atk, def_, spe, spa, spd = ivs
    if def_ or spe or spa or spd or atk > 7:
        return False
    high = (pid >> 16) & 0xFFFF
    low = pid & 0xFFFF
    expect = (hp | (atk << 5) | (def_ << 10)) & 0xFF
    for origin in get_seeds(low << 16, high << 16):
        seed = origin
        for _ in range(3):
            seed = advance(seed)
        if ((seed >> 16) & 0xFF) == expect:
            return True
    return False


def _shiny_xor(pid: int) -> int:
    return ((pid >> 16) ^ (pid & 0xFFFF)) & 0xFFFF


def legal_shiny_ids(version: int, pid: int, rng: random.Random, used: set[tuple[int, int]]) -> tuple[int, int] | None:
    """Trainer ID and secret ID that PokéFinder can generate and that make this PID shiny."""
    base = _shiny_xor(pid)
    # Ruby and Sapphire require the pair itself to be two RNG outputs (secret ID, then trainer ID).
    if version in (1, 2):
        for _ in range(400_000):
            seed = rng.randrange(MASK + 1)
            seed, sid = next16(seed)
            _seed, tid = next16(seed)
            if tid == 0 or sid == 0 or tid == sid:
                continue
            if (base ^ tid ^ sid) >= 8:
                continue
            pair = (tid, sid)
            if pair in used or not rs_ids_ok(tid, sid):
                continue
            used.add(pair)
            return pair
        return None
    # Emerald, FireRed, LeafGreen: seed = trainer ID, secret ID is a later output.
    for _ in range(64):
        tid = rng.randrange(1, 65535)
        seed = tid
        for _frame in range(300_000):
            seed, sid = next16(seed)
            if sid == 0 or sid == tid:
                continue
            if (base ^ tid ^ sid) >= 8:
                continue
            pair = (tid, sid)
            if pair in used:
                continue
            used.add(pair)
            return pair
    return None


def find_roamer(nature, ability, ratio, gender, seed0, limit, used):
    """Method 1 PID, then the FRLG roamer IV glitch (low 8 bits only)."""
    seed = seed0 & MASK
    for _ in range(limit):
        s1, low = next16(seed)
        if (low & 1) == ability and gender_ok(ratio, gender, low):
            s2, high = next16(s1)
            pid = (high << 16) | low
            if pid not in used and pid % 25 == nature and (pid & 0xFFFF) != 0:
                _s3, iv_full = next16(s2)
                iv1 = iv_full & 0xFF
                ivs = (iv1 & 31, (iv1 >> 5) & 31, 0, 0, 0, 0)
                return pid, ivs
        seed = s1
    return None


def roll_event(species: int, template, want_shiny: bool):
    ot, tid, sid, version, level, moves, policy, fateful, gender = template
    origin_limit = 0x10000
    for origin in range(origin_limit):
        seed = origin
        seed, a16 = next16(seed)
        seed, b16 = next16(seed)
        pid = (a16 << 16) | b16
        if policy == "never" and shiny(pid, tid, sid):
            pid = (pid + 8) & 0xFFFFFFF8
        if policy == "random" and want_shiny and not shiny(pid, tid, sid):
            continue
        if policy == "never" and shiny(pid, tid, sid):
            continue
        seed, iv1 = next15(seed)
        seed, iv2 = next15(seed)
        seed, roll = next16(seed)
        if gender == "s7":
            ot_gender = ((roll >> 7) & 1) ^ 1
        elif gender == "f":
            ot_gender = 1
        else:
            ot_gender = 0
        return {
            "pid": pid,
            "tid": tid,
            "sid": sid,
            "ot": ot,
            "version": version,
            "level": level,
            "moves": moves,
            "ivs": ivs_from_calls(iv1, iv2),
            "fateful": fateful,
            "ot_gender": ot_gender,
            "shiny": shiny(pid, tid, sid),
        }
    return None


def detect_frlg(secs) -> bool:
    def valid_count(off_count, off_party) -> int:
        n = struct.unpack_from("<I", secs[1], off_count)[0]
        if n > 6:
            return -1
        good = 0
        for i in range(n):
            raw = secs[1][off_party + i * 100:off_party + (i + 1) * 100]
            if decrypt(raw):
                good += 1
        return good
    return valid_count(0x34, 0x38) >= valid_count(0x234, 0x238)


def blank_blocks():
    return {k: bytearray(12) for k in "GAEM"}


def rewrite(sav_path: Path, ot_name: str, tid: int) -> None:
    personal_path = Path(__file__).with_name("personal_g3.bin")
    if not personal_path.exists():
        sys.exit(f"missing {personal_path.name} next to this script")
    personal = personal_path.read_bytes()
    ot_bytes = encode_name(ot_name, 7)
    data = bytearray(sav_path.read_bytes())
    if len(data) != 0x20000:
        sys.exit(f"{sav_path} is {len(data)} bytes; a Gen 3 save is 128 KiB")
    base = active_base(data)
    secs = load_sections(data, base)
    frlg = detect_frlg(secs)
    party_count_at, party_at = (0x34, 0x38) if frlg else (0x234, 0x238)
    pc = bytearray()
    for sid in range(5, 14):
        pc += secs[sid][:0xF80]

    backup = sav_path.with_name(sav_path.stem + " - backup before gba_legal_shiny.sav")
    if not backup.exists():
        shutil.copy2(sav_path, backup)

    used: set[int] = set()
    stats = {"method": 0, "egg": 0, "cxd_egg": 0, "event": 0, "skip": 0, "fail": 0}
    notes: list[str] = []

    def handle(raw: bytearray, where: str, party_level: int | None):
        parsed = decrypt(raw)
        if parsed is None:
            return
        pid, _otid, blocks = parsed
        raw_species = struct.unpack_from("<H", blocks["G"], 0)[0]
        species = national_species(raw_species)
        if not (1 <= species <= 386):
            stats["skip"] += 1
            return
        iv32 = struct.unpack_from("<I", blocks["M"], 4)[0]
        egg_bit = (iv32 >> 30) & 1
        ability = (iv32 >> 31) & 1
        rib = struct.unpack_from("<I", blocks["M"], 8)[0]
        fateful = (rib >> 31) & 1
        origins = struct.unpack_from("<H", blocks["M"], 2)[0]
        met_level = origins & 0x7F
        version = (origins >> 7) & 0xF
        met_loc = blocks["M"][1]
        if version != 15 and (fateful or pid in TRADE_PIDS or met_loc == 255):
            stats["skip"] += 1
            notes.append(f"{where} species {species}: left as trade/event")
            return
        ratio = personal[species * 0x1C + 0x10]
        egg1 = personal[species * 0x1C + 0x14]
        egg2 = personal[species * 0x1C + 0x15]
        nature = pid % 25
        gender = gender_of(ratio, pid)
        # The in-game ability is the bit stored with the IVs. Keep that bit.
        form = unown_form(pid) if species == 201 else None
        breedable = species in BABIES or (egg1 != UNDiscovered and egg2 != UNDiscovered)
        # Colosseum / XD is version 15, including ones with the fateful bit set.
        # Handle those before the "leave events alone" skip.
        if version == 15 and not breedable:
            template = EVENTS.get(species)
            if template is None:
                stats["skip"] += 1
                notes.append(f"{where} species {species}: Colosseum legendary with no English event")
                return
            rolled = roll_event(species, template, want_shiny=True)
            if rolled is None:
                stats["fail"] += 1
                notes.append(f"{where} species {species}: event PID search failed")
                return
            write_event(raw, personal, species, rolled, party_level)
            stats["event"] += 1
            tag = "shiny" if rolled["shiny"] else "shiny-locked"
            notes.append(f"{where} species {species}: event {rolled['ot']} ({tag})")
            return

        ivs = (
            iv32 & 31, (iv32 >> 5) & 31, (iv32 >> 10) & 31,
            (iv32 >> 15) & 31, (iv32 >> 20) & 31, (iv32 >> 25) & 31,
        )
        make_egg = version == 15 and breedable
        if make_egg or met_level == 0 or egg_bit:
            new_pid = find_egg_pid(nature, ability, ratio, gender, species, form, used, ivs)
            if new_pid is None:
                stats["fail"] += 1
                notes.append(f"{where} species {species}: no egg PID")
                return
            kind = "cxd_egg" if make_egg else "egg"
        else:
            seed0 = (pid * 0x9E3779B1 + species * 0x85EBCA77) & MASK
            if species == 201:
                found = find_unown(form or 0, nature, ability, seed0, 400_000, used)
            else:
                found = find_method1(nature, ability, ratio, gender, species, form, seed0, 400_000, used)
            if found is None:
                stats["fail"] += 1
                notes.append(f"{where} species {species}: no Method 1 PID")
                return
            new_pid, ivs = found
            kind = "method"

        used.add(new_pid)
        if make_egg:
            if species <= 151:
                version, met_loc = 5, HATCH_FRLG
            else:
                version, met_loc = 3, HATCH_RSE
            met_level = 0
            egg_bit = 0
            blocks["M"][0] = 0  # pokerus
            blocks["M"][1] = met_loc
            # Poke Ball, male OT, chosen version, met level 0.
            origins = (4 << 11) | (version << 7) | 0
            struct.pack_into("<H", blocks["M"], 2, origins)
            struct.pack_into("<I", blocks["M"], 8, 0)
            blocks["G"][8 + 1] = 120  # friendship sits at growth+9? see below
        else:
            origins = (origins & ~0x8000)
            struct.pack_into("<H", blocks["M"], 2, origins)
        # Growth layout: species, item, exp, pp-ups, friendship.
        if make_egg:
            blocks["G"][9] = 120
        id_version = version if version in (1, 2, 3, 4, 5) else (5 if frlg else 3)
        pair = legal_shiny_ids(id_version, new_pid, random.Random(new_pid ^ species), set())
        if pair is None:
            stats["fail"] += 1
            notes.append(f"{where} species {species}: no legal trainer ID")
            return
        tid, sid = pair
        write_ivs(blocks["M"], ivs, egg_bit, new_pid & 1)
        pack_core(raw, new_pid, tid, sid, ot_bytes, blocks)
        if party_level is not None:
            evs = list(blocks["E"][:6])
            apply_party_stats(raw, personal, species, party_level, ivs, evs, nature)
        stats[kind] += 1

    def write_event(raw, personal, species, rolled, party_level):
        blocks = blank_blocks()
        struct.pack_into("<H", blocks["G"], 0, species)
        struct.pack_into("<I", blocks["G"], 4, exp_for(rolled["level"], personal[species * 0x1C + 0x13]))
        blocks["G"][9] = personal[species * 0x1C + 0x12]
        moves = list(rolled["moves"][:4])
        while len(moves) < 4:
            moves.append(0)
        struct.pack_into("<4H", blocks["A"], 0, *moves)
        for i, mv in enumerate(moves):
            blocks["A"][8 + i] = 5 if mv else 0
        blocks["M"][1] = 255
        origins = (4 << 11) | (rolled["version"] << 7) | rolled["level"]
        if rolled["ot_gender"]:
            origins |= 0x8000
        struct.pack_into("<H", blocks["M"], 2, origins)
        write_ivs(blocks["M"], rolled["ivs"], 0, rolled["pid"] & 1)
        rib = 0x80000000 if rolled["fateful"] else 0
        struct.pack_into("<I", blocks["M"], 8, rib)
        pack_core(raw, rolled["pid"], rolled["tid"], rolled["sid"], encode_name(rolled["ot"], 7), blocks)
        if party_level is not None:
            apply_party_stats(raw, personal, species, rolled["level"], rolled["ivs"], [0] * 6, rolled["pid"] % 25)

    nparty = struct.unpack_from("<I", secs[1], party_count_at)[0]
    if nparty > 6:
        sys.exit(f"party count {nparty} is not a Gen 3 save")
    for i in range(nparty):
        off = party_at + i * 100
        raw = secs[1][off:off + 100]
        level = raw[0x54]
        handle(raw, f"party{i}", level)
        secs[1][off:off + 100] = raw
    for i in range(420):
        off = 4 + i * 80
        raw = pc[off:off + 80]
        handle(raw, f"box{i // 30}.{i % 30}", None)
        pc[off:off + 80] = raw

    pos = 0
    for sid in range(5, 14):
        secs[sid][:0xF80] = pc[pos:pos + 0xF80]
        pos += 0xF80
        struct.pack_into("<H", secs[sid], 0xFF6, section_checksum(secs[sid]))
    struct.pack_into("<H", secs[1], 0xFF6, section_checksum(secs[1]))
    for i in range(14):
        off = base + i * 0x1000
        sid = struct.unpack_from("<H", data, off + 0xFF4)[0]
        data[off:off + 0x1000] = secs[sid]
    sav_path.write_bytes(data)
    game = "FRLG" if frlg else "RSE"
    print(f"{sav_path.name} ({game}): {stats}")
    print(f"OT {ot_name}  ID {tid}  secret ID per Pokemon")
    print(f"backup {backup.name}")
    for line in notes:
        print(" ", line)


# FRLG stationary Moltres. The 10 ANIV gift is shiny-locked; this one is not.
MOLTRES_LOC = 175
MOLTRES_LEVEL = 50
MOLTRES_MOVES = (52, 83, 53, 17)  # Ember, Fire Spin, Flamethrower, Wing Attack
_NAME_A = "BCDFGHJKLMNPRSTVW"
_NAME_B = "AEIOU"


# Pieces the Nintendo Switch word filter flags inside a short trainer name.
_BLOCKED_NAME = (
    "ASS", "ANAL", "COCK", "CUM", "DAMN", "DICK", "FAG", "FAP", "FUC", "FUK",
    "HELL", "JEW", "KILL", "NAZI", "NIG", "PORN", "RAPE", "SEX", "SHIT", "TIT",
    "VAG", "XXX",
)


def name_blocked(name: str) -> bool:
    folded = "".join(ch for ch in name.upper() if "A" <= ch <= "Z")
    return any(piece in folded for piece in _BLOCKED_NAME)


def _random_name(rng: random.Random, used: set[str]) -> str:
    while True:
        parts = []
        for i in range(rng.randrange(4, 8)):
            parts.append(rng.choice(_NAME_A if i % 2 == 0 else _NAME_B))
        name = "".join(parts)
        if name not in used and not name_blocked(name):
            used.add(name)
            return name


def _sid_for_shiny(pid: int, tid: int, rng: random.Random) -> int:
    return ((pid >> 16) ^ (pid & 0xFFFF) ^ tid ^ rng.randrange(8)) & 0xFFFF


def _is_event(blocks, pid: int) -> bool:
    rib = struct.unpack_from("<I", blocks["M"], 8)[0]
    return blocks["M"][1] == 255 or ((rib >> 31) & 1) == 1 or pid in TRADE_PIDS


def _make_shiny_moltres(raw, personal, rng, names, pids, frlg: bool):
    """Stationary Mt. Ember Moltres, Method 1, shiny under a fresh trainer."""
    ratio = personal[146 * 0x1C + 0x10]
    nature = rng.randrange(25)
    seed0 = rng.randrange(MASK)
    found = None
    for _ in range(8):
        found = find_method1(nature, 0, ratio, gender_of(ratio, 0), 146, None, seed0, 400_000, pids)
        if found:
            break
        seed0 = rng.randrange(MASK)
    if found is None:
        return False
    pid, ivs = found
    pids.add(pid)
    version = 5 if frlg else 4
    pair = legal_shiny_ids(version, pid, rng, set())
    if pair is None:
        return False
    tid, sid = pair
    ot = encode_name(_random_name(rng, names), 7)
    blocks = blank_blocks()
    struct.pack_into("<H", blocks["G"], 0, 146)
    struct.pack_into("<I", blocks["G"], 4, exp_for(MOLTRES_LEVEL, personal[146 * 0x1C + 0x13]))
    blocks["G"][9] = personal[146 * 0x1C + 0x12]
    struct.pack_into("<4H", blocks["A"], 0, *MOLTRES_MOVES)
    for i in range(4):
        blocks["A"][8 + i] = 15
    blocks["M"][1] = MOLTRES_LOC
    version = 5 if frlg else 4
    origins = (4 << 11) | (version << 7) | MOLTRES_LEVEL
    if rng.randrange(2):
        origins |= 0x8000
    struct.pack_into("<H", blocks["M"], 2, origins)
    write_ivs(blocks["M"], ivs, 0, pid & 1)
    struct.pack_into("<I", blocks["M"], 8, 0)
    pack_core(raw, pid, tid, sid, ot, blocks)
    return True


# Legal shiny catches. Roamers use the 8-bit IV glitch. Emerald statics are Method 1.
# version, met location, met level, fateful, roamer
SHINY_CATCH = {
    144: (5, 139, 50, False, False),  # Articuno, Seafoam Islands
    145: (5, 142, 50, False, False),  # Zapdos, Power Plant
    146: (5, 175, 50, False, False),  # Moltres, Mt. Ember
    150: (5, 141, 70, False, False),  # Mewtwo, Cerulean Cave
    243: (5, 101, 50, False, True),   # Raikou
    244: (5, 101, 50, False, True),   # Entei
    245: (5, 101, 50, False, True),   # Suicune
    249: (5, 174, 70, True, False),   # Lugia, Navel Rock
    250: (5, 174, 70, True, False),   # Ho-Oh, Navel Rock
    377: (3, 82, 40, False, False),   # Regirock
    378: (3, 81, 40, False, False),   # Regice
    379: (3, 83, 40, False, False),   # Registeel
    380: (3, 73, 50, True, False),    # Latias, Southern Island
    381: (3, 73, 50, True, False),    # Latios, Southern Island
    382: (3, 203, 70, False, False),  # Kyogre, Marine Cave
    383: (3, 205, 70, False, False),  # Groudon, Terra Cave
    384: (3, 85, 70, False, False),    # Rayquaza, Sky Pillar
    386: (5, 187, 30, True, False),   # Deoxys, Birth Island (LeafGreen)
}


def randomize_trainers(sav_path: Path, seed: int | None) -> None:
    """Unique trainer name, trainer ID, and secret ID, using PokéFinder's Gen 3 ID RNG.

    Ruby/Sapphire IDs are two consecutive outputs. Emerald and FRLG start from the
    trainer ID as the seed. Legendaries that were shiny-locked events are rebuilt
    as the in-game catch that is allowed to be shiny.
    """
    personal = Path(__file__).with_name("personal_g3.bin").read_bytes()
    rng = random.Random(seed)
    data = bytearray(sav_path.read_bytes())
    if len(data) != 0x20000:
        sys.exit(f"{sav_path} is {len(data)} bytes; a Gen 3 save is 128 KiB")
    base = active_base(data)
    secs = load_sections(data, base)
    frlg = detect_frlg(secs)
    party_count_at, party_at = (0x34, 0x38) if frlg else (0x234, 0x238)
    pc = bytearray()
    for sid in range(5, 14):
        pc += secs[sid][:0xF80]
    backup = sav_path.with_name(sav_path.stem + " - backup before random trainers.sav")
    if not backup.exists():
        shutil.copy2(sav_path, backup)

    names: set[str] = set()
    pids: set[int] = set()
    pairs: set[tuple[int, int]] = set()
    changed = rebuilt = skipped = 0

    def finish(raw, blocks, pid, tid, sid, ivs, nature, party_level, species, level_floor, language: int = 2):
        ot = encode_name(_random_name(rng, names), 7)
        pids.add(pid)
        write_ivs(blocks["M"], ivs, 0, pid & 1)
        need = exp_for(level_floor, personal[species * 0x1C + 0x13])
        have = struct.unpack_from("<I", blocks["G"], 4)[0]
        if have < need:
            struct.pack_into("<I", blocks["G"], 4, need)
        pack_core(raw, pid, tid, sid, ot, blocks, language)
        if party_level is not None:
            shown = max(party_level, level_floor)
            evs = list(blocks["E"][:6])
            apply_party_stats(raw, personal, species, shown, ivs, evs, nature)

    def one(raw: bytearray, party_level: int | None):
        nonlocal changed, rebuilt, skipped
        parsed = decrypt(raw)
        if parsed is None:
            return
        pid, otid, blocks = parsed
        raw_species = struct.unpack_from("<H", blocks["G"], 0)[0]
        species = national_species(raw_species)
        if not (1 <= species <= 386):
            return
        if pid in TRADE_PIDS:
            pids.add(pid)
            skipped += 1
            return
        iv32 = struct.unpack_from("<I", blocks["M"], 4)[0]
        ability = (iv32 >> 31) & 1
        origins = struct.unpack_from("<H", blocks["M"], 2)[0]
        met_level = origins & 0x7F
        version = (origins >> 7) & 0xF
        met_loc = blocks["M"][1]
        rib = struct.unpack_from("<I", blocks["M"], 8)[0]
        fateful = (rib >> 31) & 1
        ratio = personal[species * 0x1C + 0x10]
        nature = pid % 25
        gender = gender_of(ratio, pid)
        form = unown_form(pid) if species == 201 else None
        ivs = (
            iv32 & 31, (iv32 >> 5) & 31, (iv32 >> 10) & 31,
            (iv32 >> 15) & 31, (iv32 >> 20) & 31, (iv32 >> 25) & 31,
        )

        if species in SHINY_CATCH:
            version, loc, level, fate, roamer = SHINY_CATCH[species]
            found = None
            for _try in range(8):
                seed0 = rng.randrange(MASK + 1)
                if roamer:
                    found = find_roamer(nature, ability, ratio, gender, seed0, 400_000, pids)
                else:
                    found = find_method1(nature, ability, ratio, gender, species, form, seed0, 400_000, pids)
                if found:
                    break
            if found is None:
                skipped += 1
                return
            new_pid, ivs = found
            pair = legal_shiny_ids(version, new_pid, rng, pairs)
            if pair is None:
                skipped += 1
                return
            tid, sid = pair
            blocks["M"][1] = loc
            ot_gender = 0x8000 if rng.randrange(2) else 0
            struct.pack_into("<H", blocks["M"], 2, (4 << 11) | (version << 7) | level | ot_gender)
            struct.pack_into("<I", blocks["M"], 8, 0x80000000 if fate else 0)
            finish(raw, blocks, new_pid, tid, sid, ivs, new_pid % 25, party_level, species, level)
            rebuilt += 1
            return

        # Every Mew becomes a Japanese Faraway Island shiny. Event Mew cannot be shiny.
        if species == 151:
            found = None
            for _try in range(8):
                found = find_method1(nature, ability, ratio, gender, 151, None, rng.randrange(MASK + 1), 400_000, pids)
                if found and not bacd_match(found[0], found[1], 1, 1):
                    break
                found = None
            if found is None:
                skipped += 1
                return
            new_pid, ivs = found
            pair = legal_shiny_ids(3, new_pid, rng, pairs)
            if pair is None or bacd_match(new_pid, ivs, pair[0], pair[1]):
                skipped += 1
                return
            tid, sid = pair
            blocks["M"][1] = 201
            ot_gender = 0x8000 if rng.randrange(2) else 0
            struct.pack_into("<H", blocks["M"], 2, (4 << 11) | (3 << 7) | 30 | ot_gender)
            struct.pack_into("<I", blocks["M"], 8, 0x80000000)
            raw[8:18] = bytes([0x46, 0x55, 0x35, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF])
            finish(raw, blocks, new_pid, tid, sid, ivs, new_pid % 25, party_level, species, 30, language=1)
            rebuilt += 1
            return
        # Celebi gifts stay as gifts. Every other event slot is rebuilt.
        if species == 251 and (fateful or met_loc == 255):
            pids.add(pid)
            skipped += 1
            return
        if version == 15 or fateful or met_loc == 255:
            version = 5 if species <= 151 else 3
            met_level = 0
            met_loc = HATCH_FRLG if version == 5 else HATCH_RSE
            blocks["M"][1] = met_loc
            struct.pack_into("<H", blocks["M"], 2, (4 << 11) | (version << 7))
            struct.pack_into("<I", blocks["M"], 8, 0)
            origins = struct.unpack_from("<H", blocks["M"], 2)[0]
            fateful = False

        egg = met_level == 0 or ((iv32 >> 30) & 1)
        if egg:
            keep = (
                pid not in pids
                and not method1_matches(pid, ivs)
                and (version == 3 or (pid & 0xFFFF) != 0)
            )
            new_pid = pid if keep else find_egg_pid(nature, ability, ratio, gender, species, form, pids, ivs)
            if new_pid is None:
                skipped += 1
                return
        else:
            if species == 201:
                keep_pid = unown_method_matches(pid, ivs) and pid not in pids
            else:
                keep_pid = method1_matches(pid, ivs) and pid not in pids
            if keep_pid:
                new_pid = pid
            else:
                found = None
                for _try in range(8):
                    if species == 201:
                        found = find_unown(form or 0, nature, ability, rng.randrange(MASK + 1), 400_000, pids)
                    else:
                        found = find_method1(nature, ability, ratio, gender, species, form, rng.randrange(MASK + 1), 400_000, pids)
                    if found:
                        break
                if found is None:
                    skipped += 1
                    return
                new_pid, ivs = found
        if version not in (1, 2, 3, 4, 5):
            version = 5 if frlg else 3
        pair = legal_shiny_ids(version, new_pid, rng, pairs)
        if pair is None:
            skipped += 1
            return
        tid, sid = pair
        ot_gender = 0x8000 if rng.randrange(2) else 0
        struct.pack_into("<H", blocks["M"], 2, (origins & 0x7FFF) | ot_gender)
        finish(raw, blocks, new_pid, tid, sid, ivs, new_pid % 25, party_level, species, met_level)
        changed += 1

    nparty = struct.unpack_from("<I", secs[1], party_count_at)[0]
    for i in range(nparty):
        off = party_at + i * 100
        raw = secs[1][off:off + 100]
        one(raw, raw[0x54])
        secs[1][off:off + 100] = raw
    for i in range(420):
        off = 4 + i * 80
        raw = pc[off:off + 80]
        one(raw, None)
        pc[off:off + 80] = raw

    pos = 0
    for sid in range(5, 14):
        secs[sid][:0xF80] = pc[pos:pos + 0xF80]
        pos += 0xF80
        struct.pack_into("<H", secs[sid], 0xFF6, section_checksum(secs[sid]))
    struct.pack_into("<H", secs[1], 0xFF6, section_checksum(secs[1]))
    for i in range(14):
        off = base + i * 0x1000
        sid = struct.unpack_from("<H", data, off + 0xFF4)[0]
        data[off:off + 0x1000] = secs[sid]
    sav_path.write_bytes(data)
    print(f"trainer IDs fixed {changed}, legendaries rebuilt {rebuilt}, left {skipped}")
    print(f"backup {backup.name}")


def _ot_text(raw: bytes) -> str:
    chars = []
    for value in raw[20:27]:
        if value == 0xFF:
            break
        if 0xBB <= value <= 0xD4:
            chars.append(chr(ord("A") + value - 0xBB))
        elif 0xD5 <= value <= 0xEE:
            chars.append(chr(ord("a") + value - 0xD5))
        elif value == 0:
            chars.append(" ")
        else:
            chars.append("?")
    return "".join(chars)


def _iv_tuple(blocks) -> tuple[int, int, int, int, int, int]:
    iv = struct.unpack_from("<I", blocks["M"], 4)[0]
    return (
        iv & 31, (iv >> 5) & 31, (iv >> 10) & 31,
        (iv >> 15) & 31, (iv >> 20) & 31, (iv >> 25) & 31,
    )


def _replace_move(blocks, old: int, new: int) -> bool:
    moves = list(struct.unpack_from("<4H", blocks["A"], 0))
    if old not in moves:
        return False
    moves = [new if move == old else move for move in moves]
    struct.pack_into("<4H", blocks["A"], 0, *moves)
    for index, move in enumerate(moves):
        if blocks["A"][8 + index] == 0 and move:
            blocks["A"][8 + index] = 10
    return True


def repair_reported(sav_path: Path, seed: int | None = None) -> None:
    """Fix the legality failures PKHeX reported on this save, without rerolling the rest."""
    personal = Path(__file__).with_name("personal_g3.bin").read_bytes()
    rng = random.Random(seed)
    data = bytearray(sav_path.read_bytes())
    base = active_base(data)
    secs = load_sections(data, base)
    frlg = detect_frlg(secs)
    party_count_at, party_at = (0x34, 0x38) if frlg else (0x234, 0x238)
    pc = bytearray()
    for sid in range(5, 14):
        pc += secs[sid][:0xF80]
    names: set[str] = set()
    pids: set[int] = set()
    pairs: set[tuple[int, int]] = set()

    def remember(raw: bytes) -> None:
        parsed = decrypt(raw)
        if parsed is None:
            return
        pid, otid, _blocks = parsed
        pids.add(pid)
        pairs.add((otid & 0xFFFF, otid >> 16))
        text = _ot_text(raw)
        if text and "?" not in text:
            names.add(text)

    nparty = struct.unpack_from("<I", secs[1], party_count_at)[0]
    party = []
    for i in range(min(int(nparty), 6)):
        raw = bytearray(secs[1][party_at + i * 100:party_at + i * 100 + 100])
        party.append(raw)
        remember(raw)
    boxes = []
    for i in range(420):
        raw = bytearray(pc[4 + i * 80:4 + i * 80 + 80])
        boxes.append(raw)
        remember(raw)

    def reroll(raw, blocks, species, version, egg, form, nature, ability, ratio, gender):
        if species == 201:
            found = None
            for _try in range(8):
                found = find_unown(form if form is not None else 0, nature, ability, rng.randrange(MASK + 1), 400_000, pids)
                if found:
                    break
            if found is None:
                return None
            new_pid, ivs = found
        elif egg:
            new_pid = find_egg_pid(nature, ability, ratio, gender, species, form, pids, _iv_tuple(blocks))
            if new_pid is None:
                return None
            ivs = _iv_tuple(blocks)
        else:
            found = None
            for _try in range(8):
                if species == 201:
                    found = find_unown(form or 0, nature, ability, rng.randrange(MASK + 1), 400_000, pids)
                else:
                    found = find_method1(nature, ability, ratio, gender, species, form, rng.randrange(MASK + 1), 400_000, pids)
                if found:
                    break
            if found is None:
                return None
            new_pid, ivs = found
        if version not in (1, 2, 3, 4, 5):
            version = 5 if frlg else 3
        pair = legal_shiny_ids(version, new_pid, rng, pairs)
        if pair is None:
            return None
        tid, sid = pair
        if egg and (bacd_match(new_pid, ivs, tid, sid) or (new_pid & 0xFFFF) <= 0xFF or method1_matches(new_pid, ivs)):
            return None
        pids.add(new_pid)
        return new_pid, ivs, tid, sid

    def fix(raw: bytearray, party_level: int | None) -> str | None:
        parsed = decrypt(raw)
        if parsed is None:
            return None
        pid, otid, blocks = parsed
        species = struct.unpack_from("<H", blocks["G"], 0)[0]
        if not (1 <= species <= 386):
            return None
        origins = struct.unpack_from("<H", blocks["M"], 2)[0]
        version = (origins >> 7) & 0xF
        met_level = origins & 0x7F
        met = blocks["M"][1]
        rib = struct.unpack_from("<I", blocks["M"], 8)[0]
        fateful = (rib >> 31) & 1
        ivs = _iv_tuple(blocks)
        ratio = personal[species * 0x1C + 0x10]
        nature = pid % 25
        ability = pid & 1
        gender = gender_of(ratio, pid)
        form = unown_form(pid) if species == 201 else None
        notes = []

        if species == 151 and not (met == 201 and version == 3 and raw[0x12] == 1 and fateful and method1_matches(pid, ivs)):
            rolled = reroll(raw, blocks, 151, 3, False, None, nature, ability, ratio, gender)
            if rolled is None:
                return "Mew could not be rebuilt"
            new_pid, ivs, tid, sid = rolled
            blocks["M"][1] = 201
            struct.pack_into("<H", blocks["M"], 2, (4 << 11) | (3 << 7) | 30)
            struct.pack_into("<I", blocks["M"], 8, 0x80000000)
            raw[8:18] = bytes([0x46, 0x55, 0x35, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF])
            write_ivs(blocks["M"], ivs, 0, new_pid & 1)
            need = exp_for(30, personal[151 * 0x1C + 0x13])
            if struct.unpack_from("<I", blocks["G"], 4)[0] < need:
                struct.pack_into("<I", blocks["G"], 4, need)
            ot = encode_name(_random_name(rng, names), 7)
            pack_core(raw, new_pid, tid, sid, ot, blocks, language=1)
            if party_level is not None:
                apply_party_stats(raw, personal, 151, max(party_level, 30), ivs, list(blocks["E"][:6]), new_pid % 25)
            return "Mew -> Faraway Island"

        ot_name = _ot_text(raw)
        if name_blocked(ot_name):
            version_id = version if version in (1, 2, 3, 4, 5) else 2
            pair = legal_shiny_ids(version_id, pid, rng, pairs)
            if pair is not None:
                tid, sid = pair
                ot = encode_name(_random_name(rng, names), 7)
                pack_core(raw, pid, tid, sid, ot, blocks, language=raw[0x12] or 2)
                notes.append(f"trainer {ot_name}")
                parsed = decrypt(raw)
                assert parsed is not None
                pid, _otid, blocks = parsed

        moves_changed = False
        if species in (155, 156, 157) and _replace_move(blocks, 307, 52):
            notes.append("Blast Burn")
            moves_changed = True
        if species in (102, 103) and _replace_move(blocks, 287, 73):
            _replace_move(blocks, 246, 78)
            notes.append("event moves")
            moves_changed = True
        if species in (120, 121) and _replace_move(blocks, 287, 55):
            notes.append("Refresh")
            moves_changed = True
        if moves_changed:
            tid, sid = otid & 0xFFFF, otid >> 16
            pack_core(raw, pid, tid, sid, bytes(raw[20:27]), blocks, language=raw[0x12] or 2)

        tiny = pid <= 0xFF or (pid & 0xFFFF) <= 0xFF
        bad_unown = species == 201 and not unown_method_matches(pid, ivs)
        if tiny or bad_unown:
            egg = met_level == 0
            rolled = reroll(raw, blocks, species, version, egg, form, nature, ability, ratio, gender)
            if rolled is None:
                notes.append("PID reroll failed")
            else:
                new_pid, ivs, tid, sid = rolled
                write_ivs(blocks["M"], ivs, 0, new_pid & 1)
                ot = raw[20:27]
                pack_core(raw, new_pid, tid, sid, bytes(ot), blocks, language=raw[0x12] or 2)
                notes.append("Unown PID" if bad_unown else "tiny PID")
        if notes:
            return ", ".join(notes)
        return None

    changed = 0
    for raw in party:
        if fix(raw, raw[0x54]):
            changed += 1
    for index, raw in enumerate(party):
        secs[1][party_at + index * 100:party_at + index * 100 + 100] = raw
    for raw in boxes:
        if fix(raw, None):
            changed += 1
    for index, raw in enumerate(boxes):
        pc[4 + index * 80:4 + index * 80 + 80] = raw[:80]
    pos = 0
    for sid in range(5, 14):
        secs[sid][:0xF80] = pc[pos:pos + 0xF80]
        pos += 0xF80
        struct.pack_into("<H", secs[sid], 0xFF6, section_checksum(secs[sid]))
    struct.pack_into("<H", secs[1], 0xFF6, section_checksum(secs[1]))
    for i in range(14):
        off = base + i * 0x1000
        sid = struct.unpack_from("<H", data, off + 0xFF4)[0]
        data[off:off + 0x1000] = secs[sid]
    sav_path.write_bytes(data)
    print(f"repaired {changed} pokemon")


def _roll_wishmaker(rng: random.Random):
    """English WISHMKR Jirachi. PKHeX BACD_R, TID 20043, not shiny."""
    seed = rng.randrange(0x10000)
    seed, high = next16(seed)
    seed, low = next16(seed)
    pid = (high << 16) | low
    if shiny(pid, 20043, 0) or (pid & 0xFFFF) <= 0xFF:
        return None
    seed, iv1 = next15(seed)
    _seed, iv2 = next15(seed)
    return pid, ivs_from_calls(iv1, iv2)


def _roll_celebi(rng: random.Random):
    """English 10 ANIV Celebi. PKHeX BACD_R_A, TID 10, shiny-locked."""
    seed0 = rng.randrange(0x10000)
    seed, high = next16(seed0)
    seed, low = next16(seed)
    pid = (high << 16) | low
    if shiny(pid, 10, 0):
        pid = (pid + 8) & 0xFFFFFFF8
    if shiny(pid, 10, 0) or (pid & 0xFFFF) <= 0xFF:
        return None
    seed, iv1 = next15(seed)
    seed, iv2 = next15(seed)
    seed, gender_roll = next16(seed)
    return pid, ivs_from_calls(iv1, iv2), (gender_roll >> 7) & 1


def _apply_met(blocks, version: int, met: int, met_level: int, fateful: bool) -> None:
    origins = struct.unpack_from("<H", blocks["M"], 2)[0]
    ball = (origins >> 11) & 0xF
    trainer = (origins >> 15) & 1
    packed = (trainer << 15) | (ball << 11) | ((version & 0xF) << 7) | (met_level & 0x7F)
    struct.pack_into("<H", blocks["M"], 2, packed)
    blocks["M"][1] = met & 0xFF
    ribbon = struct.unpack_from("<I", blocks["M"], 8)[0]
    if fateful:
        ribbon |= 0x80000000
    else:
        ribbon &= ~0x80000000
    struct.pack_into("<I", blocks["M"], 8, ribbon)


def cleanup_run_backups(sav_path: Path) -> int:
    """Drop the copies this run wrote once every Pokemon is legal."""
    folder = sav_path.parent
    stem = sav_path.stem
    live = sav_path.resolve()
    names = [
        stem + " - backup before gba_legal_shiny.sav",
        stem + " - backup before random trainers.sav",
    ]
    removed = 0
    for name in names:
        path = folder / name
        if path.is_file() and path.resolve() != live:
            path.unlink()
            removed += 1
    for path in folder.glob(stem + " - BACKUP before pkhex legalize *.sav"):
        if path.is_file() and path.resolve() != live:
            path.unlink()
            removed += 1
    if removed:
        print(f"removed {removed} backups")
    return removed


def pkhex_legalize(sav_path: Path, write: bool) -> int:
    """Run every slot through PKHeX.Core. --write also fills empty dex slots."""
    exe = Path(__file__).with_name("pkhex") / "legalize.exe"
    report = Path(__file__).with_name("afailed.txt")
    if not exe.is_file():
        sys.exit(f"PKHeX legalize tool is missing: {exe}")
    cmd = ["dotnet", "exec", str(exe), str(sav_path), "--report", str(report)]
    if write:
        cmd.append("--write")
    result = subprocess.run(cmd)
    text = report.read_text(encoding="utf-8") if report.is_file() else ""
    count = len([line for line in text.splitlines() if line.strip()])
    if result.returncode not in (0, 2):
        sys.exit(f"PKHeX legalize failed (exit {result.returncode})")
    if write and count == 0:
        cleanup_run_backups(sav_path)
    return count


def fix_encounters(sav_path: Path, seed: int | None = None) -> int:
    """Legalize every Pokemon with PKHeX and fill empty National Dex slots."""
    return pkhex_legalize(sav_path, write=True)


def _fix_encounters_legacy(sav_path: Path, seed: int | None = None) -> int:
    """Move failing Pokémon onto a legal encounter. Leaves the rest of the box alone."""
    personal = Path(__file__).with_name("personal_g3.bin").read_bytes()
    rng = random.Random(seed)
    data = bytearray(sav_path.read_bytes())
    base = active_base(data)
    secs = load_sections(data, base)
    frlg = detect_frlg(secs)
    party_count_at, party_at = (0x34, 0x38) if frlg else (0x234, 0x238)
    pc = bytearray()
    for sid in range(5, 14):
        pc += secs[sid][:0xF80]
    pids: set[int] = set()

    def remember(raw: bytes) -> None:
        parsed = decrypt(raw)
        if parsed is not None:
            pids.add(parsed[0])

    nparty = struct.unpack_from("<I", secs[1], party_count_at)[0]
    party = []
    for i in range(min(int(nparty), 6)):
        raw = bytearray(secs[1][party_at + i * 100:party_at + i * 100 + 100])
        party.append(raw)
        remember(raw)
    boxes = []
    for i in range(420):
        raw = bytearray(pc[4 + i * 80:4 + i * 80 + 80])
        boxes.append(raw)
        remember(raw)

    move_pp = (Path(__file__).with_name("move_pp_g3.bin")).read_bytes()
    # Fateful gifts PKHeX actually has. Anything else with the bit set is not an event.
    event_species = {151, 249, 250, 251, 380, 381, 385, 386}

    def heal_pp(blocks, egg: bool) -> None:
        ups = 0 if egg else blocks["G"][8]
        if egg:
            blocks["G"][8] = 0
        moves = struct.unpack_from("<4H", blocks["A"], 0)
        for index, move in enumerate(moves):
            base = move_pp[move] if move < len(move_pp) else 0
            boost = (ups >> (2 * index)) & 3
            blocks["A"][8 + index] = base if boost == 0 else base * (5 + boost) // 5

    def fix(raw: bytearray) -> bool:
        parsed = decrypt(raw)
        if parsed is None:
            return False
        pid, otid, blocks = parsed
        raw_species = struct.unpack_from("<H", blocks["G"], 0)[0]
        species = national_species(raw_species)
        if not (1 <= species <= 386):
            return False
        origins = struct.unpack_from("<H", blocks["M"], 2)[0]
        version = (origins >> 7) & 0xF
        if version not in (1, 2, 3, 4, 5):
            version = 5 if frlg else 3
        met_level = origins & 0x7F
        met = blocks["M"][1]
        ribbon = struct.unpack_from("<I", blocks["M"], 8)[0]
        fateful = bool((ribbon >> 31) & 1)
        iv32 = struct.unpack_from("<I", blocks["M"], 4)[0]
        egg_flag = bool((iv32 >> 30) & 1)
        ivs = _iv_tuple(blocks)
        ratio = personal[species * 0x1C + 0x10]
        nature = pid % 25
        ability = pid & 1
        gender = gender_of(ratio, pid)
        form = unown_form(pid) if species == 201 else None
        tid, sid = otid & 0xFFFF, otid >> 16

        if species == 201 and (not unown_method_matches(pid, ivs) or method1_matches(pid, ivs)):
            found = None
            for _try in range(12):
                found = find_unown(form or 0, nature, ability, rng.randrange(MASK + 1), 400_000, pids)
                if found:
                    break
            if found:
                pid, ivs = found
                pids.add(pid)
                sid = secret_for(pid, tid)
                otid = tid | (sid << 16)
                write_ivs(blocks["M"], ivs, 0, pid & 1)

        if pid in TRADE_PIDS:
            if fateful:
                _apply_met(blocks, version, met, met_level, False)
                fateful = False
        elif species == 385:
            rolled = None
            for _try in range(40):
                rolled = _roll_wishmaker(rng)
                if rolled and rolled[0] not in pids:
                    break
                rolled = None
            if rolled:
                pid, ivs = rolled
                pids.add(pid)
                tid, sid = 20043, 0
                otid = tid | (sid << 16)
                raw[20:27] = encode_name("WISHMKR", 7)
                raw[8:18] = encode_name("JIRACHI", 10)
                raw[0x12] = 2
                for index, move in enumerate((273, 93, 156, 0)):
                    struct.pack_into("<H", blocks["A"], index * 2, move)
                write_ivs(blocks["M"], ivs, 0, pid & 1)
                _apply_met(blocks, 2, 255, 5, False)
                word = struct.unpack_from("<H", blocks["M"], 2)[0] & 0x7FFF
                struct.pack_into("<H", blocks["M"], 2, word)
                fateful = False
        elif species == 251:
            rolled = None
            for _try in range(40):
                rolled = _roll_celebi(rng)
                if rolled and rolled[0] not in pids:
                    break
                rolled = None
            if rolled:
                pid, ivs, ot_gender = rolled
                pids.add(pid)
                tid, sid = 10, 0
                otid = tid | (sid << 16)
                raw[20:27] = encode_name("10 ANIV", 7)
                raw[8:18] = encode_name("CELEBI", 10)
                raw[0x12] = 2
                for index, move in enumerate((246, 248, 226, 195)):
                    struct.pack_into("<H", blocks["A"], index * 2, move)
                write_ivs(blocks["M"], ivs, 0, pid & 1)
                origins_now = struct.unpack_from("<H", blocks["M"], 2)[0]
                origins_now = (origins_now & 0x7FFF) | ((ot_gender & 1) << 15)
                struct.pack_into("<H", blocks["M"], 2, origins_now)
                _apply_met(blocks, 2, 255, 70, False)
                fateful = False
        elif species == 151:
            found = None
            for _try in range(8):
                found = find_method1(nature, ability, ratio, gender, 151, None, rng.randrange(MASK + 1), 400_000, pids)
                if found and not bacd_match(found[0], found[1], 1, 1):
                    break
                found = None
            if found:
                pid, ivs = found
                pids.add(pid)
                pair = legal_shiny_ids(3, pid, rng, set())
                if pair and not bacd_match(pid, ivs, pair[0], pair[1]):
                    tid, sid = pair
                    otid = tid | (sid << 16)
                    raw[8:18] = bytes([0x70, 0x85, 0x53, 0xFF, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00])
                    raw[0x12] = 1
                    raw[25:27] = b"\xFF\xFF"
                    write_ivs(blocks["M"], ivs, 0, pid & 1)
                    _apply_met(blocks, 3, 201, 30, True)
                    fateful = True
        elif fateful and species not in event_species:
            new_pid = None
            for _try in range(12):
                new_pid = find_egg_pid(nature, ability, ratio, gender, species, form, pids, ivs)
                if new_pid and not method1_matches(new_pid, ivs) and (new_pid & 0xFFFF) > 0xFF:
                    break
                new_pid = None
            if new_pid:
                pid = new_pid
                pids.add(pid)
                pair = legal_shiny_ids(version, pid, rng, set())
                if pair:
                    tid, sid = pair
                    otid = tid | (sid << 16)
                hatch = 146 if version in (4, 5) else 32
                _apply_met(blocks, version, hatch, 0, False)
                blocks["G"][9] = 120
                met_level = 0
                fateful = False

        moves = list(struct.unpack_from("<4H", blocks["A"], 0))
        if 270 in moves:
            moves = [34 if move == 270 else move for move in moves]
            struct.pack_into("<4H", blocks["A"], 0, *moves)
        ivs = _iv_tuple(blocks)
        dual = {19,20,23,24,50,51,54,55,58,59,60,61,62,63,64,65,72,73,74,75,76,77,78,79,80,81,82,83,84,85,88,89,95,98,99,100,101,104,105,108,111,112,113,118,119,120,121,131,138,139,140,141,142,143,161,162,163,164,165,166,167,168,170,171,175,176,177,178,183,184,185,186,190,193,194,195,199,203,206,207,208,209,211,214,215,218,219,222,225,226,227,228,229,242,270,271,272,273,274,275,280,281,282,296,297,298,299,303,304,305,306,309,310,313,315,316,317,320,321,325,326,328,341,342,369}
        ability_bit = (pid & 1) if species in dual and pid not in TRADE_PIDS else 0
        if ((struct.unpack_from("<I", blocks["M"], 4)[0] >> 31) & 1) != ability_bit:
            write_ivs(blocks["M"], ivs, 0, ability_bit)
        if met_level == 0:
            origins = struct.unpack_from("<H", blocks["M"], 2)[0]
            origins = (origins & ~(0xF << 11)) | (4 << 11)
            struct.pack_into("<H", blocks["M"], 2, origins)
        if species in (243, 244, 245) and not method1_roamer_matches(pid, ivs):
            found = None
            for _try in range(8):
                found = find_roamer(nature, ability, ratio, gender, rng.randrange(MASK + 1), 400_000, pids)
                if found:
                    break
            if found:
                pid, ivs = found
                pids.add(pid)
                pair = legal_shiny_ids(version, pid, rng, set())
                if pair:
                    tid, sid = pair
                    otid = tid | (sid << 16)
                write_ivs(blocks["M"], ivs, 0, 0)
        if species in (266, 267, 268, 269) and _hatch_ok(met, version):
            _apply_met(blocks, version, met, 0, False)
            met_level = 0
            origins = struct.unpack_from("<H", blocks["M"], 2)[0]
            struct.pack_into("<H", blocks["M"], 2, (origins & ~(0xF << 11)) | (4 << 11))
        if pid == 0 or not extra_ok(species, pid, form) or (met_level == 0 and method1_matches(pid, ivs)):
            new_pid = None
            for _try in range(12):
                if met_level == 0:
                    new_pid = find_egg_pid(nature, ability, ratio, gender, species, form, pids, ivs)
                else:
                    found = find_method1(nature, ability, ratio, gender, species, form, rng.randrange(MASK + 1), 400_000, pids)
                    new_pid = found[0] if found else None
                    if found:
                        ivs = found[1]
                if new_pid and extra_ok(species, new_pid, form) and (new_pid & 0xFFFF) > 0xFF:
                    break
                new_pid = None
            if new_pid:
                pid = new_pid
                pids.add(pid)
                pair = legal_shiny_ids(version, pid, rng, set())
                if pair:
                    tid, sid = pair
                    otid = tid | (sid << 16)
                write_ivs(blocks["M"], ivs, 0, ability_bit)
        if raw[0x12] == 1:
            for start, width in ((8, 10), (20, 7)):
                field = bytearray(raw[start:start + width])
                if 0xFF in field:
                    cut = field.index(0xFF)
                    field[cut + 1:] = b"\x00" * (width - cut - 1)
                    raw[start:start + width] = field
        if (pid & 0xFFFF) <= 0xFF and species not in (385, 251) and pid not in TRADE_PIDS:
            new_pid = None
            for _try in range(12):
                new_pid = find_egg_pid(nature, ability, ratio, gender, species, form, pids, ivs)
                if new_pid and (new_pid & 0xFFFF) > 0xFF and not method1_matches(new_pid, ivs):
                    break
                new_pid = None
            if new_pid:
                pid = new_pid
                pids.add(pid)
                pair = legal_shiny_ids(version, pid, rng, set())
                if pair:
                    tid, sid = pair
                    otid = tid | (sid << 16)
                hatch = met if _hatch_ok(met, version) else (146 if version in (4, 5) else 32)
                _apply_met(blocks, version, hatch, 0, False)
                met_level = 0
                write_ivs(blocks["M"], ivs, 0, pid & 1)
        if met_level != 0 and _hatch_ok(met, version) and species not in event_species and pid not in TRADE_PIDS:
            slot_ok = encounter_problem(species, version, met, met_level, exp_for(80, personal[species * 0x1C + 0x13]), False, False) is None
            if not slot_ok:
                _apply_met(blocks, version, met, 0, False)
                met_level = 0
        if raw[0x12] == 1 and len(_ot_text(raw)) > 5:
            raw[0x12] = 2
        rate = personal[species * 0x1C + 0x13]
        target = 5 if egg_flag else 80
        struct.pack_into("<I", blocks["G"], 4, exp_for(target, rate))
        heal_pp(blocks, met_level == 0 or egg_flag)
        pack_core(raw, pid, tid, sid, bytes(raw[20:27]), blocks, language=raw[0x12] or 2)
        if len(raw) >= 100:
            apply_party_stats(raw, personal, species, target, _iv_tuple(blocks), list(blocks["E"][:6]), pid % 25)
        return True

    changed = 0
    for raw in party:
        if fix(raw):
            changed += 1
    for index, raw in enumerate(party):
        secs[1][party_at + index * 100:party_at + index * 100 + 100] = raw
    for raw in boxes:
        if fix(raw):
            changed += 1
    for index, raw in enumerate(boxes):
        pc[4 + index * 80:4 + index * 80 + 80] = raw[:80]
    pos = 0
    for sid in range(5, 14):
        secs[sid][:0xF80] = pc[pos:pos + 0xF80]
        pos += 0xF80
        struct.pack_into("<H", secs[sid], 0xFF6, section_checksum(secs[sid]))
    struct.pack_into("<H", secs[1], 0xFF6, section_checksum(secs[1]))
    for i in range(14):
        off = base + i * 0x1000
        sid = struct.unpack_from("<H", data, off + 0xFF4)[0]
        data[off:off + 0x1000] = secs[sid]
    sav_path.write_bytes(data)
    print(f"fixed encounters on {changed} pokemon")
    return changed


def audit_save(sav_path: Path) -> int:
    """Write remaining PKHeX legality problems to afailed.txt next to this script."""
    return pkhex_legalize(sav_path, write=False)


def _audit_save_legacy(sav_path: Path) -> int:
    data = sav_path.read_bytes()
    base = active_base(data)
    secs = load_sections(data, base)
    frlg = detect_frlg(secs)
    party_count_at, party_at = (0x34, 0x38) if frlg else (0x234, 0x238)
    rows = []
    seen: dict[int, str] = {}

    def consider(where: str, raw: bytes) -> None:
        parsed = decrypt(raw)
        if parsed is None:
            return
        pid, otid, blocks = parsed
        raw_species = struct.unpack_from("<H", blocks["G"], 0)[0]
        if raw_species == 0:
            return
        species = national_species(raw_species)
        ot_name = _ot_text(raw)
        origins = struct.unpack_from("<H", blocks["M"], 2)[0]
        version = (origins >> 7) & 0xF
        met_level = origins & 0x7F
        met = blocks["M"][1]
        fateful = (struct.unpack_from("<I", blocks["M"], 8)[0] >> 31) & 1
        ivs = _iv_tuple(blocks)
        moves = struct.unpack_from("<4H", blocks["A"], 0)
        tid, sid = otid & 0xFFFF, otid >> 16
        reasons = []
        if not (1 <= species <= 386):
            reasons.append(f"internal species {raw_species} is not a Gen 3 species")
        if met_level == 0 and version != 3 and (pid & 0xFFFF) == 0:
            reasons.append("egg PID low half is 0")
        if pid in seen:
            reasons.append(f"same PID as {seen[pid]}")
        else:
            seen[pid] = where
        if name_blocked(ot_name):
            reasons.append(f"trainer name {ot_name} trips the word filter")
        if species == 201 and (not unown_method_matches(pid, ivs) or method1_matches(pid, ivs)):
            reasons.append("Unown PID is Method 1 instead of the Tanoby method")
        if species == 385 and (shiny(pid, tid, sid) or _ot_text(raw) != "WISHMKR"):
            reasons.append("Jirachi is not the WISHMKR gift")
        if species == 251 and (shiny(pid, tid, sid) or tid != 10 or _ot_text(raw).endswith("ANIV") is False):
            reasons.append("Celebi is not the 10 ANIV gift")
        if ((struct.unpack_from("<I", blocks["M"], 4)[0] >> 31) & 1) != (pid & 1):
            reasons.append("ability bit does not match the PID")
        if raw[0x12] == 1 and len(_ot_text(raw)) > 5:
            reasons.append("Japanese trainer name is longer than 5")
        if (pid & 0xFFFF) <= 0xFF and pid not in TRADE_PIDS:
            reasons.append("PID low half is a Gen 5 gift shiny")
        if 270 in moves:
            reasons.append("Helping Hand is not legal here")
        if pid in TRADE_PIDS and fateful:
            reasons.append("in-game trade is marked fateful")
        ups = blocks["G"][8]
        move_pp = Path(__file__).with_name("move_pp_g3.bin").read_bytes()
        for index, move in enumerate(moves):
            if not move:
                continue
            base = move_pp[move] if move < len(move_pp) else 0
            boost = 0 if met_level == 0 else (ups >> (2 * index)) & 3
            want = base if boost == 0 else base * (5 + boost) // 5
            have = blocks["A"][8 + index]
            if have != want:
                reasons.append(f"move {index + 1} PP is {have}, PKHeX allows {want}")
        if species == 151 and not (met == 201 and version == 3 and raw[0x12] == 1 and fateful and shiny(pid, tid, sid) and method1_matches(pid, ivs)):
            reasons.append("Mew is not a Japanese Faraway Island shiny")
        if species in (155, 156, 157) and 307 in moves:
            reasons.append("Blast Burn is not an egg move")
        if species in (102, 103, 120, 121) and 287 in moves:
            reasons.append("Refresh is not legal on this egg")
        if met_level == 0 and species <= 386 and bacd_match(pid, ivs, tid, sid):
            reasons.append("egg PID matches a Wonder Card")
        # PKHeX TrainerIDVerifier: hatched Ruby/Sapphire eggs are Fishy, not Invalid.
        # The box warning is only the Invalid case (still an egg, or not an egg at all).
        egg_flag = (struct.unpack_from("<I", blocks["M"], 4)[0] >> 30) & 1
        hatched = met_level == 0 and not egg_flag
        if version in (1, 2) and 1 <= species <= 386 and met != 255 and not fateful and not hatched and not rs_ids_ok(tid, sid):
            reasons.append("Ruby/Sapphire trainer ID is not an RNG pair")
        if 1 <= species <= 386 and pid not in TRADE_PIDS:
            exp = struct.unpack_from("<I", blocks["G"], 4)[0]
            why = encounter_problem(species, version, met, met_level, exp, bool(fateful), bool(egg_flag))
            if why:
                reasons.append(why)
        if reasons:
            rows.append(f"{where}\tspecies {species}\t{ot_name}\tpid {pid:08X}\t" + "; ".join(reasons))

    nparty = struct.unpack_from("<I", secs[1], party_count_at)[0]
    for i in range(min(int(nparty), 6)):
        consider(f"party {i}", secs[1][party_at + i * 100:party_at + i * 100 + 80])
    pc = bytearray()
    for sid in range(5, 14):
        pc += secs[sid][:0xF80]
    for i in range(420):
        raw = pc[4 + i * 80:4 + i * 80 + 80]
        if any(raw):
            consider(f"box {i // 30 + 1} slot {i % 30 + 1}", raw)
    out = Path(__file__).with_name("afailed.txt")
    if rows:
        out.write_text("\n".join(rows) + "\n", encoding="utf-8")
        print(f"There are {len(rows)} failures. See {out}")
    else:
        out.write_text("", encoding="utf-8")
        print("No legality failures found.")
    return len(rows)


def main():
    parser = argparse.ArgumentParser(description="Legal shiny pass for a Gen 3 GBA save.")
    parser.add_argument("sav", type=Path)
    parser.add_argument("--ot", default="AURUM")
    parser.add_argument("--tid", type=int, default=12345)
    parser.add_argument("--random-trainers", action="store_true",
                        help="Give each non-event shiny a unique OT, TID, and secret ID.")
    parser.add_argument("--seed", type=int, default=None)
    parser.add_argument("--repair", action="store_true",
                        help="Fix reported legality failures, then write afailed.txt.")
    parser.add_argument("--fix-encounters", action="store_true",
                        help="Move Pokémon that match no encounter onto a legal one.")
    args = parser.parse_args()
    if args.fix_encounters:
        fix_encounters(args.sav, args.seed)
    elif args.repair:
        repair_reported(args.sav, args.seed)
    elif args.random_trainers:
        randomize_trainers(args.sav, args.seed)
    else:
        if not (0 <= args.tid <= 65535):
            sys.exit("TID must fit in 16 bits")
        rewrite(args.sav, args.ot, args.tid)
    audit_save(args.sav)


if __name__ == "__main__":
    main()
