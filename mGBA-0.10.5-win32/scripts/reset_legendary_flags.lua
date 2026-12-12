-- LeafGreen / FireRed (USA): clear fought + hide flags for static legendaries.
-- Tools → Scripting → Load script file → reset_legendary_flags.lua
-- Runs once on load. Leave the map (or use a teleport) so sprites refresh.
-- Does not reset roamers (Raikou / Entei / Suicune).

local SAVEBLOCK1_PTR = 0x03005008
local FLAGS_OFFSET = 0x0EE0

-- fought + hide for each static legendary in FRLG
local FLAGS = {
	0x052, -- HIDE_MOLTRES
	0x05D, -- HIDE_ZAPDOS
	0x081, -- HIDE_MEWTWO
	0x082, -- HIDE_ARTICUNO
	0x099, -- HIDE_DEOXYS
	0x09B, -- HIDE_LUGIA
	0x09C, -- HIDE_HO_OH
	0x2BC, -- FOUGHT_MEWTWO
	0x2BD, -- FOUGHT_MOLTRES
	0x2BE, -- FOUGHT_ARTICUNO
	0x2BF, -- FOUGHT_ZAPDOS
	0x2E4, -- FOUGHT_DEOXYS
	0x2F2, -- FOUGHT_LUGIA
	0x2F3, -- FOUGHT_HO_OH
}

local function clearFlag(sb1, flag)
	local addr = sb1 + FLAGS_OFFSET + (flag >> 3)
	local bit = flag & 7
	local value = emu:read8(addr)
	emu:write8(addr, value & ~(1 << bit))
end

local sb1 = emu:read32(SAVEBLOCK1_PTR)
if sb1 < 0x02000000 or sb1 >= 0x03000000 then
	console:log("reset_legendary_flags: bad SaveBlock1 pointer; load a save first")
	return
end

for i = 1, #FLAGS do
	clearFlag(sb1, FLAGS[i])
end

console:log("reset_legendary_flags: cleared fought+hide for birds, Mewtwo, Lugia, Ho-Oh, Deoxys")
console:log("Leave the map (or teleport) so overworld sprites reload, then save.")
