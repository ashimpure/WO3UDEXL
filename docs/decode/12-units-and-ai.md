# Units and AI

This file covers how the battle engine stores units: actor slots and pools, unit types and character sections (officer ids), squads and Gauntlet tactics, the two AI systems and their orders, the AI's spatial grids, spawning, mounts, and the per-unit status and visual pools. Reference version: WO3U PC (Steam, 11 December 2026 capture). Every address is an RVA (offset from the start of the loaded exe, base 0x140000000-style), read from the unpacked image.

Globals are named here by what they hold, with their RVA:

| Name used here | RVA | What it is |
|---|---|---|
| battle data | 0xBC4D28 (pointer) | per-battle block of about 0x1770A0 bytes, built by BattleData_Ctor 0x21D490 |
| game data | 0xBC4D48 (pointer) | loaded tables and save-backed state |
| team block | 0xBC4D20 (pointer) | two player sides, 0x1968 bytes each |
| world | 0xBC2BA8, else 0xBC2BA0 | live actors and shared battle pools |
| AI manager | 0xBC2BC0 | per-unit AI records, groups, grids |
| AI data | 0xBC2BD0 | AI tuning tables loaded from archive files |
| Duel AI manager | 0xBC2BD8 | larger AI table used in Duel layouts |
| behaviour-tree manager | 0xBC2BE0 | exists only in Gauntlet |

"Mode bit 32" is the Gauntlet flag in the mode word returned by the mode accessor at 0x1BBC30.

## How it works

A battle has three layers of unit bookkeeping:

1. Officer slots: 144 fixed records (120 officer placements from the scenario plus 24 bases). They come from the stage data and never grow at run time.
2. Unit records: 604 (0x25C) records in the battle data, one per unit id the stage data names. Off-screen units live only here.
3. Actors: 180 (0xB4) live CActData objects, the units that are on the field with a model, physics and AI. Every officer, soldier and siege engine shares these 180 slots. Mounts take numbers 180 to 279 from a separate pool.

The AI drives an actor through the same 64-bit input word a player uses (actor +0x100). AI_ApplyToUnit 0x12C980 copies the AI's action word into it at the end of each frame and steers with the AI's heading.

## Actor slots and pools

| Pool | Where | Count x size | Notes |
|---|---|---|---|
| Unit actors (CActData) | actor pool +0x2F10 | 180 x 0x490 | officers, soldiers, siege engines; slot = actor +0x60 |
| Big actors (type 0x33A) | actor pool | 8 x 0x4B0 | filled by the type-0x33A spawn path 0x3B820 |
| Animals (horses, elephants, falcon) | world +0x18 object +0x619F0 | 100 x 0x500 | unit numbers 0xB4 + slot (180..279); in-use byte +0x1C; character id u16 +0x4EA, 0x89E = empty |
| Player records | world +0x18 + p x 0xF60 | 2 | active unit at +0x1050 |
| Clone actors | Clone_Spawn 0x17000 | 30 clones, 120 part actors, 30 mount clones | no null check when a pool is full |
| Member clones | MemberPool_SpawnClone 0x11B10 | 26 clone actors, 104 attach records | writes through null when full |
| Vehicle list | world +0x18 +0xA78 | 100 | Player_FindMountNearby 0x882F0 walks it until a null entry |
| Unit groups | world +0xA8 | 128 x 0x128 | 5 members each; see Squads and tactics |
| Afterimage clone groups | world +0x50 | 5 x 0x4E0 | also used as bind slots by some motion effects |

Unit_Spawn 0x39D60 takes a battle slot, reads the roster's unit type (+0x10), asks Unit_GetActorClass 0x3C3B0 for a class, then Unit_AllocActor 0x3C0E0 and ActorPool_ConstructByClass 0x33330 build the slot with that class's vtable. Unit type 0x33A takes its own path. Types 0x118 to 0x149 skip the class switch and are always CActHuman.

The actor pool is a heap block of 0xC4D70 bytes allocated by ActorSys_Setup 0x981C0 (site 0x982CD) and built by ActorPools_Ctor 0x324B0. Its layout: a CActData list at +0 (230 entries, data from +8, 0x738 bytes), two CActVehicle lists at +0x740 and +0xA70 (0x328 bytes each), a CActItem list at +0xDA0, a CActData list at +0xF00, 2 player records of 0xF60 at +0x1050, the 180 unit slots of 0x490 at +0x2F10, then the remaining pools (18 array members in all). The constructor's exception cleanups at 0x771810..0x771B76 reset the lists (a vtable store and a memset each, through 0xDDD00..0xDDD96) and run the array destructors if a member's construction throws.

ActorPool_ConstructByClass 0x33330 maps an actor id to a 0x490 slot: a unit id below 0xB4 directly, a horse id - 0xB4 below 100, an event id - 0x118 below 0x32. It returns 0 when the slot's busy byte (slot +0x1C, pool +0x2F2C for unit slots) is set, and otherwise placement-constructs one of 11 actor classes there (base construction 0x339D0, then the class vtable). Each of the 11 placement constructions has its own 0x31-byte exception cleanup at 0x771B80..0x771D9A; each computes the slot address and calls 0xB120, an empty `ret 0`, as the placement `operator delete`, so the cleanups change no memory.

| Class | Actor | Unit types |
|---|---|---|
| 1-6, 8-10, 0x19 | CActHuman | default 6; specific types and body sections 0x96 / 0x97 / 0x98 pick 9 / 8 / 10 |
| 0x0B | CActCatapult | 0x633, 0x76F |
| 0x0C | CActShousha (battering ram) | 0x634 |
| 0x0D | CActRendo (repeating crossbow) | 0x635 |
| 0x0E | CActDohou (cannon) | 0x636, 0x770 |
| 0x0F, 0x12 | CActTigerTank | 0x637, 0x6B6, 0x771, 0x772 |
| 0x10 | CActTousekisha (stone thrower) | 0x6B8, 0x773 |
| 0x11 | CActSeiran (siege tower) | 0x6B7 |
| 0x1C | CActOodutsu (big cannon) | 0x6E2 |
| 0x1D | CActYashioori (sake jar) | 0x631 |
| 0x1E | CActSeshoseki (killing stone) | 0x59F |

All non-human classes are CActData subclasses of the same 0x490 size, so a new non-human actor needs a class id in Unit_GetActorClass and a vtable in ActorPool_ConstructByClass.

## Unit types

Unit types are the 2,206 (0x89E) rows of archive entry 32, item 0. GameData_LoadEntry32 0x247000 unpacks them through UnitData_Serialize 0x26A900 to game data +0x19DC0, stride 0x30. Every reader checks `type < 0x89E`; an index past it reads a null-page dummy.

| Offset | Field | Meaning |
|---|---|---|
| +0x00 | u32 | unit id |
| +0x04 | f0 u16 | name string id |
| +0x06 | f1 u16 | voice / small id (0xFFFF none) |
| +0x08 | f2 u16 | model-related id |
| +0x0A | f3 u16 | body section: < 0x88 or 0xE6..0xEE = playable model; 0x96 / 0x97 / 0x98 pick actor class 9 / 8 / 10 |
| +0x0C | f4 u16 | moveset section; 0xA2 = generic soldier moveset |
| +0x0E.. | f5-f15 | life / attack / defence pairs, speed, jump |
| +0x24 | f16 | rank. Of 145 playable rows, 144 use 5 and row 16 uses 7. Of rows 150..1549, 1,377 use 3, 11 use 5 and 12 use 0 |
| +0x27 | f18 byte | AI type and AI class (see below) |
| +0x2A | f20 u16 | weapon row |

Ranges in the stock table: 0..144 playable characters, 145..149 identical nonzero templates, 150..1549 in the generic officer ID range, 1551..1655 and 1827..2205 soldiers and objects, 1800..1826 rank 3. Rows 2194..2205 hold no body, moveset or weapon.

The byte at +0x27 feeds two systems. The Gauntlet trees use it as the row in the AI type table (file 14296). The classic AI copies it into the AI record's class / rank byte ai +0xFE (writers 0x10DC90, 0x10DEA0, 0x12A870). That byte indexes the engage-weight table at AI manager +0x648D8 without a bound, so it must be a stock class 0..0x21. 0x10DC90 and 0x10DEA0 store it raw; 0x12A870 clamps 0x22..0x3F to 0.

## Sections and officer ids

A section is a character number. Sections 0..0x95 (150) exist in the character master table (entry 32 item 2, 150 x 160 bytes); 0..0x90 (145) are the playable characters and 0x91..0x95 each repeat the same nonzero template (first word 145). Many per-character arrays stop at 145 (0x91) instead of 150: the switch-pair table (145 x 0x14), the costume table (entry 10100, 145 x 106 bytes), AI_CreateData's 145 pointers and 145 flag bytes, the loading-screen character list (0x91 ints) and the Upgrade Stones list.

Two different tests decide "is this an officer":

- Unit type below 0x60E. Hit_BaseDamage 0x21E70, the EXP classes, reaction picks and the AI level flags use it.
- Character id at most 0x95, from Unit_CharacterId 0x19AC0 (below).

### Unit_CharacterId

Unit_CharacterId (0x19AC0..0x19BC1) takes a unit pointer. Offline emulation covered 17,656 fallback cases (types −1..2205 with eight battle and flag combinations) and 240 player cases using synthetic teams, both sides, five active slots and four player flag values. The player tests held the mode byte at 0xBED97C clear.

| Case | Returns |
|---|---|
| In battle ([0xBC2BB0] non-zero) and player-controlled (+0x148 & 7), type 0x7C4..0x7C8 / 0x7C9..0x7CD | the section of team member type - 0x7C4 / type - 0x7C9 of side 0 / 1: pointer stored at [0xBC4D20] + side x 0x1968 + m x 0xF0 + 0xF8 |
| Same, type 0x7C2 / 0x7C3 | the section of the side's active member (team +0x5A0) |
| Same, but the online-play byte 0xBED97C is set and the section is a template 0x91..0x95 | the member's stand-in id at +0xFC |
| Same, any other type | a read at side -1, before the team block. Stock player units are always 0x7C2..0x7CD, so stock never takes it |
| Any other unit (AI, or no battle) | the type +0x54 when it is 0x95 or below (unsigned compare at 0x19BB8), else -1 |

A player-controlled officer therefore gets whatever section its team member holds, also one above 0x95, while an AI-controlled unit whose type is above 0x95 gets -1.

Only 11 call sites use it. Most turn the id into a weapon class through Unit_WeaponClass 0x19BD0, which returns the class short at character block +0x517A4 (0..3), else -1. The class feeds Hit_DamageScale 0x22560 (class 2 and 3 rules), Hit_NoStagger, the per-class floats of the CActHuman / CActPlayer vf54, and the class actions 0x76160, 0x76750, 0x864A0 and 0x866F0 (the last three for players, or for any unit when mode bit 32 is set). HitList_AddVictim 0x64E30 compares the id twice: named victims go to the front of the 60-entry list. No caller indexes a table with the id before a `<= 0x95` test.

### Sites that compare the type directly

About 47 officer tests in normal play read a type themselves: unit +0x54, the roster type (roster +0x10), an officer-slot or record +0x50, or a speaker or cast id. They come in three forms: `<= 0x95` (named), `<= 0x60D` (officer band) and `type - 0x96 <= 0x577` (generic band 0x96..0x60D, always checked after a named test). A type above the stock bands fails all three. At the `<= 0x60D` tests it counts as a non-officer, the same class as soldiers, animals and large units (3 EXP at a KO).

