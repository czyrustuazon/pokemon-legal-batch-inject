# LeafGreen v1.1 Cheat Combos (mGBA)

Load `My CHeats.cheats` or `Pokemon - Leaf Green Version (U) (V1.1).cheats` in **Tools → Cheats → Load**.

All cheats should stay **OFF** unless you are using a combo below. Turn battle/item cheats off when finished.

---

## Cheat list

| Cheat | Type | Notes |
|---|---|---|
| v1.1 AR Master Code | PARv3 | Only for older AR codes (e.g. Walk Through Walls) |
| v1.1 Walk Through Walls | PARv3 | Optional exploration |
| v1.1 Item Master | PARv3 | Required with PC ball cheats |
| v1.1 Anti-DMA | PARv3 | Required with PC ball cheats |
| Master Balls x99 → PC slot 1 | PARv3 | Withdraw from PC Item Storage |
| Ultra Balls x99 → PC slot 1 | PARv3 | Withdraw from PC Item Storage |
| Rare Candies x99 → PC slot 1 | PARv3 | Withdraw from PC Item Storage |
| Reset all legendary encounters | CBA | Needs Anti-DMA; ON briefly then OFF (see Combo M) |
| Teleport → encounter rooms (birds / Mewtwo / Ho-Oh / Lugia / Deoxys) | CBA | Enter a door; turn OFF immediately |
| Teleport → Sevii Islands 1–7 + harbors | CBA | Enter a door; turn OFF immediately |
| Max Money 999,999 | PARv3 | Prefer with Item Master + Anti-DMA |
| Any ball thrown becomes Master Ball | CBA | Battle only |
| 100% catch rate (any ball) | CBA | Battle only |
| Skip nickname after catch (auto-No) | CBA | Catch yes/no only; see note below |
| Shiny Encounters (random nature/gender) | PARv3 | May not count as “yours” |
| Shiny Encounters (yours, fixed nature/gender) | PARv3 | Locks nature/gender/ability slot |

---

## Default (everything off)

Leave every checkbox unchecked when playing normally.

`v1.1 AR Master Code` → **OFF** unless Walk Through Walls (or another old AR code) needs it.

---

## Combo A — Shiny encounters

| ON | OFF |
|---|---|
| **One** shiny code only | The other shiny code |
| | All ball / catch codes |
| | Item Master / Anti-DMA |
| | Walk Through Walls |

Turn the shiny code **OFF** after the battle starts (or before a map transition).

---

## Combo B — Master Balls into bag (PC)

| ON | OFF |
|---|---|
| Item Master | Ultra Balls PC code |
| Anti-DMA | Both shiny codes |
| Master Balls x99 → PC slot 1 | Walk Through Walls |
| | Any ball → Master Ball |
| | 100% catch rate |

1. Enable the three ON codes  
2. Poké Center → PC → Item Storage → withdraw  
3. Turn **Master Balls PC** off (and Item Master / Anti-DMA if done)

---

## Combo C — Ultra Balls into bag (PC)

Same as Combo B, but:

- **ON:** Ultra Balls x99 → PC slot 1  
- **OFF:** Master Balls PC code  

Never run Master + Ultra PC codes together (same PC slot).

---

## Combo K — Legendary encounter-room teleports (legit LG only)

**Rule:** enable **one** teleport → walk through a door → turn it **OFF** immediately (or you loop).

| Pokémon | Teleport cheat | Notes |
|---|---|---|
| Articuno | Seafoam B4F | Direct to its floor |
| Zapdos | Power Plant | Direct to its room |
| Moltres | Mt. Ember Summit | Direct to summit |
| Mewtwo | Cerulean Cave B1F | Cave must be unlocked (Ruby/Sapphire in network machine) |
| Ho-Oh | Navel Rock Summit | Or use Navel Rock Harbor, then climb |
| Lugia | Navel Rock Base | Or use Navel Rock Harbor, then descend |
| Deoxys | Birth Island Exterior | Or Harbor, then walk onto island / triangle |

**Not in LeafGreen (no teleport possible):** Latias, Latios, Kyogre, Groudon, Rayquaza, Mew, Celebi.  
Trade those from Ruby/Sapphire/Emerald after National Dex. Raikou/Entei/Suicune roam after E4 (no fixed room).

---

## Combo L — Sevii Island teleports

Same door rule: one code → enter door → OFF.

| Island | Cheat |
|---|---|
| One Island | Teleport → One Island |
| Two Island | Teleport → Two Island |
| Three Island | Teleport → Three Island |
| Four Island | Teleport → Four Island |
| Five Island | Teleport → Five Island |
| Six Island | Teleport → Six Island |
| Seven Island | Teleport → Seven Island |

---

## Combo M — Reset legendary encounters (rebattle)

Clears **fought + hide** flags for Articuno, Zapdos, Moltres, Mewtwo, Lugia, Ho-Oh, and Deoxys so they respawn in their rooms.

| ON | OFF |
|---|---|
| Anti-DMA | Walk Through Walls |
| Reset all legendary encounters | All teleports / shinies / catch codes |

1. Enable **Anti-DMA** + **Reset all legendary encounters** for a couple seconds  
2. Turn the reset cheat **OFF** (leave Anti-DMA off too if done)  
3. Leave the map or use a teleport so the sprite reloads  
4. Save  

