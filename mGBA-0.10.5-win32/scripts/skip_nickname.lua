-- LeafGreen / FireRed: skip "Give a nickname?" after a wild catch.
-- Tools → Scripting → Load script file → skip_nickname.lua
-- Safe to leave running; only acts when battle outcome is CAUGHT.

local BATTLE_COMM = 0x02023E82 -- gBattleCommunication[MULTIUSE_STATE]
local BATTLE_OUTCOME = 0x02023E8A -- gBattleOutcome
local B_OUTCOME_CAUGHT = 7
local STATE_YESNO = 1
local STATE_SKIP_NICK = 4

local function skipNicknamePrompt()
	if emu:read8(BATTLE_OUTCOME) ~= B_OUTCOME_CAUGHT then
		return
	end
	local state = emu:read8(BATTLE_COMM)
	if state == STATE_YESNO then
		emu:write8(BATTLE_COMM, STATE_SKIP_NICK)
	end
end

callbacks:add("frame", skipNicknamePrompt)
console:log("skip_nickname.lua loaded (auto-No on catch nickname prompt)")