| System | Compare sites | What a type outside the stock bands gets |
|---|---|---|
| Damage | 0x220F3, 0x2210E (Hit_BaseDamage); 0x22BC5, 0x23033, 0x230F9, 0x232BE (Hit_DamageScale: party skills 0x14 / 0x1F, effects 0x1A / 0x1B) | the soldier share in both directions; "vs officer" skills and effects skipped |
| Element 4 one-shot | 0x237E0 (Hit_ElementBonus 0x23690) | open to the 25 % roll of 200,000 damage |
| Victim list | 0x64ED6, 0x64F1F (after Unit_CharacterId), 0x64EFF | appended like a non-officer |
| Reaction, clash | 0xCCB08 (reaction pick 0xCCAE0), 0xDA7F2 (clash test 0xDA4D0) | soldier-only launch and blow reactions; no clash, only repelled (motion 0x54) |
| Drops | 0xCAA03, 0xCAB54 (Hit_ReceiveDropRoll 0xCA6C0), 0x1DD4F3 (Ko_RollDrop) | no team-skill drops (skills 0x22, 0x30, 0x31, 0x51) |
| Target list | 0xDDA7E (Attack_BuildTargetList 0xDD640) | class 2 (large unit); drops off the 16-target list in a crowd |
| Mirror copies | 0xDCBD8 (Unit_SpawnMirrorCopies 0xDCA70) | never copied |
| Musou presentation | 0x2B7B3C (Mount_QueueEvent 0x2B7B00) | no cut-in or finisher event |
| AI musou steering | 0xFE028, 0xFE357, 0xFE568, 0x101C78, 0x101F77 (AI states 59, 60, 61, 86, 87); 0xF269F | the states end at once |
| Officer-like AI test | 0x127747 in 0x127710 (61 direct call sites); 0x127802 in 0x1277C0 (14) | officer-like only when its unit-type class is in the accepted set |
| AI flags, voice cue | 0x12AD8B (0x12AC10), 0x12C3C0 (0x12C110) | NPC bonus flags instead of officer flags |
| EXP, KO count | 0x1DDFA2, 0x1DE20C (Battle_OnKill_Rewards) | 3 EXP instead of 600; no officer KO counted |
| Speech | 0x19B082 (1000-KO line), 0x19B83D / 0x19B869 / 0x19B8BA, 0x1B66BF / 0x1B66DA (low-health line), 0x19089E, 0x18C43E (automatic unit dialogue), 0x1C88E4 (line cooldown) | no lines |
| Met list, bond | 0x1B6CD9 (met list in 0x1B6200), 0x194D06 / 0x194D14 (bond trigger 0x194C90) | not met, no bond |
| Preload, cast | 0x1C9FB6, 0x1CA255, 0x1CA59A (0x1C9BC0); 0x2C9390 (event cast 0x2C9310); 0x238D96 (allied layout 0x238CB0) | not force-preloaded |
| Body sound | 0x28A705, 0x28C529, 0x28C652 | no body-sound group |
| Mounts | 0x126C25, 0x12B532, 0x33722, 0x3C2E8, 0x1D116C, 0x18F91C | no horse link (see Mounts and horses) |
| Gauntlet | 0x1DE294, 0x1DE4CC, 0x1DE6D4, 0x1DEC41, 0x1DCDE4 / 0x1DCE20 / 0x1DCE35, 0x1A7B25, 0x1A9487, 0x1AFE04 | reward points, mission kill targets, drop presets and lists treat it as a non-officer |

The two officer-like tests have 75 direct call sites in 56 functions (61 to 0x127710, 14 to 0x1277C0) and no indirect callers: no absolute pointer or rip-relative `lea` to either function exists apart from their own unwind entries. Each takes the AI record and reads the type itself from roster +0x97170 + slot x 0x1C, with slot = ai +0x98 (below 0xB4). Each returns only a bool. Stock already answers 1 for the generic band 0x96..0x60D (both tests) and the player types 0x7C2..0x7CD (0x1277C0). No caller turns the answer into a table index; it only picks a branch. The values indexed on the "1" paths are the AI slot, the mount index ai +0x102, the leader's member list +0x30 (bounded by count +0x3C and capacity +0x38), the clamped tactic bytes ai +0xFE / +0x100, the area byte ai +0xFC (below 0x80), the position grid and the AI state number. The state chooser 0xFBBF0 has a second way into AI state 90 (0x5A): when 0x1277C0 returns 1 at 0xFBD0C and 0x128030 agrees, it runs 0x127220 on the target (ai +0xB0), whose unit-table read sits behind the stock `type <= 0x89D` cap at 0x12726B, and then enters state 90.

Some of these sites index per-section data right after the test, so widening the compare alone sends a larger id into a stock-sized table:

| Site | Data read or written after the test | Size |
|---|---|---|
| 0x19B082 / 0x19B0E1, 0x19089E, 0x18C43E / 0x18C562 | bit test at battle data +0x161266 + (id >> 3), the speech-muted bitset (see below) | 0xC2 bytes (ids 0..0x60F). Both writers refuse ids of 0x60E and up |
| 0x45FAE (Item_ApplyPickup 0x45940, item type 0x10) | byte team + side x 0x1968 + 0x1848 + p, incremented up to 99; p is the drop parameter, the defeated officer's section | 0x96 bytes per side. The stock `p < 0x96` test refuses anything larger; without it p = 0x89F would write team +0x20E7, past the 0x1968-byte side block |
| 0x28C529 (body sound 0x28C4D0) | static exe table at 0xAE1290 through 0x28C2A0 | 0x96 ints, bounded `< 0x96`, else -1 |
| 0x2C9690 (cast prop 0x2C93F0) | section x 4 (+0x1C8 for 0x88..0x90) is the section's tier-0 weapon row, whose part list (7 entries per row) is compared with the event's weapon prop model | weapon rows; a larger section reads past the part lists |
| 0x1DCDE4, 0x1DCE20, 0x1DCE35 (Gauntlet drops) | drop kind 0x26 with parameter section + 0x100, kind 0x13 with the section; a section above 0x95 gives 0xFF and -1 | see Gauntlet officer drops below |
| 0x1C03B3 (0x1C0270) | the section stored in a 20-entry list at team +0x1518 | read after the battle by 0x302570 and 0x3036B0; the second stops at the first entry above 0x90 |

The body-sound table at 0xAE1290 holds one of four body-sound groups (0xA4..0xA7) per named section and is static exe data, not game data and not saved. Its only reader is 0x28C2A0 and that function's only caller is 0x28C581. A unit type above 0x95 gets no table entry; 0x28C4D0 then gives it group 0xA4 when bits 5..7 of its unit table row +0x2E equal 1, and no body sound otherwise. The sound player 0x48DF00 maps ids below 0x365 through the table at 0xAB5F50.

Which id reaches that table depends on who controls the unit. For a player unit the roster type is a player type (0x7C2 / 0x7C3), so 0x28C4D0 takes the branch at 0x28C560 and uses the section at unit +0x48. An AI unit takes the roster type through the test at 0x28C529. Sample values from the table: sections 20, 55 and 56 hold 0xA4, section 107 holds 0xA5. A live trace in a Free Mode battle matched them: the play call received 0xA4 for officers of sections 20, 55 and 56 and 0xA5 for a player on section 107.

### The speech-muted bitset

Battle data +0x161266 holds one bit per unit type, 0xC2 bytes for ids 0..0x60F. A set bit mutes that type's voiced lines. It is +0x51E of an object at battle data +0x160D48 and lives only as long as the battle data.

| Role | RVA | What it does |
|---|---|---|
| writer, script opcode 0x3AC | 0x1903A0 (sites 0x19041A..0x190437) | sets or clears the bit of the type in an officer slot (slot < 0x90); refuses types above 0x60D at 0x1903E0 |
| writer, script opcode 0x24E | 0x245CB0 (sites 0x245CE0..0x245CFD) | sets or clears the bit of a type id the script names; accepts only ids below 0x96 or 0x96..0x60D (0x245CB7 / 0x245CC5) |
| clear | 0x22468B in 0x224560, 0x224920 in 0x224800 (battle set-up), 0x456762 in 0x456530 | memset of 0xC2 bytes |
| reader | 0x19AE00 (test 0x19B082, distance pick 0x19B0E1) | picks the nearest named, unmuted officer of slots 0..99 to comment on a 1000-KO milestone |
| reader | 0x1907D0 (test 0x19089E) | plays a scripted line for the type in a given slot unless it is muted |
| reader | TrigA50007_UnitDialogue 0x18C3F0 (tests 0x18C43E, 0x18C562) | scripted unit dialogue: the player leaders (team +0x5BC / +0x1F24) and types 0x7C4..0x7CD always pass, any other speaker must be 0..0x60D and unmuted; in Gauntlet a named speaker with parameter +8 = 0 is skipped |

Suspend_CaptureBattle 0x1C5D00 copies battle data +0x1611F4..+0x161328, bitset included, into the suspend blob, so the bitset lands at GD+0xEB9D5..+0xEBA96. On a resumed battle, battle set-up 0x224800 calls 0x244780 (at 0x225888), which restores it from GD+0xEB6A0. The 0xC2 bytes are followed at once by the next field, so the blob has no room for more bits. The bitset is in no other save block.

### Per-type event bitsets

The object at battle data +0x160D48 holds three more per-type bitsets next to the speech-muted one. Each is 0xC2 bytes, so each covers unit types 0..0x60F. Stage scripts set them through the trigger action handler, which passes the object to a small helper per set. The helpers 0x245BF0, 0x245C30 and 0x245C70 start with the same six bytes (`mov eax,edx / cdq / and edx,7`), have one caller each and do no range check.

| Set | Writer (script action, helper) | Readers, indexed by the defeated unit's type | A set bit means |
|---|---|---|---|
| battle data +0x161020 | action 460 (0x191D23 -> 0x245BF0) | 0x199CEE, 0x199DF8, 0x199FB6 in 0x199990; 0x19A2C4 in 0x19A0B0; 0x19A4AC in 0x19A3C0 | no category-6 line (0x199CEE, 0x199DF8) and no defeat announcement |
| battle data +0x1610E2 | action 1300 (0x19290D -> 0x245C30) | 0x199D20 in 0x199990 (killer is a player) | no category-0 line |
| battle data +0x1611A4 | action 470 (0x191D55 -> 0x245C70) | none: only the helper's own read-modify-write, the stage-init memsets and the suspend copies touch it | nothing read |

The battle set-up routines 0x224560, 0x224800 and 0x456530 clear the sets with memsets. 0x224800 and 0x456530 also set byte +0x161086 to 0xC, so types 0x332 and 0x333 never get an announcement. Suspend_CaptureBattle 0x1C5D00 and the restore 0x244780 copy all four sets whole. In the stock stage packs, action 460 has 888 uses naming types 0..1546, action 1300 has 146 uses naming types 3..1461 (always on), action 590 (the speech-muted writer) has 15 uses, and action 470 has none.

A type of 0x610 or more reads and writes the next set: byte (type >> 3) runs past the 0xC2 bytes, so a read of +0x161020 for type 0x89F lands on the +0x1610E2 bit of type 0x28F, and a read of +0x1610E2 lands in the +0x1611A4 set. A mod that adds unit types above 0x60F needs its own bits for these readers and writers.

### The named-officer tests

Two small functions decide whether a unit counts as a named officer. 0x235A60 takes an officer slot record (battle data +0x160 + i x 0x400, type at +0x30); 0x2286E0 takes an army record (0xBCAE10 + a x 0x110, leader type at +0x50). Both read the unit row of the type, record +0x04 (file field f0, the name id), and pass only when the name id is 0x60D or below (test at 0x235A91 / 0x228711, the same 11 bytes `mov eax,0x60D / cmp word [r8],ax / ja`) and the voice set from 0xB240 is 0xC4 or below (0x235A9C / 0x22871C). Name ids 0..0x60D are the officer names; 0x60E..0x76B are the names of non-officer rows. Nothing in either function indexes a table by the name id, so the 0x60D cap is a class test.

0x235A60 has three callers:

| Call | Function | On pass | On fail |
|---|---|---|---|
| 0x1D9FEB | 0x1D9E30, unit defeated | 0x19A5F0(defeated, killer); then, when the killer is player 1 or 2, the officer notice chain 0x1DC3A0 -> 0x1D3FE0 | no defeat event, no announcement |
| 0x19A63F | 0x19A5F0, for the killer | 0x199990: categories 0 and 6 and the killer-named announcement | 0x2286E0(killer's army) -> 0x19A0B0 (announcement for a kill by the AI), else 0x19A3C0 (no killer) |
| 0x1CF3DD | 0x1CF2E0 | score -1000 | score -2000 when army flag bit 1 is set, else 0. The score and a distance order the 0xB4-entry list at battle data +0x97160 (lower is kept first). **Unproven:** the role of that list; reading its users 0x1CF430 / 0x1D2FA0 / 0x1CFE70 would settle it |

0x2286E0 has 14 calls in 13 functions; on fail each does nothing unless noted:

| Call | Function | On pass |
|---|---|---|
| 0x19A67A | 0x19A5F0 | announcement for a kill by the AI (0x19A0B0), else 0x19A3C0 |
| 0x199758 | 0x199720 (events 9 / 0xA) | builds the event record |
| 0x19A713 | 0x19A6B0 (category 2 / 0xD, officer in danger) | event with the army's name, line action 0xC357 |
| 0x19A9F1 | 0x19A9B0 (officer notice, variant not 0) | officer notice event |
| 0x19B071 | 0x19AE00 (1000-KO comment) | the slot stays a candidate |
| 0x19B500 | 0x19B4B0 (category 8, thanks) | event |
| 0x1B628D | 0x1B6200 (per-officer update) | the rest of the function runs (categories 11 / 12); on fail it returns at once |
| 0x1B6A44 | 0x1B6200 (helped-officer loop) | +0x94 timer |
| 0x1B895E | 0x1B8840 (army changes side) | base reset to the base it stands on |
| 0x1B9810 | 0x1B97A0 | result unused |
| 0x1BB048 | 0x1BAC60 (per-slot officer update) | +0xD8 meet timer near a player |
| 0x1C74AA | 0x1C7490 (region check) | army +0x40 added to the region list |
| 0x1D4311 | 0x1D3FE0 (pick an army for a notice) | cost without the 10,000,000 penalty |
| 0x0ECB56 | 0xECAE0 (trigger object) | army-list and distance checks against the players |

A third copy of the name test sits in 0xB290 (test 0xB2C0, four callers). On the defeat path it runs only in Gauntlet, where it picks the defeated type as the category-6 speaker. More inline copies of the tests exist in 0x1903A0, 0x194C90, 0x1B9E80, 0x1C8AD0, 0x1C9BC0, 0x1DC6A0, 0x1DDA30, 0x2C9310, 0x243020, 0x2616F0 and 0x26B2F0. **Unproven:** what each of those does with the result; they were not read.

### The battle speech queue

Spoken lines in battle (the speech box with a face, a name and a subtitle) go through a two-entry queue in the battle message manager, the object whose pointer is at 0xBC2CB0. The queue starts at manager +0x121C8 and is built by 0x19E220: +0 is the current index (0 or 1), followed by 2 entries of 0x23C bytes. After them, +0x47C..+0x4A4 is a separate slot-voice block (built by 0x19E350, keyed by roster index below 0xB4) that holds no unit type.

The producer 0x1863F0 takes the queue, the speaker type, the side, the name text id, the line id and the text. It uses the entry named by queue +0 and refuses when that entry is not free, when bit 1 of voice manager ([0xBC8258]) +0x140 is set, or when 0x49E0C0 reports a voice still playing. Otherwise it fills the entry and sets the state to 1. Offsets below are from queue + index x 0x23C, as the producer writes them:

| Offset | Field | Notes |
|---|---|---|
| +0x04 | state | 0 free, 1 queued, 2 shown, 3 closing |
| +0x08 | timer | |
| +0x0C | speaker unit type | read only at 0x19DF92 and 0x19E12E |
| +0x10 | side (colour) | 0..3 in stock calls |
| +0x14 | speaker name text id | |
| +0x18 | line id | 0x84CA means none |
| +0x1C | byte, timed close | |
| +0x1D | text, 0x220 bytes | copied with strcpy_s |

The consumer is 0x19DF60, called every frame from 0x19D7E0 and 0x19E660. In state 1 it calls 0x2E9200(window, line, type), sets state 2 and, when the line id is 0x84C9 or below (test at 0x19DFE9), plays the voice through 0x26BAD0 (the line's speaker) and 0x49E460. The voice is keyed by the line id alone. In state 2 it waits until no voice window is up, sets state 3 and calls 0x2E9340(window, side, name id, text, ...). State 3 returns to 0 when the voice ends or after 0xB4 ticks.

0x2E9200 is the only use of the speaker type: it picks the speech-box face. It takes the line's own speaker from 0x26BAD0, replaces it with the queued type when that type is 0x89D or below (0x2E9229), reads the emotion from 0x26BC90 (above 5 becomes 0), returns with no face when the speaker is above 0x89D (0x2E9239), gets the face from 0x210100(type, emotion), shows none above 0x3B4 (0x2E9264), and binds texture slot 0x7F3 + face. 0x2E9340 never sees the type. The side indexes a 4-entry local array, and the name id indexes the name-glyph table at [0xBC4D10] + 0x1E + id x 0x2A (21 u16 glyphs per row).

Suspend_CaptureBattle 0x1C5D00 copies 0x524 bytes from queue +0 into the suspend data at GD+0xE55A4 (copy at 0x1C60AF), so the speaker type is saved mid-battle as a plain int. The battle-message restore at 0x19CD77..0x19CD92 copies it back and keeps an entry only in state 1 or 2. Any other entry is reset to type -1, side 3, name -1 and line 0x84CA.

Three paths fill the queue from a unit type:

- Action 50007 (0xC357), TrigA50007_UnitDialogue 0x18C3F0. The action record holds +4 category (0..0xC), +8 a flag, +0xC the speaker type and +0x10 the listener. Past the muted-bit test at 0x18C43E it reads the speaker's unit row; the branch at 0x18C49A for a type above 0x89D reads address 4, so such a type faults there. It takes the name text id from row +4 when that is 0x76B or below (else -1, at 0x18C4C3), gets the line id from 0x2E74B0(category, type, listener) at 0x18C4E2, reads the text through 0x26BDB0 and formats it with 0x2E71A0. In Gauntlet, types 0x7C4..0x7C8 must be the leader, and a named speaker (below 0x96) with record +8 = 0 is skipped. The voice lookup 0x49DD60 at 0x18C589 is not tested, and the push at 0x18C5AD queues the type, side = record +8, the name id, the line and the text.
- The 1000-KO comment, 0x19AE00. Its loop at 0x19B020 scans officer slots 0..99 for living officers of the player's ally group and keeps the nearest one in range that passes the muted-bit tests at 0x19B082 / 0x19B0E1. At 0x19B2CE..0x19B379 it builds a 0xC357 record (category 4, flag 0, the picked slot's type, listener = the player leader; a player's officer becomes 0x7C4 + team index) and posts it through 0x188EC0 (at 0x19B47D), so the comment runs as action 50007 above. Other code that builds 0xC357 records: 0x1998E6, 0x199F24, 0x199F77, 0x19A8B9, 0x19AB1D, 0x19B6EB and 0x19BB3B.
- Action 50005 (0xC355), 0x1907D0, a line for the officer in a given slot. The line id is action record +4. When 0x49DD60 finds no voice for it, the action returns. Otherwise it queues the slot's type, the side from the group table at 0xBCAA64 + group x 0x138, the name id at slot +0x4C (written by 0x21E9B0 from unit row +4) and the line. The immediate 0xC355 appears only in the factory 0x1907C0 and the dispatcher at 0x1931B4, so no code builds 50005 records: they come from trigger data only.

The line lookup 0x2E74B0 refuses a category of 0xD or more (0x2E74D6) and caps the type and listener at 0x89D (0x2E74DF, 0x2E7500). 0x2432B0 maps the player leaders 0x7C2..0x7CD to their sections. The voice set is unit row +8, read through 0xB240 (values below 0xC5, else -1) at 0x2E7528. Only voice sets 0..0x91, 0xA7..0xB3 and 0xB4..0xC4 pass 0x2E7533..0x2E754E; a voice set of 0x92..0xA6 returns line -1 (0x2E79D9) for every category before any table is read. The tables behind the lookup (0x2E7AC0 and 0x2E7BE0, the kind tables at 0xACAE30..0xACAEB8, and the bond and partner data in the character blocks at GD+0x51770 + s x 0x628 for s below 0x96) are keyed by a voice set or a section.

Line -1 gives a speech box with a face, a name and no text: 0x26BDB0 refuses ids above 0x84C9 and returns the static empty string at 0xAC03B8, and the consumer plays no voice for a line above 0x84C9. A mod that lets a new unit type past the muted-bit tests has to give it a voice set inside the accepted bands and its own lines, or every 50007 line for it shows an empty box. A mod that widens only the 1000-KO pick tests (0x19B082 / 0x19B0E1) lets a new type be picked and then dropped by the unchanged test at 0x18C43E, so no comment shows, where stock would have picked the nearest stock officer.

### Battle line categories

The line lookup 0x2E74B0 has exactly three callers (a scan of every `E8 rel32` in the image):

| Call site | Function | Arguments | Purpose |
|---|---|---|---|
| 0x18C4E2 | TrigA50007_UnitDialogue 0x18C3F0 (its only caller is the action dispatcher 0x1931E0) | category = record +4, speaker = record +0xC, listener = record +0x10 | the line of every speech box, all categories |
| 0x199D5C | 0x199990, the officer-defeated announcement (reached from 0x19A5F0) | category 0, the killer's type, listener -1 | repeat check only: the result goes to 0x1C89F0, which tells whether this player had the same line within a time window and so whether category 0 is posted |
| 0x199E2D | 0x199990, Gauntlet branch (mode bit 32, killer not a player) | category 0, the killer's type, listener -1 | the same repeat check for a partner's kill |

0x2E9200 (face) and 0x26BC90 (emotion) read the queued line on the consumer side and do not call the lookup. Every category reaches 0x2E74B0 through an action-50007 record (+4 category, +8 side flag, +0xC speaker, +0x10 listener) that a producer builds inside an event and posts. No producer calls 0x2E74B0 or 0x18C3F0 directly.

TrigA50007 skips the muted test for a speaker equal to the team's leader field (team +0x5BC or +0x1F24, tests 0x18C419 / 0x18C422) and for 0x7C4..0x7CD (`lea eax,[r8-0x7C4] ; cmp eax,9` at 0x18C42B). Inside the lookup, 0x2E74F9 calls 0x2432B0(team, type). For 0x7C4 + i it returns the section in the player's character slot i, team + i x 0xF0 + 0xF8, or +0xFC when that value is 0x91..0x95 (0x2432EF..0x24333F). A team-member speaker therefore gets the lines of the character being played.

| Category | Producer | Event | Speaker in the record |
|---|---|---|---|
| 0 | 0x199990 | a player defeats an officer. The killer's type must be team +0x5BC / +0x1F24 (0x199C7C..0x199C9C), the defeated type's bits at battle data +0x1610E2 (0x199D20, action 1300) and +0x161020 (action 460) must be clear, and the repeat check must pass (0x199D65) | the killer's type |
| 1 | 0x19AE00 | the player's KO total crosses a multiple of 1000 and no named ally is in range (below); not Gauntlet | 0x7C4 + team +0x5A0, the active character (0x19B405..0x19B417: +4 = 1, +8 = 0, +0x10 = -1) |
| 2 | 0x1B7030 -> 0x19A6B0(officer, 2) | an allied officer's health reaches danger | that officer |
| 3 | 0x19B780 | an enemy officer meets a player who plays his own character | the enemy (the player is the listener) |
| 4 | 0x19AE00 | the same 1000-KO step, with the nearest named ally in range commenting (0x19B2E9..0x19B379) | the ally's type, or 0x7C4 / 0x7C9 + index when that slot is a player's |
| 5, 9, 10 | 0x19B780 | an enemy officer meets or challenges the player, and the reply | the enemy for 5 and 9; not traced for 10 |
| 6 | 0x199990; Battle_OnKill_Rewards 0x1DDA30 -> 0x19BAA0 | the defeated officer's last line | the defeated officer |
| 7 | 0x19AE00 (0x19B42A), Gauntlet | a 100-KO step: a random partner praises the player | the partner, 0x7C4 + i |
| 8 | 0x1B6200 -> 0x19B4B0 | an officer the player helped thanks him | that officer |
| 11, 12 | 0x1B6200 (0x1B66DA) | an enemy officer below 51 % health near the player | the enemy |

The player speaks only in categories 0 and 1, and in Gauntlet's random pick (0x19B392..0x19B3EA posts category 1 when the pick is the active character, else 4). Category 7 also appears outside Gauntlet: a live trace at 0x18C4E7 in a Free Mode story battle (scenario 338, mode bit 32 clear) caught two category-7 lines from allied officers (types 122 and 127, "Good work!" and "Good work.") with listener 0x7C4. Their producer is not traced.

### The KO count and the 1000-KO comment

Player side p's record is team + p x 0x1968. Character slot i sits at + i x 0xF0, with the section at +0xF8 and the KO count, a u32, at +0x118. 0x23EEE0(side, index) runs once per KO credited to a player (called from Battle_OnKill_Rewards at 0x1DE202):

1. total = the sum of +0x118 over slots 0..2 (0..4 in Gauntlet), 0x23EF06..0x23EF45;
2. it raises one slot's count, capped at 999,999 (0x23EF6C..0x23EF91);
3. when (total + 1) / 100 differs from total / 100, it calls 0x19AE00(side, the new multiple of 100) at 0x23F075. This is the only call of 0x19AE00.

0x19AE00 runs the ally search only when its argument is a multiple of 1000 (0x19AF54) and then posts category 1 or 4. It assumes the game thread and a spawned player. It reads team +0x5B8 (the player's roster id), looks the actor up through 0x33650 and calls `[rdx+0xF8]` on the result with no null test (0x19AE80..0x19AED2), so it faults when called before the player's actor exists, for example at Battle_Setup. It allocates the event from [0xBC2CB0] +0x126F8 (vtable +0x28, 0x19B1FF) and links it into the list at [0xBC2CB0] +0x20 (0x188EC0, called at 0x19B47D), with no lock on either.

Checked in game (Free Mode, scenario 129, which has no named officer in the player's army): with the active slot's +0x118 set so that the total was 999, the next KO posted category 1, speaker 0x7C4 (1988), listener -1. For a section-107 player the line was 0x1B2C (107 x 0x41 + 1, voice set 107), its voice played, and queue entry 0 went from state 2 to 3 to 0 in about 4.3 seconds.

### Which allies count for the 1000-KO comment

The loop at 0x19B020 in 0x19AE00 runs k = 0..99 over officer slots 0xBCAE10 + k x 0x110. Slots 100..143 are never looked at. A slot counts only when every test passes:

| Test | Site | Condition |
|---|---|---|
| 1 | 0x19B035 | army +0x48 below 3 |
| 2 | 0x19B042 | (+0x60 & 7) == 0. Bit 0 is "not on the field yet" (placement +0x14); bits 1 and 2 appear to mean gone |
| 3 | 0x19B04D | +0x64 bit 4 clear, the player-slot bit (a player's slot reads 0x811, other slots 0x801) |
| 4 | 0x19B05D | army record +4 ([0xBCAA64 + army x 0x138]) == 0: the player's own army only. Allied third armies never count |
| 5 | 0x19B071 | 0x2286E0(slot) true: unit row u16 +0 at most 0x60D and 0xB240(type) at most 0xC4 |
| 6 | 0x19B082 / 0x19B0E1 | type +0x50 at most 0x95 (0x96..0x60D skip later, higher types at once) |
| 7 | 0x19B0A9 | the type's bit in the speech-muted bitset is clear |
| 8 | 0x19B0E9 / 0x19B0EE | xz distance to the player's actor at most 2000.0 (float at 0xAE0774) and below the best so far (which starts at 3001.0, 0xAE078C). The nearest slot wins |

A hit gives category 4 (speaker chosen at 0x19B2CE..0x19B379). No hit (the best slot stays 0x90) gives category 1 (0x19B3EF..0x19B41E). The Gauntlet branch is at 0x19B381.

The player's own team never counts. 0x1B8A20 builds the player's placement (unit 0x7C2 / 0x7C3) into one officer slot and adds the team members to it as unit records of type 0x7C4 + i, so they are not officer slots, and the player's slot fails tests 3 and 6. The team matters in one way. In Story and Free (setup mode 1 or below; 0x238D59..0x238DFC in 0x238CB0), every army-0 placement with a unit of 0x95 or below whose character is in a player's team (0x242710 compares the three team sections at +0xF8) is recast to its alternate unit, placement +0x2C. In scenario 338 the alternates are 492, 972 and 1418, all above 0x95, so the recast officers then fail test 6.

Story allies often walk to the player, so category 1 is rare in story battles. Of the 178 stock story and side scenarios, 85 give an army-0 named officer an action-220 order whose target is slot 0, slot 1 or 0x78 (the player), and 106 have a named ally within 2,000 units of the player's start. Scenario 129 "Speed is of the Essence" has only the two player placements in army 0 and no action 250 or 280. In scenario 338, slots 2, 3 and 4 (Zuo Ci, Benkei, Ryu Hayabusa) close in from about 2,000 to 340..450 units while the player stands still.

### Slot flag 0x200: has met the player

0x1B6200 is the per-slot officer and player proximity pass, and also the producer of categories 8, 11 and 12. It runs for a slot only when (+0x60 & 0xF) == 0, +0x64 bit 4 is clear and bit 0 is set, and 0x2286E0 passes. At 0x1B6308 it skips a slot whose +0x60 already has 0x200, so the block runs once per slot. Otherwise:

- a hostile slot (the player's army bit in army record +0xC) tests each player with 0xEBE20(AI record, player slot), sets +0x60 |= 0x200 at 0x1B635F and runs the encounter speech 0x19B780 (categories 3, 5, 9);
- an allied slot, only when +0xB8 is 0, tests each player with 0xEBFB0(AI record, player slot) and sets +0x60 |= 0x200 at 0x1B65AF. 0xEBFB0 needs both AI records active (+0x90 bit 0) and in the same or a connected region (region links at battle data +0x9E020), then 0xEBD50 and an xz distance test.

These are the only two `or [..+0x60],0x200` sites in .text. Actions 550 and 1270 set 0x80200 separately. So 0x200 is set once an officer is already near the player. It records the meeting; what makes allies follow is their AI kind and action-220 orders (Orders, below).

### The post-battle ally list (team +0x1518)

0x1C0270 (only caller 0x1C0920) runs once per battle under a mode test. For every slot of the side-0 ally group whose type is named (below 0x96, test 0x1C03B3) and whose flags & 7 is 0, it appends the type to the 20-entry list at team +0x1518 (store 0x1C03D8). A twin list at team +0x1568 is written by 0x21E9B0 (store 0x21EC6A). The resets are 0x239FC0 and 0x23A710; the copy 0x23BBE0 / 0x23AC30 covers +0x1568..+0x15B4 only.

Both consumers, 0x302570 and 0x3036B0, read the list through a pointer 0x50 bytes below the +0x1568 list (`[r - 0x50]`), so a search for +0x1518 does not find them. They use the +0x1518 list for stage ids 200..409 and the +0x1568 list otherwise. 0x302570 looks up each entry's character block and recruited flag and then only compares entries with its bond-partner loop over 0..0x90. 0x3036B0 ends its loop at the first entry above 0x90 (`cmp esi,0x90; ja` at 0x303781, which also catches the -1 end marker). Both are called only from 0x3014E0, the post-battle bond and results builder (callers 0x2E6FC8, 0x44F8D3). A mod that lets sections past 0x95 into this list must widen 0x303781 first: as stock stands, one such entry ends the loop and every stock entry after it is lost.

### Gauntlet officer drops

In the Gauntlet branch of Ko_RollDrop 0x1DC6A0 (mode bit 32), a named victim can drop kind 0x26 (parameter section + 0x100), kind 0x13 (parameter = section), 0xC, 0x17 or 0xF. 0x1DE8A0 turns the roster drop (+0x14 kind, +0x16 parameter) into a pickup actor, and Item_ApplyPickup 0x45940 applies it:

| Kind | Item type | Effect | Bound |
|---|---|---|---|
| 0x13 | 0x10 | sworn-ally token: byte team + side x 0x1968 + 0x1848 + section += 1, cap 99, then a GetItem notice of type 1 | `section < 0x96` at 0x45FAE |
| 0x26 | 0x12 | officer material: byte team + side x 0x1968 + 0x1648 + material id += 1, cap 99; 0x1AF950 queues a material notice (GetItem type 0, text 0x3DB5 + id) | none at the write; the notice accepts ids below 0x200 |

Material ids 0x100..0x190 are the per-officer materials of sections 0..0x90 (game-data item 18 rows 256..400, class 4); rows 0xFF and 0x191..0x1FF are empty. The Gauntlet result step 0x42EF50 adds the 0x200-byte material array to the material inventory (bound < 0x200).

The token counters (team +0x1848, 0x96 bytes per side) are read by 0x23D87C (any of 0..0x90 non-zero), 0x42E92F (section 0x8D only), 0x42F98B (the Gauntlet result, which adds each count of 0..0x90 into the 150-byte bond-item table at GD+0x369308; on a typical save read in battle, all 150 bytes were 0) and CUnlimitedBattleResultRelationWin vf6 0x451262 (loop below 0x96). They are reset at 0x239FC0 and 0x23FAC0. CUnlimitedGetItemWindow vf11 0x428880 shows a type-1 notice as "Sworn Ally with %s" (text 0x2B2) for arguments up to 0x90 and skips larger ones.

For a victim above 0x95 the stock code gives kind 0x26 parameter 0xFF (one empty material row) and kind 0x13 parameter -1, which 0x45FAE refuses. Ko_RollDrop returns at once for a victim of the player's own force, and stock Gauntlet enemies are all sections 0..0x90, so stock never reaches either case.

0x1CA59A in the preload routine 0x1C9BC0 is a stock aliasing case: for a type above 0x60D it sets a flag byte at side x 0x89E + type (0x1CA5AD), so a type above 0x89D marks an entry of the next side or a byte past the end.

A mod that adds sections past 0x95 has to widen the named and officer-band compares together and leave the generic-band ones as they are, because a new officer must take the named branch.

The roster is 180 rows of 0x1C at battle data +0x97160 (side at +0x97164), indexed by unit id (`id < 0xB4`), not by officer slot.

## Officer slots and unit records

Officer slots: 144 (0x90) records of 0x110 at RVA 0xBCAE10, built by StaticInit_SpawnRecords 0x9BF0. Battle_Setup 0x224800 fills all 144 from the stage data (stage +0xED87C + i x 0x6C). Each slot's member list (+0xF8, count +0x104, capacity +0x100) holds at most 10 unit-record ids, terminated by 0x25C. Scenario section 1 has exactly 120 placements of 0x84 bytes (Scn_LoadLayout 0x237E40); slots 120..143 are the 24 bases (Scn_InitBases 0x21FDF0). Every read of a slot goes through an inlined check `slot < 0x90 ? &table[slot] : (T*)field_offset`, so an index of 0x90 or more faults near address 0 instead of running past the table. The value 0x90 means "no slot". Slot +0x74 is the officer's effective level: the base level +0x70 comes from scenario unit byte +0x65 (ScnUnit_LoadRecord 0x228451), and Base_TickLevel (entry 0x1B7C70, store at 0x1B7E5A) adds or removes timed modifiers. Officer flag bit 14 is set by the hit handler (0xC8640, at 0xC87DC) when the officer is hit by the other side.

Unit records: 604 records of 0x400 at battle data +0x160. +0 position, +0x2C squad kind, +0x50 officer slot, +0x54 current region, +0x60 flags. The squad kind indexes a static 37 x 0x180 table (0x243660) without a bound, so stage data must keep kind below 37.

Unit record +0x30 is the unit type. Its only store is 0x1D97A5 in 0x1D9600 (record j at battle data +0x160 + j x 0x400). 0x1B8A20 passes the placement's unit list (placement +0x34, see [15-scripts-and-events.md](15-scripts-and-events.md)) to 0x1D9600: pair 0, the officer, at 0x1B8E09, and the escorts at 0x1B8FF8 / 0x1B90D5. The type is clamped to 0x89D twice (0x1D970C, 0x1D9783) and comes from the placement, never from the slot; slot +0x50 is set from the first record's +0x30 (cap at 0x1B91C8). 0x1D1290 writes roster +0x10 at 0x1D14D9 and sets roster +0x18 to 0xFF for officers (0x1D13BC, stored at 0x1D14E8; only Gauntlet slot 2 takes placement +0x1C instead, 0x1D1471..0x1D1486), so CreateUnitActor 0x39D60 takes its officer branch (`cmp byte [rsp+0xa8],4 ; ja` at 0x39FEB).

The real per-unit-type list for a battle is at battle data +0x16BF50 (capacity +0x16BF58 = 0x89E, count +0x16BF5C, inline storage +0x16BF68 of 0x89E x 4 bytes). 0x224070 sets it up and Battle_CollectModelKeys 0x21E100 fills it during Battle_Setup; 0x2263B0 and 0x226580 read it. The neighbouring array at battle data +0x16E1E8 (0x89E records of 0x10, CMission vtable) is only constructed and destroyed by iterators; no code indexes it by unit id.

## Squads and tactics

Two separate group systems exist.

AI groups: 0x90 records of 0xB0 at AI manager +0, one per officer slot. +0x90 bit 0 = active, +0x9B = region. AI_ManagerTick visits each group once every 124 frames from a round-robin list.

Unit groups: 128 records of 0x128 at world +0xA8, five member slots each. In Gauntlet, group[0] (the first field) is always a tactic id (0..0xFF, with 0xFD..0xFF as special values), or -1 for a free group. It is never a leader section. Only Group_SetLeader 0x93340 writes it (and the group constructor, with -1). Its callers write:

- Player_GauntletPickLeader 0x7C9A0: team +0x1628 + choice x 4 (choice < 3), one of the three saved tactics;
- Group_ResetForMember 0x94070: the tactic loaded from team +0x1628;
- 0x94290 / 0x94560 (enemy groups): `rand % 0x3D`, a stock tactic 0..60.

Member slots (+0x24) hold officer record ids below 0x25C. Roster_FindByMember 0x94950 skips groups whose group[0] is 0x100 or more (other than 0xFD..0xFF).

All three allocators (Group_ResetForMember 0x94070 for the player, 0x94290 and 0x94560 for enemy groups) first call Roster_FindByMember. If that finds no group they walk the 128 records for a free one (group[0] of 0x100 or more and not 0xFD..0xFF; -1 after construction). When all 128 are taken they return at once: no group is set up, Group_SetLeader is not called, and the unit has no group. Group_IndexOfUnit 0x949C0 then returns -1, and its callers (0x2AAF0, 0x7C9A0) skip the unit. Nothing is overwritten.

The tactic table is file 14283, loaded by GauntletTactics_Load 0x2643A0 to game data +0x35B700. It copies both parts with the file's own sizes and no cap.

| Part | Rows x size | Contents |
|---|---|---|
| 0 | 256 x 0xA6 | tactic records; s16 +0 = row index = tactic id. +0x02 five formation slots (2 x s16 each); +0x16 five slot entries of 0xC; +0x52 five x 10 per-slot stat factors; +0x98 s16 kind 0..2 (-1 unused); +0x9A three (kind, value) s16 bonus pairs |
| 1 | 128 x 0x22 | per-slot ability records, s16 +0 = row id (see below) |

Rows 0..79 are used in stock data and rows 80..255 are placeholders (+0x98 = -1).

A tactic points to a part-1 row through its record +0x86, indexed from the slot entry (+0x16 + slot x 0xC), read by the getters 0x2ACF0 and 0x90E50. A part-1 row holds +0 id, +2 the duration in seconds (read by the hit handler 0xA4E40), +4 a second duration read only for kind 0x22 (0x919B0), three effect entries of 8 bytes from +6 (kind s16 at +6 + 8k, values at +8 + 8k and +0xA + 8k) and an s16 at +0x1E. The consumers run only in Gauntlet (mode bit 32): 0x95FE0 takes the largest kind-9 value over four unit lists, 0x95F20 returns the kind-0xC value, and 0x91440 / 0x919B0 are stat code. The Gauntlet progress block at game data +0x3692B8 holds 256 x u16 tactic EXP at +0xEC (one per tactic). Readers include Unit_GetDuelRec 0x2ACB0 (index group[0]), Member_RebuildStats, CharBonus_Value 0x265480 (bonus pairs scaled by tactic level) and the tactic list windows.

## The two AI systems

AI_UpdateAll 0x129AA0 loops over the 180 AI entries. In Gauntlet it calls AI_UpdateUnitBT 0x12A2E0; everywhere else (Story, Free, Duel) it calls AI_UpdateUnitClassic 0x129DF0. AI_MgrCreate 0x150F50 only allocates the behaviour-tree manager under mode bit 32.

### Classic state machine

Per-unit AI entry: AI manager +0x22800 + id x 0x1F0 (180 entries). In Duel layouts (mode byte +7 bit 0) the engine uses Duel AI manager + id x 0x360 instead.

| Offset | Meaning |
|---|---|
| +0x50 | position |
| +0x7C | group state |
| +0x80 | action word (copied to actor +0x100) |
| +0x98 | unit slot |
| +0xA0 | group / unit pointer |
| +0xA8 | state id |
| +0xB0 | target record |
| +0xE8 | stun timer |
| +0xEC | turn limit (2 pi = unset) |
| +0xF8 | flags; bit 0 active, bit 11 "action done" |
| +0xFC | region byte |
| +0xFE | class / rank byte |
| +0xFF | AI class used by state 34 |
| +0x100 | level 0..15 |
| +0x1CC..+0x1D8 | tree indices (interrupt, search, non-combat, combat) |
| +0x1EF | weight byte for the density tree |

Each frame AI_UpdateUnitClassic releases dead units, counts down the stun timer, refreshes perception and the target, then runs the state machine on +0xA8. State 0x74 (116) means "no override / stay". The current state's decide handler returns the next state; the execute handler then runs and sets +0xF8 bit 11 when done.

| States | Decide table | Execute table |
|---|---|---|
| 0..50 | 0xA5C680 | 0xA5C4E0 |
| 51..104 | 0xA5C180 | 0xA5C330 |

105 states exist. The code accepts 0x33..0x73 for the second pair, but entries 0x69 and up read into the next table. Real deciders are states 0, 34, 51, 52, 74, 80 and 94. State 34 picks the engage state from ai +0xFF: 0 / 5 / 6 / 9 / 10 go to 52, 1 to 74, 7 / 11 to 80.

Action words come as bit pairs n and n + 27 (request and edge): 0x8000001 attack, 0x10000002 second attack button, 0x20000004 musou, and others. AI_PickEngageAction 0xF11A0 rolls engage actions from the rank table at AI manager +0x648D8 (row = (rank x 4 + tier) x 0x10, tier = level / 5 capped at 3). It caps simultaneous attackers per target with a list on the target record (+0x30, count +0x3C, capacity +0x38; the tree version refuses at 8).

The AI level comes from AI data: file 14128 gives an s16 range at +0x64A / +0x64C and the row is low + (high - low) x skill / 14, so there are 15 levels. AI_LoadData 0x14E760 (called from 0x1BD52A) loads files 14120..14125, 14127, 14128, 14294 and 14295 into fixed slots of the AI object at 0xBC2BD0 and copies pack entries 0x372C / 0x372D / 0x37D6 by file size, so an enlarged pack overruns those slots. File 14126 is not loaded there.

| File | Destination in the AI object |
|---|---|
| 14120, 14122 | Heap buffers at +0x628 / +0x630, sized from the file table |
| 14121 | +0x678 (32 bytes) |
| 14123 | +0x698 (40 bytes) |
| 14124 (pack) | +0x1214, +0x125C, +0x129C, +0x135F + k x 0x2C0, +0x355E, +0x365E |
| 14125 | +0x2EDF and +0x317E (32 x 0x21) |
| 14127 | +0x6C0 (0xB54 bytes), per-unit AI parameters read by AiData_UnitParam 0x14F8F0 (11 call sites) |
| 14128 | +0x638 (64 bytes) |
| 14294 | +0x3A1E |
| 14295 | Heap buffer at +0x43E0, plus +0x43E8..+0x4411 |

Readers through the global: the AI module 0x109D50..0x10ECA0 plus 0x13A7C0, 0x146F30 and 0x14D860 read the 14128 fields, 0x10ABC0 the 14125 records, AI_ActionWeights 0x14DED0 the 14124 blocks, 0x10E630, 0x10E8B0 and 0x146F30 the 14124 data, and 0x1BE360 frees the two heap buffers. The input sequences are read by 0x14F590 (14121 at +0x678: 16 (first, count) pairs into the 14120 buffer of 25 steps) and 0x14F6B0 (14123 at +0x698: 20 pairs into the 14122 buffer of 100 steps); 14295 by 0x14F7D0. A step is 12 bytes: u32 buttons, u32 control flags, an s16 with no reader found and an s16 motion to wait for. Steps are copied into the AI record's step list (+0x10C + i x 0xC, count at +0x1B8) and played by 0x10CA50 for Duel units and 0x138960 for Gauntlet tree nodes. In Duel, 0x1C0A0B calls 0x10DC90 and 0x10DEA0, whose order handlers (table 0xA5C0F8) turn the weight index from 0x14DED0 into a sequence. So 14120-14123 are live data for Duel units and Gauntlet nodes. File 14125 holds a 21-row table of 0x21-byte rows from +0x317F (read by 0x10ABC0); the block at +0x365E read by 0x14DED0 is 14124 entry 14, not 14125. The only 14294 field read through the global is +0x43FD + officer index, the per-officer count of queued command steps (0x143D00 and three others). 14128 also has fields at +0x63E, +0x654 / +0x656 and the command-queue delay at +0x658 / +0x65A.

AI officers fight through the same controls as a player. The AI writes a 64-bit command word at ai +0x80 (command c is bit c, the held copy bit c + 27), with up to four queued presses at ai +0x310 popped by 0x10DEA0. AI_ApplyToUnit (0x12C980) copies the word to unit +0x100 every frame, with steering from ai +0xEC / +0xF4. The unit then picks moves through the same from-field pickers as a player, so a new character's moveset needs no AI-specific data. AI code requests an action directly only to reset to action 0. The classic states are tabled by the command they press (X, Y, A, B, RB, LB, Back and the AI-only commands 16-18). State 69, the officer one-on-one standoff set up by state 68, presses command 9 when it cannot close in, which starts attack row 203.

### Behaviour trees (Gauntlet)

BT_LoadTrees 0x134830 loads archive entry 14293 (trees), 14296 (AI type table) and 14297 (per-officer overrides).

- Entry 14293: a 30-byte link remap at +0x14, then at +0x34 a count (23) and (offset, size) per tree. A tree is an array of 0x2C-byte nodes: +0 index, +1 category, +2 parent, +3 first child, +4 next sibling (0xFF = none), +5 subtype, +8 s32 parameter, +0xC 32-byte Shift-JIS name.
- Entry 14296: 128 rows of 5 s8 (type id, interrupt, search, non-combat, combat link); -1 = unused.
- Entry 14297: 5 x 9 bytes of overrides; a value above 29 means "use the type row".

BT_AssignUnitTrees 0x1080B0 reads the unit type's +0x27 byte and stores the four tree indices in the AI entry. Node return codes are 0 fail, 1 success, 2 running, 3 abort, 4 success-stop, 5 running-stop.

The loader fixes the tree count at 23 (0x1349FD), the type count at 128 (0x134A4F) and the override count at five (0x134ADD). File 14296 has type ids 0..127 in order. The four override comparisons at 0x1082C0, 0x1082EF, 0x108310 and 0x10833B use an unsigned maximum of 29.

**Factory and stock usage.** The executable contains 193 distinct RTTI names beginning with `CAlgBT`, including base classes. BT_CreateNode (0x134C20) and its 13 category helpers reference 188 distinct `CAlgBT` types through their virtual tables. This count does not establish that all 188 occur in stock play.

File 14293 contains 673 nodes across 23 trees, ranging from 2 to 65 nodes per tree. The 30 remap bytes cover all 23 tree indices. Each node index equals its position in the tree. The three link bytes are either 0xFF or local indices. Validate links and reject cycles before loading edited trees.

In isolated x64 emulation with a substitute allocator, the factory constructed all 673 stock records. The 172 distinct (category, byte +5) combinations produced **115 distinct classes**. For example, all 117 category-2 nodes yielded `CAlgBTSequenceNoResume`. Every constructed node received the source dword at +8 in its object field +0xC. Use known combinations when editing, since a failed construction can leave the loader without a valid node.

### Orders

Orders sit in command records at AI manager +0x5B5D0 (order at +0x18). The accept routine at 0xF0990 allows values up to 0x19. AI_SetGroupState 0xEB490 maps state 0x14 to 0x1A, and the setter table entry for 0x1A is empty, so order 0x14 calls address 0 (0xECCD0 / 0xEE110). Stage and event scripts must never issue AI order 0x14.

Order targets 0x78..0x8F name bases 0..23. Squad_MarchCheck 0x114130 re-plans a squad farther than 3,000 units from a base goal, and for other goals farther than 8,000 units.

The spawn AI kind is placement +0x10, clamped to 0..8, stored at AI officer record [0xBC2BC0] + n x 0xB0 + 0x78 by 0x1B8A20. Kinds 3 and 4 also call 0xEB7C0, which sets the home point (+0x10..+0x1C, region +0x9C) to the spawn point. The per-frame dispatcher 0xEF4E0 calls the handler table at 0xA5C820 indexed by +0x78. Action 220 rewrites +0x78 and the target slot +0x6C later (see [15-scripts-and-events.md](15-scripts-and-events.md)).

| Kind | Handler | Behaviour |
|---|---|---|
| 0 | 0xEAF20 | |
| 1 | 0xEF9F0 | goes to its target officer's region (+0x6C), else its target region (+0x98), else the nearest key officer of a hostile army |
| 2 | 0xF0080 | |
| 3 | 0xF0210 | follows +0x6C while that officer is set and alive, else state 5 (to the target region or home) |
| 4 | 0xF0370 | state 5 |
| 5 | 0xF0440 | |
| 6 | 0xF04A0 | |
| 7, 8 | 0xED6C0 | |

## Spatial grids

The AI and movement code use several grids over the 128,000 x 128,000 map:

| Grid | Cell | Where | Built by |
|---|---|---|---|
| Area grid | 1000 units, 128 x 128, 8 bytes per cell | battle data +0xF1020 | MapGrid_LoadCells 0x2295C0 from the map header |
| Unit density | 1000 units, 128 x 128 bytes (saturating counts) | AI manager +0x573F8 | AI_ManagerTick 0x153AF0 every 60 frames from the 604 unit move records, skipping the two player leaders |
| AI density tree | 4000 / 1000 / 500 / 250 units by level | tree +0x10EC level, 180 nodes | AIDensity_Rebuild 0x14FDF0, a binary tree keyed (x / s) x 1000 + (z / s) with per-side weights |
| Fine nav grid | 250 units, 512 x 512 bitmaps (0x8000 bytes each) | AI path context | 0x11AA00; used by AI_FindTargetSpiral 0x149AC0 and the step-point search |
| Path grid | 1000 / 500 / 250 units | AI manager +0x5FF00 | read by AI_SoldierFollowRange 0x109880 |

Regions (128 records at battle data +0x9E020, 0xA60 each) are the AI's coarse navigation graph. Region_NextHop 0x11B3A0 picks the next region from all-pairs route tables that Region_BuildRoutes 0x1B1BC0 rebuilds at every battle load (details in file 14). The AI caches per-group routes in 64 records of 0x300 at AI manager +0x5ECD0.

The unit move records are AI manager +0x6300 + id x 0xC0 (604 records): +0xA0 bit 0 active, +0x20 move target, +0x88 state. UnitMove_TickAll 0x1D4920 runs UnitMove_Tick 0x1D4B30 for all 604 ids, outside mode bits 0x5800000. UnitMove_Step 0x1D6870 walks toward the target at the squad kind's speed and treats area cell byte 5 as blocked. These records are per stage unit id, so a stage needs more than 604 unit ids before they overflow.

## Spawning

1. Battle_Setup 0x224800 fills the 144 officer slots and the 604 unit records from the stage and scenario data.
2. Unit_Spawn 0x39D60 builds an actor for a battle slot when the unit comes on the field. Unit_InitNormal 0x38C50 picks the body from f3 (playable bodies go through the costume path, which reads an override table of 0x96 rows) and the moveset from f4. In Gauntlet a roster byte +0x18 below 5 picks one of five soldier templates instead.
3. Officers send soldiers out through 0x1B7450, called from Officer_ReinforceTick 0x1B7900 and OfficerSlot_SquadSweep 0x1B7E70 when a slot's spawn bits are still clear.
4. 0x1D9600 spawns a whole group in formation; its count is capped at 0x90.

Formations come from files 39 and 40, read at boot by Formation_LoadTables 0x228900 into a static array of 12 records of 0xA0 at RVA 0xC76E30 (Formation_Get 0x228850). Each record has 10 x offsets (s32, +0x00) and 10 z offsets (s32, +0x28) in units of 100, clamped to -30..30, then 10 slot values at +0x50 (s32; a value of 6 or more becomes -1, and records from file 39 get -1 throughout), then +0x78..+0x9F copied raw. All four Formation_Get callers (0x1D9600, 0x112950, 0x1BA6B0, 0x1BA2A0) read only the x and z offsets, and nothing else addresses the table, so the slot values are written but never used. File 39 fills records 0..2 and file 40 fills records 3 onward with no count check, so file 40 must have at most 9 rows.

Every 6 frames one of 20 formation-guard records (0x24 bytes at AI manager +0x3C040) is reset to defaults. Each record holds four u16 triples (0x25C, 0xB4, 0x1E) at +0x00..+0x17 and an "active" qword at +0x1C. A scan of every instruction addressing +0x3C040..+0x3C30F (22 sites) finds only the constructor, destructor, suspend save and restore, the 6-frame reset (only when +0x1C is non-zero) and AI state 41, which writes the same defaults. No code reads the triples or sets +0x1C, so an AI slot of 180 cannot collide with the 0xB4 there.

## Mounts and horses

Mount_Call 0x69E90 is the shared input step (vf7) of every controllable actor class. A player unit calls when input bit 10 is held and the mode allows it. The unit must be inside the map, and the region under it must have its "mounts allowed" byte set (region record +0xA51, from byte 4 of the 5-byte region row in the map header). Then:

- if the unit's own mount (actor +0x4B8, an animal slot below 100) exists and is free, the engine calls it back by writing the rider's id into the animal AI record (AI manager +0x38500 + slot x 0x80);
- otherwise, on foot with no mount slot held, it spawns a new mount beside the unit. The kind comes from team +0x1624: 0 -> kind 8, 1 -> 7 (horses), 2 -> 0xD (bear), 3 -> 9 (elephant).

Animal_Alloc 0x336F0 hands out the 100 animal slots. It accepts character ids below 0x96, 0x96..0x60D, and the horse ids 0x7C2..0x7C3. It first reuses a free slot that already holds the same character, else takes the first empty one, and returns unit number 0xB4 + slot. Kinds 0..8 build CActHorse, 9 and 13 CActElephant, 14 CActFalcon; kinds 10..12 and 15 have no animal class and Animal_Alloc builds nothing for them. All built animals get a reins attachment at +0x490.

The mount kind comes from unit table field f19 (record +0x28, read by 0x1D0FB0; 0xFF = none) or from the team choice (0x23E880). Mount_Spawn 0x3C220 stores the kind at actor +0x4EC and sets the actor class at +0x1D8: 0x14 for kind 9, 9 for 10, 8 for 11, 10 for 12, 0x15 for 13, 0x16 for 14, 0x13 otherwise. So kinds 0..8 are horses (class 0x13), 9 and 13 elephants (0x14 / 0x15) and 14 the falcon (0x16, also spawned directly at 0xAAC60). The model per kind is CAllAnimalData (entry 32 item 6) field f6 at game data +0xA47D4 + kind x 0x20 (read at 0x3A5D0): kinds 0..15 give models 140..154, then 140. The moveset is 0xAC for kinds 0..8, else kind + 0xA4. Stock unit table f19 values: 0 (820 rows), 1 (451), 2 (143), 3 (91), 4 (346), 5..8 (1-2 rows each), 9 (rows 41 and 59), 0xFF (347).

The nine horse kinds form three tiers in CAllAnimalData: kinds 0..4 share one stat set (200, 90, 160, 10, 180, 10) and differ in f7 (0..4), kinds 5 and 6 a better set (220, 90, 160, 20, 190) with f8 = 0 / 1, and kinds 7 and 8 the best (260, 90, 160, 100, 200); f10 is 3000 for kinds 0..4 and 10000 for 5..8. Team choices 0 and 1 give kinds 8 and 7. The animal AI record index is actor +0x60 - 0xB4. Animal_SpawnRiderless 0x3A8C0 places riderless mounts for stage set-up and event scenes.

Riding links: rider +0x390 = mount, mount +0x3A0 = rider. Actor +0x2E8 is the paired-attack partner. Mount type byte +0x4EC: 7 and 8 use a 210-unit body ellipse, the rest 160; 9 can stand riderless. Mount movesets must keep motion ids 5, 0x14B and 0x1CE.

An AI record's mount index ai +0x102 is reset to 100 (none) at 0x125F48 and set by AI_LinkOwnAnimal 0x126BC0. That routine reads the roster type T of the AI's unit and accepts it only when T <= 0x95 (0x126C25), T - 0x96 <= 0x577 (0x126C35) or T is 0x7C2 / 0x7C3. It then scans the 100 animals for owner u16 +0x4EA == T and writes ai +0x102 only on a match. The owner is written only for rider types below 0x60E or 0x7C2 / 0x7C3 (Animal_Alloc at 0x33722 / 0x33730, Mount_Spawn at 0x3C2E8); 0x89E marks a free animal. Every reader of +0x4EA only compares it, none indexes a table with it. The AI claim of its own horse (0x12B3D0, test 0x12B532), the spawn mount 0x1D0FB0 (test 0x1D116C) and the horse visibility flags 0x18F6C0 (test 0x18F91C) use the same bands.

The owner value has one source. Animal_Alloc has a single caller, 0x3C25E in Mount_Spawn 0x3C220 (ecx = kind, edx = owner). Mount_Spawn has two callers: 0x3A8E5 passes 0x89E (an ownerless animal), and 0x3A5F8 in 0x3A5D0 passes entity +0x54 of the rider. Unit_Spawn 0x39D60 writes entity +0x54 from roster +0x97170 + slot x 0x1C, the same field the officer-like tests read, through 0x38A90 or 0x38C50; only the player branch 0x38170 (side below 2) writes the player type from team +0x5BC / +0x1F24 instead. Mount_Spawn stores that edx as the owner +0x4EA (0x3C2F0), and AI_LinkOwnAnimal (entry 0x126BC0, load at 0x126C89 and compare at 0x126C8C) and 0x12B3D0 compare it with the roster type, so for an AI rider the owner equals its roster type. **Unproven:** that no later writer (a transform or costume path, for example) changes entity +0x54 of a unit. A live read of entity +0x54 against roster +0x10 would settle it.

Mount_PlaceCalledAnimal 0x126DE0 runs only for player units (from Mount_Call and from 0xAAC60, the unit restore of a resumed suspend save; see 17-save-data.md), on the AI record of the player's slot, and only when ai +0xF8 bit 0 and +0xFB bit 0 are set. It calls the link routine, then uses i = ai +0x102 with no `< 100` check (0x126E59): it reads AI manager +0x384C0 + i x 0x80, makes the virtual call +0xF0 on animal i and ORs 0x100 into AI manager +0x38524 + i x 0x80. With i = 100 that is a read past the pool, a wild virtual call and a stray write. AI state 90 (0x102480) does the same through a +0xB8 virtual call (0x102654) when the officer-like test 0x127710 is true. Every other reader of ai +0x102 checks `< 100` or `> 0x7F` (for example 0x13B406 in CAlgBTActIntrSafety and 0xF8D50); 0x102654 and 0x126E59 are the only unbounded ones. The index stays 100 for any unit whose roster type fails the link bands, or whose animal never got its owner written.

**Unproven:** whether a player unit whose team member holds a section above 0x95 has roster type 0x7C2 (it then links like a stock player). A live read of that player's roster +0x10 would settle it.

The 16 slots of the object at RVA 0xBC8080 are filled with the units themselves by musou paths (Musou_Begin, Musou_BeginHeld and their mounted twin), so it is a musou / special-move presentation manager. The horse call is Mount_Call above.

## Status and visual pools

Timed buffs and debuffs live in a pool shared by every unit: 440 (0x1B8) records of 40 bytes at world +0x18 object +0xC07F0. A record is free when +0 <= 0. When the pool is full, new statuses are dropped without a message.

| Offset | Meaning |
|---|---|
| +0x00 | duration (frames) |
| +0x04 | time left |
| +0x08 | value |
| +0x0C | second value |
| +0x10 | status id (0..94 seen) |
| +0x14 | source: 3 hit, 5 Duel card, 9 id-9 helper |
| +0x20 | next record in the same list |

Each actor has a status block at +0x128: four (value, time) timer pairs, a link to visual records at +0x28, and five status lists at +0x38 / +0x40 / +0x48 / +0x50 / +0x58 chosen by id range (0-6, 7-8, 9-14, 15-28, 29-94). UnitStatus_Find 0x64000 has 202 call sites; UnitStatus_AddOrRefresh 0x631B0 refreshes or allocates; UnitStatus_Tick 0x62DF0 runs from Unit_StatusUpdate 0x6A620. Statuses 7 and 8 also take a 0x20-byte visual record from a second shared pool of 440 at world +0x18 object +0xBD0F0 (add 0x63020, remove 0x630D0).

Selected ids: 15 and 25 make a unit unhittable; 29 is damage over time (max life x 0.05 / value per frame); 40 is the element-bonus cooldown; 76 offsets a bullet id; 78 regenerates life and 79 musou.

Other pools shared by all units:

| Pool | Size | When full |
|---|---|---|
| Attached effects, world +0x90 | 900 x 0x10 (5 x 180) | dropped |
| Piece effects, world +0xA0 | 360 (2 x 180) | dropped |
| Ambient effect sets, effect manager +0x53C0 | 150 | dropped |
| Main list nodes | 2400 x 0x28 | allocator returns null |
| HP bars | 180, inline in the HUD object | fixed |
| Motion-cue pool | 128 | dropped |
| Motion pool block list | 120 | new spawns wait |

## Hard limits

| Limit | Value | Where | Past it |
|---|---|---|---|
| Live unit actors | 180 (0xB4) | actor pool +0x2F10; 0xB4 compares across AI, hit and HUD code | no slot; officers, soldiers and siege engines compete for the same 180 |
| AI entries | 180 | AI manager +0x22800 | fixed table |
| Roster rows | 180 x 0x1C | battle data +0x97160 | indexed by unit id below 0xB4 |
| Unit records / move records | 604 (0x25C) | battle data +0x160; AI manager +0x6300 | stage data must stay within 604 unit ids |
| Officer slots | 144 (0x90) | RVA 0xBCAE10 | index >= 0x90 faults near address 0 |
| Unit types | 2,206 (0x89E) | game data +0x19DC0; 46 bound checks in 35 functions | reads a null-page dummy; the table cannot grow in place |
| Sections | 0..0x95 (150) | master table | Unit_CharacterId returns -1 for non-player units; the class is -1 |
| Per-character sub-tables | 145 (0x91) | switch pairs, costumes, AI data pointers, lists | rows beyond 145 are missing |
| Officer test by type | type < 0x60E | Hit_BaseDamage and about 47 sites that compare the type directly | non-officer treatment |
| Speech-muted bitset | ids 0..0x60F (0xC2 bytes) | battle data +0x161266; 0x19B082, 0x19089E, 0x18C43E | read past the set |
| Battle speech queue | 2 entries of 0x23C, text 0x220 bytes | message manager [0xBC2CB0] +0x121C8; producer 0x1863F0 | a line is refused while the current entry is busy |
| Speech voice set | unit row +8 in 0..0x91, 0xA7..0xB3 or 0xB4..0xC4 | line lookup 0x2E74B0 (0x2E7533..0x2E754E) | line -1: speech box with no text and no voice |
| Speaker type in action 50007 | 0x89D or below | 0x18C49A | reads address 4 |
| Sworn-ally token count per side | 0x96 bytes | team +0x1848; 0x45FAE | refused in stock; write past the side block without the test |
| Gauntlet material counts per side | 0x200 bytes | team +0x1648; Item_ApplyPickup 0x45940 | no bound at the write; a drop parameter of 0x200 or more writes past the array |
| Post-battle ally list | 20 entries | team +0x1518 / +0x1568; 0x3036B0 | the loop stops at the first entry above 0x90 |
| Animal pool | 100 x 0x500 | world +0x18 +0x619F0 | Animal_Alloc fails |
| Mount index ai +0x102 | 0..99, 100 = none | 0x126E59, 0x102654 | read past the animal pool, wild virtual call |
| Unit groups | 128 x 0x128, 5 members | world +0xA8 | no group is created; the unit has none (index -1) |
| Mount kinds | 0..9, 13, 14 | Animal_Alloc 0x336F0 | kinds 10..12 and 15 build no animal |
| Tactics | 256 x 0xA6 + 128 x 0x22 | file 14283, game data +0x35B700 | an enlarged file overwrites part 1 and then the next block |
| Behaviour trees | 23 trees, 128 AI types, 5 overrides | BT_LoadTrees 0x134830 | hard-coded counts |
| AI states | 105 | four handler tables | entries 0x69+ read the next table |
| AI class byte | 0..0x21 | ai +0xFE indexes AI manager +0x648D8 | unbounded read of the weight table |
| Squad kind | < 37 | table at 0x243660 | unbounded read |
| Formations | 12 records; file 40 <= 9 rows | RVA 0xC76E30 | writes past the static array |
| Status pool | 440 x 40 | world +0x18 +0xC07F0 | statuses dropped |
| Visual status pool | 440 x 0x20 | world +0x18 +0xBD0F0 | dropped |
| Simultaneous attackers per target (trees) | 8 | target record +0x30 | AI refused |
| AI order 0x14 | never use | 0xEB490 | call to address 0 |

## Unknown / unproven

- **Settled:** AI slot bit 29 means "leave this officer out of the automatic nearby-officer notice" (set by trigger op 1370 kind 4, used by 26 stock records in scenarios 5, 33, 40, 43, 44, 56, 57, 61 and 318, and by op 1220, which no stock pack uses; read only at 0x1D42CB, where 0x1D3FE0 picks an officer within 5000 for the map ping and message 0x19A9B0). Slot bit 31 means "this officer's Thrower-class soldiers close in on player 1" (set by op 1290): 0x12D0D0 returns state 0x1F for unit class 0x14 (Throwers 1611 / 1634 / 1842 / 1865, Tamamo's Soldier 1738, Orochi Soldier 1888), and the handler 0xF8440 walks the unit to P1, targeting P1 directly within 1000 and 30 degrees, else a random point 400-1200 away every 30-89 frames.
- **Partly settled:** mode bits. Bit 14 is set by map set-up (0x1BBF5D) when the battle set-up record (0x1D3BC0) +0x30, the map id (CStoryData column 0, read by StoryData_MapId 0x400500 and copied by 0x1BBDF4 to mode +0x20), is 13 (scenarios 20, 69, 126) or 15 (scenarios 3, 52, 322; live in scenario 3, mode +0x20 = 15), and by op 1260 (live in scenario 3: 0x1BBDF4 and 0x1BBF5D each ran once at load, from 0x1BE11A <- 0x1C4D23). Mode bits are set through requests: writers put bits in mode +8 (set) or +0x10 (clear), and the per-frame commit 0x1BFA90 does mode +0 = (mode +0 | +8) & ~+0x10 and clears both, so bit 14 lives in mode +0 (bit 15, the ferry-lane flag, is the exception: 0x220AD4 ORs it into mode +0 directly; live: +8 = 0 at 0x1BBDC1, 0x4000 at 0x1BBF62, 0 at 0x1BFAC2 five ms later). While set, AI squads and units leave kind-5 regions and neighbour searches skip them (kind 5 is a ferry lane; on Dongkou this returns AI officers and squads in a lane to the dock, see 14-stages-and-collision.md). Bit 16 marks the battle set-up / restore pass (set at 0x1BBD98 / 0x1BBFB4 / 0x1BF5AA, cleared at each battle start): skill sums return 0, the BGM id is stored rather than played, and op 830 acts. Bit 25 is a request that 0x1C9B80 turns into bit 24 at battle start while starting the per-stage sequence object [0xBC9CA8] (0x4E5EF0, a 0x37-row stage table that sets a camera value); bit 24 is in the pause mask, swaps A / B on the pad and lets 0x4E6060 step the sequence. What the player sees during it is open.

- **Settled:** the scenario army header and side hostility. Scn_LoadLayout 0x237E40 copies section 0 (3 x 0x20 bytes) to battle data +0x98510, and army init 0x221C10 fills army 0xBCAA50 + a x 0x138: +0 -> army +0x18 (0..0x4F, -1 = army absent); +4 / +8 / +0xC -> army +0x1C bits 0 / 1 / 2, "army a is hostile to army 0 / 1 / 2" (0 for an absent army); +0x10 -> army +0x3C (0..0x17, meaning not read); +0x14 -> +0x38 default soldier band 0..5; +0x18 -> +0x34 default model variant 0..11; +0x1C -> +0x64 army value 0..999. A unit's side comes from placement dword 1 -> slot +0x48 (2 at most) -> roster +4 -> Unit_GetSide 0x2EB70, and side A is hostile to side B when (army[A] +0x1C >> B) & 1 (IsHostile 0x19E40, which mounts redirect to the rider; tested by melee 0xD3A60, bullet hits 0xA4E40 and the AI). Trigger action 390 (0x18B260) sets or clears both directions, and 0x456530 / 0x45CDD0 clear army 0's bits. Stock examples: scenarios 0 / 1 armies 0 and 1 hostile, army 2 absent; scenario 2 all three hostile; scenario 151 army 2 neutral; scenario 135 one-way (army 1 hostile to 2 only).
- **Settled:** placement dwords 2-7 (Slot_Spawn 0x1B8A20 -> slot 0xBCAE10 + i x 0x110). dw2 -> slot +0x5C, the soldier band 0..5 (-1 = army default; 0x1E4970 maps a type in any of the six 23-row soldier bands into it), used by spawn, mount kind, model keys, respawn and reinforcement. dw3 -> slot +0x58, the model variant 0..11 (-1 = army default; getter 0x246050). dw4 -> AI group +0x78, the initial AI order 0..8 (3 and 4 also call 0xEB7C0; respawn sets 1; values partly decoded). Live in five Free battles, dw4 matched AI group +0x78 on every placement except slot 1 (dw0 = -1, side 0, dw4 0), whose group holds 9, outside the 0..8 clamp. dw5 non-zero -> slot +0x60 bit 0, "not on the field at start": the slot appears only through a trigger (condition 80, 0x193F30). dw6 -> slot +0x68, respawn mode 0..2 (0 never; 1 also replaces an officer leader by a random captain, 0x1B9ADA). dw7 -> slot +0xC8, the leader's set drop item (above 0x31 -> -1; read by the KO drop 0x1DC6A0, reset on respawn). Trigger writers: 0x18B1F0 (dw2 / dw3), 0x188E00 (dw4), 0x1915F0 (dw5) and 0x18B060 (+0xC8).
- **Settled:** a live actor's section never changes after spawn. 0x39310 sets section = field 4 of the given type (callers 0x39D60, 0x3C640, 0x3AF60, 0x3CA50); 0x3B1ED and 0x3B9C5 store field 4 directly; 0x3A497 (in 0x39D60) and 0x3B2E6 (in 0x3AF60) force section 0x9E (158) on field-4 0xA2 types (1608, 1631, 1735, 1839, 1862, 1885) when the mount spawn 0x3A5D0 returns an id outside 0xB4..0x117; and 0x3BB90 (0x3BDB7) writes only UI display actors (through 0x952C0). An actor whose model is still streaming in spawns as a stand-in (0x3CA50 gives it the first loaded generic model's section, so officer 59 read section 159 live) and gets its own section back when the model is ready (0x5BF00 -> 0x3C640 clears +0x32C bit 8 and sets +0x50 from unit table +0xC). The band remap keeps the section. Respawn with dw6 = 1 (0x1B9990) turns a leader that passes 0xB290 (row +4 below 0x60E) into a random captain from {1596, 1599, 1601} (0xAC0530), and reinforcement 0x1B7450 replaces a leader whose row f17 is 1 by {1596, 1599, 1601} or {1599, 1601} (0xAC0518); ordinary soldiers 1596-1606 (row +4 1580-1582, f17 0) never swap.

- **Settled:** all 105 classic AI states are named from their handlers: idle router 0; interrupts 1-13 and 26-28; gimmick watch 15-23 and 43-45; no-ops 24, 29, 37, 63, 95; siege 46 / 47; combo continue 58 / 85; duel handshake 67-72; ranged loop 75-79; rally 91 / 92; opening waits 98-104; the rest are engage deciders and button states. States 0x69-0x77 belong to a separate Duel-unit AI at 0x10DEA0 (tables 0xA5C0A0 / 0xA5C120 / 0xA5C0F8). AI_ActionWeights 0x14DED0 serves that Duel AI: weights 0-0x1D and 0x20 come from the moveset's own AI file, 0x1E / 0x1F / 0x21 / 0x22 are generic sequences (14121 / 14120), 0x23-0x36 come from 14123 / 14122, 0x37-0x3D are non-attack orders, and gauge gates come from 14128. 0x147E00 checks whether the AI's own unit is mounted.
- **Settled:** AI files 14120-14125. AI_LoadData 0x14E760 puts 14121 at +0x678, 14123 at +0x698, 14120 / 14122 in heap buffers at +0x628 / +0x630, and 14125 entries 0 / 1 at +0x2EDF / +0x317E. 14124 is a 15-entry pack (0x2DE510): e0 (0x48 bytes) at +0x1214, e1 (0x40) at +0x125C, e2..e11 (0x2C0 each) at +0x135F + (k - 2) x 0x2C0, e12 (0x100) at +0x355E, e13 (0xC3) at +0x129C and e14 (0x3C0) at +0x365E.
  - 14120 / 14122 steps (12 bytes): +0 u32 command bits (bits 0-7 commands 0-7, bits 8-11 commands 19-22 = Duel card slots, bits 12-15 stick heading 0 / 90 / 180 / -90 degrees, and the tree-only bits 17 / 21 / 22 / 28 = commands 14 / 24 / 25 / 23); +4 u32 flags (wait for an action, hold while the previous action runs, wait (flags >> 12) & 0xF frames, approach to the 14127 range, face the target); +8 an s16 key read only by the 14295 users 0x144170 / 0x144610 / 0x1450C0; +0xA the action to wait for (0x1FF none). They are played by 0x10CA50 (classic and Duel) and 0x138960 (trees); the copiers 0x14F590 / 0x14F6B0 / 0x14F7D0 copy at most 12 steps to AI +0x10C (count +0x1B8, current step +0x1B4, wait countdown +0x1BC).
  - 14121 / 14123 are (u8 first step, u8 count) lists. 14121 is used by the Duel orders 0x10A860 / 0x10A9C0 / 0x10AAA0, 0x10ECA0, state 0x73 (0x10C500) and the tree nodes 0x142A50 / 0x142E30 / 0x142F10 / 0x13ACC0 / 0x146F30; 14123 by the Duel weights 0x23..0x36 (sequence = weight - 0x23), state 0x6A (0x10B710) and 0x13A7C0.
  - Duel units only (team +0x5B8 / +0x1F20, driven by 0x10DC90 / 0x10DEA0): 0x10E630 rolls a 4-way order from 14124 e0 (12 rows: label, factor kind, four weights), 0x10E8B0 makes the 2-way card pick from e1 (16 rows), 0x10EBE0 adds the repeat bonus, and the order handlers sit at 0xA5C0F8. The factor function 0x109D50 has 16 kinds (table 0x10A238): 0 / 1 distance, 2-5 target attack-record bits, 6 own Duel cards, 7-10 target action ranges, 11 zero, 12 / 13 Duel BP, 14 / 15 own life ratio.
  - AI_ActionWeights 0x14DED0: weight = (e12 class row / 100) x factor(kind) x (e14 level row / 100) x block value, summed over the 11 rows of block t (one of e2..e11); t comes from 0x1062A0 and the class from 0x1065A0. 14128 +0x63E / +0x640 / +0x642 / +0x660 zero weights 0x1F / 0x1E / 0x22 / 0x2B. The tree version is 0x14D860, on 14294. e13 (15 rows of 13 bytes) holds trigger kinds, tested in 0x10F280 / 0x10ECA0 / 0x146F30 and scored by 0x10F680 / 0x14E4B0 with factors for life, musou gauge, living count and level / 14.
  - 0x1062A0 picks the block from unit field 4 (the moveset section): 0x88-0x8C (generic officers) give 10, 0x8D / 0x91 (soldiers) 11, 0x78 gives 8, 0x77 7, and characters field 45 - 5 (9 or less). 0x14DED0 never sees 10 / 11, because it runs only for Duel character units; the tree version 0x14D860 does read rows 10 / 11 from 14294. 14121 sequences 7-10 (the card commands) have no reader: the only reader 0x14F590 is always passed 0-6 or 11-15.
- **Partly settled:** 14294 holds the Gauntlet lottery weights. Each moveset has its own AI file at 0x373A + moveset (loaded by 0x54DC0). File 14127 is read by AiData_UnitParam (0x14F8F0) through a scaled operand that plain scans miss. File 14126 has no reader found yet.
- **Partly settled:** tactic effect kinds. Part-1 row: +2 duration in seconds, +4 a second duration (kind 0x22 only), three 8-byte effect entries at +6 / +0xE / +0x16, +0x1E the team-gauge cost (0x185730 enables a tactic when cost <= the Gauntlet party panel's +0x4554, which is floor(team +0x195C), the team gauge: it starts at 500, changes only through 0x240200 and is clamped to 0..living members x 100; panels at [0xBC2C48], 2 x 0x4568 bytes, +0x4550 maximum, +0x4558 living members), +0x20 the target (0 this member, 1 all five members, 0x92200). The dispatcher 0x8FE90 (from the hit handler 0xA4E40) handles kinds up to 0x2B and adds statuses to unit +0x128 with source 6: 0 / 1 / 4 -> statuses 0 / 1 / 0x1F (flat or (v + 100) / 100 through 0xE1FA0), 5 -> 8, 6-8 -> 0x4E / 0x4F (v / 30), 0xF -> 7, 0x10 -> 0x35, 0x11 -> 0x11, 0x12 -> 0x51, 0x13 -> 0x36, 0x14 -> 0x52, 0x16 -> 0x53, 0x17 -> 0x54, 0x18 -> 0x55, 0x19 -> 0x44, 0x1A -> 0x56, 0x1B -> 0x57, 0x1C -> 0x48 / 0x49 / 0x4A / 0x58 / 0x59 by the second value (0x909D0), 0x1D calls 0x1DAEC0, 0x1E clears every status (0x63DD0), 0x1F -> 0x50, 0x23 -> 0x5A, 0x24 calls 0x96200, 0x25 -> 0x5B, 0x26 -> 0x5C. The kinds it skips act through the member-record list (0x92120 / 0x924F0 / 0x195A0): 9 area level (0x95FE0), 0xC tree enemy search (0x95F20), 0xD / 0xE / 0x20 bullet id at entry +6 (0x95940), 0x15 one-shot heal (0x91EE0), 0x22 (0x919B0) and 0x2A HUD (0x95D50). The dispatcher returns for kinds above 0x2B, exits above 0x26, and its 39-entry table (0x9092C) sends 2, 3, 9-0xE, 0x15 and 0x20-0x22 to a no-op (0x90917). Those kinds act elsewhere: 2 raises max life (0x92B47 -> unit +0x198), 3 max musou (0x92CB7 -> +0x1A4), 0xA is the Gauntlet EXP multiplier (0x240D10, cap 999,999), 0x21 reveals the map (0x95C80; stock row 53), 0x27 relocates the group once (0x91440; v1 0 random area point, 1 regroup at the leader, 2 nearest point, 3 indexed point; rows 44-47), 0x28 gives the player status 0x5D (actions become 0x165 / 0x166 through 0x7B410, and actions 0x62 / 0x63 lose gravity; row 30), 0x29 widens the exploration reveal from 8 to 16 cells (0x1AD773; rows 48 / 49), and 0x2B freezes the area level grid (0x95E90; row 54). Kind 0xB has no reader anywhere. Statuses 0x51 / 0x53 / 0x56 / 0x57 come only from kinds 0x12 / 0x16 / 0x1A / 0x1B, which no stock 14283 row uses: 0x51 turns a guarded hit into a guard break (action 0x54, guard handler 0xCC150 at 0xCC31B, as do attack bits 30 / 31, receiver status 0x52, attacker kind 0x12 and receiver kind 0x14), 0x53 reflects damage back to the attacker in Gauntlet (0xC7DA8), and 0x56 / 0x57 multiply the attacker's / divide the receiver's damage in Gauntlet (0x22560). Kind 0x28 is the skill 'Flash' (row 30, slot 0 of tactic 24 'Rider Formation'; "Temporarily increases Speed and wraps you in an aura that knocks enemies back."). Part-1 skill row r takes its name from table-5 text row 0x3BED + r and its description from 0x3C6D + r (r < 0x80; reader 0x270650, object 0xBD4778, English entry 33); tactic names use a separate block, 0x37C1 + tactic id. The names are read by CFormationSettingWindow (0x440110 into +0x11CC; vf11 0x4409F0 -> 0x441430), CBattleSkillInfoWindow vf11 0x43F920 (+0x1B0, set by 0x445E40 through the CTacticsSetWindow delegate) and the battle HUD (0x1834F0 -> 0x184340). Other rows: 44-47 (kind 0x27) 'D.P. Tel.' / 'Getaway' / 'Teleport' / 'Summon', 48 / 49 (0x29) '20/20' / 'Goodview', 53 (0x21) 'Omnivis.', 54 (0x2B) 'Stable'; rows 56 and up are empty. Still open: which part of the 'Flash' effect comes from kind 0x28 and which from its two kind-0xD 3610 effects.
- **Settled:** mount kind 7 is Red Hare, 8 is Matsukaze, 9 is the elephant and 13 is the bear; the rest are generic horses by stat tier.
- **Settled:** formation record slot values +0x50..+0x9F (table at static 0xC76E30, 12 x 0xA0) have no reader. Every runtime reader (0x1BA2A0, 0x1BA6B0, 0x1D9600, 0x112950) reads only [rec + i x 4] and [rec + 0x28 + i x 4] with i <= 9.
- **Settled:** AI file 14128 bytes +0x662..+0x677 have no reader: only the loader's moves at 0x14E8DE / 0x14E8EA touch them, and a 120-second battle read watch on +0x662 / +0x664 / +0x668 / +0x670 saw none. Unit table +0x1C / +0x24 are written only by their loaders and copiers; a 60-second read watch on rows 48 and 101 saw none.
- **Settled:** stock never loads AI file 14126 (0x372E). The only computed path, 0x45FB60, picks 0x3723 + min(v, 3) in Gauntlet (Mode_Get 0x1BBC30 bit 32) or 0x371D + v otherwise (0x45FC42..0x45FC83), with v = the u16 at game data +0x40CC2. It parses the file as 60 records of 0x54 bytes at object +0x18 (0x45D970) and then file 0x3716 fills object +0x14E0; its callers are 0x45639A (scene init 0x4560A0, scene ids above 0x31) and 0x45CEFF (reload). The only writer of v is 0x41785D, for values up to 5 (0x417858); a new game zeroes it (0x247000) and a save load copies it (0x425712). So the highest id is 0x3722 or 0x3726, and 0x372E would need v = 17 from an edited save. AI_LoadData 0x14E760 skips 0x372E as well.
- **Settled:** army +0x54 is a 0-999 gauge that behaves like morale.
- **Unproven:** the producer of the category-7 lines seen outside Gauntlet (types 122 and 127, listener 0x7C4, mode bit 32 clear). 0x19AE00 posts category 7 only on its Gauntlet branch. Watching the 0xC357 builders below at the moment such a line is queued would settle it.
- **Unproven:** which unit types the other 0xC357 builders (0x1998E6, 0x199F24, 0x199F77, 0x19A8B9, 0x19AB1D, 0x19B6EB, 0x19BB3B) can put in the speaker field. Each writes some unit type into record +0xC (for example 0x19B71F from the unit, 0x19BB53 from a register); reading each builder's own gates would settle it.

Scan note: some readers address data relative to the image base (`lea r9, [rip - X]`, then `[r9 + 0xBCAE70]`) or through scaled index operands. A plain `[reg + disp]` scan does not see them, so a "no reader found" on any page may be wrong. A re-scan of every such item with those patterns is under way.