Do **not** leave the reset cheat on — it would wipe the fought flag again after you catch them.

**Lua alternative (no Anti-DMA):** Tools → Scripting → Load `mGBA-0.10.5-win32/scripts/reset_legendary_flags.lua` (runs once).

Does **not** reset roamers (Raikou / Entei / Suicune).

---

## Combo J — Rare Candies x99 (PC)

| ON | OFF |
|---|---|
| Item Master | Other PC item codes (Master/Ultra Balls) |
| Anti-DMA | Both shiny codes |
| Rare Candies x99 → PC slot 1 | Catch / battle codes |
| | Walk Through Walls |

1. Enable the three ON codes  
2. Poké Center → PC → Item Storage → withdraw  
3. Turn **Rare Candies PC** off (re-enable later for another stack)  

Same PC slot as the ball cheats — only one PC item code at a time.

---

## Combo I — Max money (999,999)

| ON | OFF |
|---|---|
| Item Master | Both shiny codes |
| Anti-DMA | Catch / ball battle codes |
| Max Money 999,999 | Walk Through Walls |

Check your money on the Trainer Card / menu, then turn the money cheat **OFF** and save.

---

## Combo D — 100% catch (any ball)

| ON | OFF |
|---|---|
| 100% catch rate (any ball) | Any ball → Master Ball |
| | Both PC ball codes |
| | Item Master / Anti-DMA |
| | Both shiny codes |

Throw any Poké Ball. Turn catch rate **OFF** as soon as it catches (or use Combo H to skip nickname).

---

## Combo E — Catch via Master Ball convert

| ON | OFF |
|---|---|
| Any ball thrown becomes Master Ball | 100% catch rate |
| | Both PC ball codes |
| | Item Master / Anti-DMA |
| | Both shiny codes |

Same job as Combo D — pick **one**, not both. Turn off right after the catch lands.

---

## Combo H — Skip nickname after catch

| ON | OFF |
|---|---|
| Skip nickname after catch (auto-No) | Walk Through Walls |
| | (optional) other battle Yes/No you want to answer yourself |

Enable before/during catching. It auto-answers **No** on the catch nickname prompt.

**Note:** While ON, other in-battle Yes/No boxes may also auto-No. Turn off when not catching.

**Lua alternative (more precise):** Tools → Scripting → Load `mGBA-0.10.5-win32/scripts/skip_nickname.lua` — only skips when the battle outcome is “caught”.

---

## Combo F — Shiny + catch (sequential — do NOT leave both on)

**Do not keep shiny + 100% catch on at the same time.** That freezes after capture.

### F1 — Recommended (real Master Ball)

1. Use Combo B once to stock Master Balls, then turn those codes **OFF**  
2. ON: **one** shiny code only (+ optional Skip nickname)  
3. Enter grass → battle starts → shiny is already rolled  
4. Turn shiny **OFF** immediately  
5. Throw a Master Ball (no catch cheat needed)  
6. Nickname is skipped if Combo H is on; otherwise decline manually with all other cheats off

### F2 — Shiny then catch cheat (if no Master Balls)

1. ON: **one** shiny code only (catch codes OFF)  
2. Enter grass → battle starts  
3. Turn shiny **OFF**  
4. ON: **either** 100% catch rate **or** Any ball → Master Ball (not both)  
5. Optional: also ON Skip nickname  
6. Throw the ball  
7. The instant it catches, turn the catch cheat **OFF** (Skip nickname can stay on)

### F3 — Avoid

| Never leave ON together | Why |
|---|---|
| Shiny (any nature) + 100% catch | Freezes after capture |
| Shiny + Any ball → Master Ball through the whole catch | Same risk during post-catch |

---

## Combo G — Walk Through Walls

| ON | OFF |
|---|---|
| v1.1 AR Master Code | Both shiny codes |
| Walk Through Walls | All ball / catch codes |
| | Item Master / Anti-DMA |

Turn off before battles or saving if things feel unstable.

---

## Never together

- Both shiny codes  
- Master Balls PC + Ultra Balls PC  
- 100% catch rate + Any ball → Master Ball  
- **Shiny + 100% catch rate (simultaneous)** ← causes post-capture freeze  
- Shiny + Any ball → Master Ball left on through nickname/party  
- PC ball codes + battle catch codes at the same time  
- Shiny codes + PC item codes at the same time  
- Two or more teleport codes at once  

---

## Quick tips

- mGBA auto-loads/saves `Pokemon - Leaf Green Version (U) (V1.1).cheats` next to the ROM — keep that file in sync (or Load `My CHeats.cheats`).  
- Before Load: uncheck every cheat, or pause on the title screen, then Load.  
- Teleports: one code → walk through a door → turn **OFF** immediately.  
- For shiny hunting: roll shiny → turn shiny off → catch with a real Master Ball (Combo F1).  
- Skip nickname: use Combo H, or load `skip_nickname.lua` for a safer auto-skip.  
- If you freeze: hard reset mGBA and load an **in-game save** (not a savestate made during the freeze).  
- LeafGreen is DMA-sensitive: don’t leave heavy cheats on during cutscenes, catch fanfare, or map loads.  
- Save before testing new combos.
