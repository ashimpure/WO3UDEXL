# Scripts, events and story flow

This file covers the battle trigger scripts (conditions and actions), the short in-battle camera scenes, the scenario pack that holds them, the full event scenes and movies, and the story-mode state machine. Reference version: WO3U PC (Steam, 11 December 2026 capture).

Addresses are RVAs (offsets from the start of the loaded exe). The exe's code section is encrypted on disk by SteamStub, so the addresses only line up with a dumped (decrypted) image. Short names used below:

| Name | What it is | Global (RVA) |
|---|---|---|
| GD | game-data block (save-side state, tables) | pointer at 0xBC4D48 |
| BD | battle-data block (scenario layout, officer slots, map grid) | pointer at 0xBC4D28 |
| TM | trigger manager, one per battle, 0x13AE0 bytes | pointer at 0xBC2CB0 |
| SE | short-event object (CShortEvCommon) | pointer at 0xBC2CC0 |

Units: Positions are game units (a stage is 0..128000 on x and z), times are frames at 60 per second, facings are 45-degree steps.

## Scenario packs

A story battle `s` loads its script and data from archive file **5101 + s** (0x13ED + s) and its text from **5502 + s** (0x157E + s, one per language). `Battle_SetupScenarioMap` (0x223080) does the load. Scenarios 351-357 are first remapped through a table at 0xAC3648 to 302, 311, 312, 313, 314, 315 and 321. Accepted ids are below 0x4A, 0x50-0x5B, 100-153, 300-357 except 328 (0x148), and 380-399. Scenarios 400-409 use files 0x8BA6 / 0x8BB0 + s; other DLC ids use 0x7C3D / 0x7D05 + s. For both DLC blocks, 0x273F90 returns a content registry row or -1. The comparisons at 0x223154 and 0x22317D check the row index (0..0x17F0). The lookup requires bits 30 and 31 of the row flags at +0x20 to be set. Gauntlet (mode 4) loads 0x365E + s for scenarios 380-399 and replaces the trigger list through 0x238A20.

The pack starts with u32 7, then 7 pairs of (u32 offset, u32 length). The [text pack](19-text-and-fonts.md) has five items, including flags and voice IDs.

| Section | Size | Read by | Content |
|---|---|---|---|
| 0 | 0x60 | `Scn_LoadLayout` 0x237E40 | battle header, three 0x20-byte army records, copied to BD+0x98510 |
| 1 | 0x3DE0 | `Scn_LoadLayout` | 120 officer placements of 0x84 bytes: x and z stored divided by 100 (clamped 0..0x1F3FF after the x100), facing in 45-degree steps |
| 2 | 0x3C0 | `Scn_LoadLayout` | 80 map-event links of 12 bytes at BD+0x9C710 |
| 3 | 0x510 | `Scn_LoadLayout` | 24 base owners (0x60) and 300 voice ids (0x4B0) at BD+0x9CAD0 |
| 4 | 0xDC | `CondInfo_Load` 0x244B40 | victory and defeat conditions (below) |
| 5 | varies | `ScnEvents_Load` 0x19D010 | battle trigger list |
| 6 | varies | `ShortEv_Start` 0x1A3320 | short in-battle camera scenes |

The fixed sizes for sections 0..4 match all 218 seven-item packs checked. The 208 at 5101 + s cover s = 0..73, 80..89, 100..153, 300..327, 329..350 and 380..399. Ten more are at 0x8BA6 + s for s = 400..409. These are archive counts. Scenario remapping and mode-specific loading can select other data at runtime.

### Sections 0 and 1: sides and officer placements

`Scn_LoadLayout` 0x237E40 copies section 0 (3 side entries of 0x20 bytes) to BD+0x98510 and the 120 placements of 0x84 bytes to BD+0x98570 + n x 0x8C (0x237EE0..0x23807D). `Battle_SetupScenarioMap` reads them back at 0x223B2E..0x223B69.

| Battle offset | File offset | Field |
|---|---|---|
| +0x00 | +0x00 | name code, set at load |
| +0x04 | +0x04 | army; -1 = empty placement |
| +0x08 / +0x0C | same | soldier band / model variant (dwords 2 and 3 in [12-units-and-ai.md](12-units-and-ai.md)) |
| +0x10 | same | spawn AI kind, clamped to 0..8 |
| +0x14 | same | not on the field at start (slot +0x60 bit 0) |
| +0x18 | same | respawn mode |
| +0x1C | same | set drop item |
| +0x20 / +0x24 | same | x, z divided by 100 |
| +0x28 | same | facing in 45-degree steps |
| +0x2C | same | alternate unit for an eligible allied placement (see below) |
| +0x30 | +0x80 | final dword of the file record, copied at 0x237FDA..0x237FDD |
| +0x34..+0x83 | +0x30..+0x7F | 10 {unit, class} pairs, -1 ends the list; pair 0 is the officer |
| +0x84 | +0x30 | original officer unit ID, copied again at 0x23805E..0x238068 |
| +0x88 | none | initialised to 2 at 0x23806B |

For example, scenario 31 placement 10 has unit 82 (Ina) at file +0x30 and alternate 899 at +0x2C. After loading, read battle +0x34 for the current unit and +0x84 for the original. Using the file stride on the battle array puts the reader eight bytes further behind with each record.

The alternate pass in 0x238CB0 runs for battle progress modes 0 and 1. For an active army 0 placement with a stock playable unit (0..149), it tests party membership at 0x238DA4. A result of 0 or 1 allows substitution. An alternate of -1 leaves the placement alone. A positive alternate above 0x89D is capped at 0x89D (2205). The stores at 0x238DEA and 0x238DED replace the name and current unit, leaving the original ID intact.

A side entry holds +0 the army id, then +4 / +8 / +0xC = hostile to army 0 / 1 / 2. 0x221C10 turns those into the army record's hostility bits at +0xC (0x221D6A..0x221DCA). Army records start at 0xBCAA60, 0x138 bytes each: +4 is the colour index (0 for the player's army, written near 0x21DEB0 from team +0x5AC; 1 and 2 for the others) and +0xC the hostility bits.

### Section 4: victory and defeat conditions

`Battle_SetupScenarioMap` reads section 4 with an inline pack getter (0x223FBB..0x223FC3) and passes it at 0x22400E to `CondInfo_Load` 0x244B40, together with section 0 of file 0x3270. `CondInfo_Load` fills the info-map condition block at BD+0x160D48. Section 4 is its own pack: u32 count 2, then sub-pack 0 (2 x u32: the string index of the victory line and of the defeat line) and sub-pack 1 (12 records of 4 x s32). Records 0-5 are victory targets and 6-11 defeat targets; the first s32 is the kind: below 0 empty, 0 officer slot, 1 side leader, 2 grid cell x, z. Every stock pack read (208) starts section 4 with 2, 20, 8, 28, 192.

The bytes at BD+0x9CFE0, where section 4 would land after section 3, are not section 4: `Scn_LoadLayout` fills them with 120 x (-1, 12), and 0x238A20 overwrites them from Gauntlet pack 0x365E + s.

### Section 2: map-event links

80 records of 12 bytes. `BattleStart_FireLayoutEvents` (0x2D4110) walks them when the battle starts.

| Offset | Type | Meaning |
|---|---|---|
| +0 | u32 | used marker: the code takes the record when it is below 24. Stock packs hold only 0 (used) or -1 (empty) |
| +4 | u32 | map event id, the same ids as trigger action 1340. Stock packs use 0-30 |
| +8 | u8, 3 pad | state flag tested as zero or nonzero at 0x2D418D and 0x2D41D1. Record 10 of scenarios 19 and 340 has byte 0xFF. Empty records have 1 except scenario 45 record 22 and scenario 82 records 10, 11 and 15, which have 0 |

On normal maps every used record with flag 0 fires its map event. On map kind 0x4F every used record with flag not 0 and id not 0x1B fires. Map kind 9 fires none. Mode 0x13D clears the flag of record 20 at load.

### Section 3: base owners and voice ids

- +0x00: 24 x s32 base owner. -1 means no base; other values are clamped to 0..2 (army side). Each present base takes officer slot 120 + i, so officer slots 120-143 belong to the 24 bases.
- +0x60: 300 x u32 voice id, one per dialogue line. Trigger action 20 reads this table with a line index below 300. 0x60 + 300 x 4 = 0x510, so the section has no other fields.

In Gauntlet, `Gauntlet_ShuffleOfficers` (0x2372C0) replaces the placeholder officer id 2000 in section 1 with ids drawn by an LCG shuffle from a list of 0x2A9 ids.

## Trigger list (section 5)

Section 5 is a u32 count, then one u32 offset per trigger from the section start. Scenario 0 holds 109 triggers. The 208 packs at 5101 + s contain 26,151 triggers and 100,706 actions. Including scenarios 400..409 gives 26,571 triggers and 103,245 actions. In every record, advancing from header field 8 for the number of actions in field 7 lands at field 10, which matches the next trigger offset or section end. All field offsets here are relative to section 5.

Each trigger starts with an 11 x u32 header. `ScnEvents_Copy` (0x19D290) copies it into a 0x48-byte runtime record.

| Field | Meaning |
|---|---|
| 0 | trigger id. DLC and Gauntlet copies set bit 31. Bit 30 marks a trigger the game built itself |
| 1 | group (picks the queue, below) |
| 2, 3, 4 | flags; field 3 is -1 or a linked trigger |
| 5, 6 | offsets of two condition blocks |
| 7, 8 | action count, action list offset |
| 10 | end offset of the record |

### Queues and the frame step

`ScnEvents_AddById` (0x19DD60) reads the group at record +4 (field 1, 0x19DD60) and selects one of five lists: 9000 and up, 8000-8999, 7000-7999, 6000-6999 and all others. Each list is a pool of 256 nodes of 0x18 bytes (`ScnTrigPool_Init`, 0x198840).

`ScnTrig_FrameStep` runs once per battle frame and does nothing while mode bit 3 is set. Each frame it:
1. handles a pending swap to one of up to 6 alternative trigger packs held at BD+0x161330 (only with mode bit 29);
2. runs every ready trigger in the 7000s list;
3. runs at most one trigger from the 6000s list, and only while no dialogue is playing, then holds a one-frame latch;
4. continues the trigger already running in the "other" list and starts new ones until told to stop;
5. updates dialogue slots and message commands.

The 9000+ and 8000s lists are not run from this step. Each runs once, completely. The 9000+ list is drained during battle set-up (pop 0x1991A0, `Trig_Run` per trigger, with TM+0x12772 = 1) in `Battle_Setup` 0x224800 (loop at 0x2249EC) and in the reset 0x225C80 (called from `MainRoutine_Leave2For5` 0x1BF550). The 8000s list is drained by 0x19D5B0 (TM+0x12771 = 1), called from 0x1BEBF0 when the main routine goes from state 3 to 0, which is battle start. 0x19D5B0 first marks the character of every live officer slot as met (character block +0xEB).

`Trig_Run` (0x197E50) runs one trigger. Conditions go through `Trig_EvalCond` (0x195270). Actions are built and executed by `Trig_MakeAction` (0x1915F0): it runs each action in place on the loaded script and returns the pointer to the next one.

### Conditions

A condition block is a token list. 99998 opens an AND group and 99999 an OR group of n sub-conditions. Each token is op, negate flag (+4), args: 0x196D83 XORs the 2-bit per-team result with 3 when +4 is not 0, and Trig_Run fires on any non-zero result (0x197D1B). The result is a 2-bit mask, 3 = true; when the slot argument is 0x78 ("each player") each bit belongs to one player. Many ops take a compare code: 0 value < N, 1 <=, 2 ==, 3 >=, 4 > (`Trig_CompareOp`).

| Op | Meaning |
|---|---|
| 0 | trigger k has / has not fired |
| 10, 650 | timer k elapsed vs mm:ss |
| 20 | scenario variable k vs N (pairs with action 130) |
| 30 | objective flag bit k set / clear (pairs with action 140) |
| 40, 400, 330 | always true (330 also sets a manager byte) |
| 50 | unit k is ally / enemy of the player |
| 70 | party KO total vs N |
| 80 | officer state: 0 on field, 1 not yet appeared, 2 defeated, 3 slot flag bit 2, 4 slot unused |
| 90 | officer health % vs N |
| 100 | distance between two officers (units / 100) vs N |
| 110, 520 | officer inside a 4000-unit / 1000-unit grid rectangle (an argument inverts) |
| 130 | officer in area id |
| 140 | an officer of army a within distance of officer k |
| 150 | an officer of army a is (or is not) inside a 4000-unit grid rectangle |
| 160 | an officer of army a is in the same map area as grid cell x, z |
| 170 | count of army a's officers in state s vs N |
| 270 | map event object k is active (action 380 starts it) |
| 300 | officer at grid cell x, z (1000 units) |
| 320 | count of the 24 bases owned by v vs N |
| 490 | officer k's unit == u |
| 500 | battle level vs N |
| 540 | battle mode id == k |
| 310 | number of different officers the player side(s) have defeated this battle vs N (team block +0x5D0, summed over the team blocks; `Battle_OnKill_Rewards` 0x1DDA30 raises it on the first KO of each officer type) |
| 560 | officer slot 100-119 alive |
| 580, 590 | always false (580 is 12 bytes, 590 is 8) |
| 600 | player inside a map-event area |
| 620 | bond value between the players' characters and officer k |
| 630 | officer of character c present in army a |
| 640 | save flag bit k (k < 300) |
| 690 | character k unlocked |
| 720 | number of active Hydras (unit type 0x33A, an 8-slot pool, entries with flag bit 47 clear) vs N |
| 10000 | officer slot k is in army a |

Ops 120, 190, 290, 420, 440, 480, 530, 550, 570, 610, 660-710 and 730 test single fields; their meaning is only known as "this field vs that value".

### Actions

Use the original opcode to determine record size. Some codes, including 50007, are not multiples of ten. In the dispatcher, every case in `Trig_MakeAction` advances by a constant, and an unknown opcode returns the same pointer. The opcode alone tells `Trig_MakeAction` how many bytes to take, so a wrong size desynchronises the rest of the list. For example, both 10 and 1500 can leave 10 in memory, but the former advances 12 bytes (0x19168C → 0x19324B) and the latter advances 16 (0x192E7F). The shared 12-byte advance at 0x19324B also handles 120, 130, 140, 290, 1340 and 1360.

The following byte counts cover **all 76 opcodes present in the 218 archive packs**. They agree with the pointer advances in 0x1915F0 and the stored trigger boundaries. An opcode absent from this sample can still be implemented by the engine, as with action 280.

| Bytes | On-disk opcodes |
|---|---|
| 4 | 920, 930 |
| 8 | 0, 60, 70, 150, 160, 170, 200, 240, 410, 540, 550, 570, 860, 880, 890, 1100, 1270, 1320, 1430, 1490, 3050 |
| 12 | 40, 80, 120, 130, 140, 250, 270, 290, 450, 460, 480, 510, 590, 600, 730, 910, 940, 950, 1080, 1190, 1210, 1300, 1340, 1360, 1440, 1470 |
| 16 | 210, 230, 260, 310, 330, 340, 390, 720, 770, 870, 1070, 1370, 1380, 1420, 1500 |
| 20 | 300, 780, 1050, 1390, 1510 |
| 24 | 20 |
| 28 | 1310 |
| 36 | 320 |
| 40 | 960 |
| 44 | 700, 710 |
| 48 | 220 |

The table below also covers actions outside the archive sample. Multiple byte counts follow the opcode order.

| Op | Bytes | Meaning |
|---|---|---|
| 0 | 8 | show a message line (text id) |
| 10, 1500 | 12 / 16 | officer voice / dialogue line; 1500 is rewritten to 10 when built |
| 20 | 24 | voiced dialogue line: line index < 300 picks the voice id from section 3, plus subtitle text |
| 30 / 40 / 50 | 12 / 12 / 8 | map ping at an officer slot / a 4000-unit grid cell / base k; the last 8 pings are kept |
| 60, 1480 | 8 / 4 | 60 plays an in-battle event scene. The 1480 branch writes 60 and advances four bytes without calling the scene handler (0x192C8A..0x192CA4) |
| 70 | 8 | change BGM to track k |
| 80 | 12 | play this scenario's event scene in slot N (from the event-scene table, below) |
| 90 / 100 / 110 | 8 | timer k start / stop / clear |
| 120 / 130 | 12 | scenario variable k = N / += N (bit 31 picks the second bank) |
| 140 | 12 | set / clear objective flag bits |
| 150 | 8 | queue trigger id to run |
| 160 | 8 | end the battle, result 2 (arg 0) or 3 |
| 170 | 8 | end the battle with result = arg and stop triggers |
| 200 | 8 | officer slot appears (also marks the character as met in the save) |
| 210, 1070 | 16 | officer slot appears at grid x, z |
| 220 | 48 | officer order: slot, order kind, params, target slot (0x78 = player) or grid x, z |
| 230 | 16 | set officer morale, shows "morale up / down" |
| 240, 410 | 8 | flag officer (bit 3); 410 also makes him leave |
| 250 | 12 | officer switches army |
| 260 | 16 | base / gate object k: sub-command on / off |
| 270 | 12 | officer power tier 0-3; tiers 1-3 use the strongest player's attack / defence x 1.1 / 2 / 4 |
| 280 | 12 | recast officer slot k with unit u |
| 290 | 12 | minimap ping at grid x, z (x1000 + 500 units) |
| 300 | 20 | morale step: slot value += delta, clamped 0-4 (1-3 in mode 1) |
| 310 | 16 | army (0-2) value += delta, clamped 0-999, optional announcement |
| 330 | 16 | map area k: neutral, or held by army a |
| 340 / 350 | 16 / 12 | act on every unit inside map area k (350 also runs the KO rewards) |
| 380 | 8 | start map event object k |
| 390 | 16 | army a hostility toward army b on / off |
| 430 | 20 | officer slot start position (x, z x100) and facing |
| 510 | 12 | scenario variable k = random 0..N-1 |
| 520, 1440 | 12 | base k changes owner; its officers leave and are re-placed |
| 540 | 8 | set the battle time limit to k minutes (k x 3600 frames) |
| 570 | 8 | set scenario flag (same as short-event op 28) |
| 600 | 12 | apply battle pickup item k (0-9) to the officer, as if picked up |
| 700, 710 | 44 | add an info-map marker |
| 720 | 16 | warp officer slot to grid x, z |
| 730 | 12 | officer speech line with portrait (text id, slot) |
| 740, 1140, 1470 | 16 / 20 / 12 | longer officer dialogue forms; 1470 can be replaced by a player-edited custom message from the save |
| 790 | 28 | play BGM id k (< 0x11D) with fade |
| 890 | 8 | flash officer on the minimap (60 frames) |
| 910 / 1100 / 930 | 12 / 8 / 4 | minimap marker at x, z / on an officer / clear all |
| 940 | 12 | allow / forbid unit id k (< 0x60E) to speak its automatic lines |
| 960 | 40 | start a short event between officer slots a and b |
| 1090, 1510 | 16 / 20 | defeat units inside a grid cell / rectangle |
| 1190 | 12 | set officer value 0-100 (probably health %) |
| 1230 | 8 | screen fade out / in, stop triggers this frame |
| 1300 | 12 | (n, on): suppress the automatic announcements for officer n. Sets or clears bit n at BD+0x1610E2; the announcement builder 0x199990 skips the officer when it is set (0x199D20). 146 stock uses, all (officer, 1) |
| 1310 | 28 | officer dialogue line only if slot k is (or is not) cast with its scenario-default unit |
| 1320 | 8 | mark character k (< 150) in the battle's met list |
| 1330 | 8 | stop trigger processing for this frame |
| 1340 | 12 | fire map event (same as short-event op 31) |
| 1360 | 12 | timer k: 0 start, 1 stop, 2 clear |
| 1370 | 16 | officer behaviour switch on / off |
| 1390 | 20 | officer dialogue line: speaker = officer slot (0x78 = player, swapped to the partner in 2P) |
| 1420 | 16 | minimap ping at an officer slot's position |
| 1430 | 8 | clear officer slot k's unit (-1) |
| 3000-3050 | | only with mode bit 29: phase, camera and player fields |
| 50000-50007 | | built by the game, never in files: text message, dialogue, pickup item, unit dialogue line |

Opcodes 1450 (12 bytes), 2060, 2140, 2160, 3002, 3008 and 3030 do nothing. For each of them `Trig_MakeAction` only rewrites the opcode word (stampers 0x18B190, 0x190790, 0x1907B0, 0x191080, 0x191110, 0x190EE0, each called only from `Trig_MakeAction`) and moves on; 2060 and 3008 also call the mode getter 0x1BBC30 and drop the result. No stock trigger uses any of them. Opcode 2140 (0x85C) reuses the stamper of 2060 (0x80C, `TrigAction_Init80C` 0x190790), so a 2140 record is rewritten to 0x80C in memory the first time it runs, which changes nothing. This is a copy-paste in the stock code.

Some "flag only" actions have known readers. Actions 1040 (TM+0x12773) and 1490 (TM+0x12776) set trigger-manager switches that hold back game-made triggers: `Trig_Run` reads 1040 for game-made triggers (bit 30), and 0x1BC100 reads 1490 and replaces game-made trigger 5999 with a call to 0x1BC010(mode, 4); 0x1BC100 and `Battle_OnKill_Rewards` clear 1040 when they queue game-made triggers 5999 / 7000. Action 460 (BD+0x161020 bits) feeds the automatic announcements (0x199990). Action 1180 (handler 0x190640) writes byte FX +0xDE80, which no other instruction addresses, and no stock trigger uses it.

Action 220 runs in 0x189D20. Its record holds +4 slot, +8 order kind, +0xC parameter, +0x10 / +0x14 a target-slot flag and the slot (0x78 = the player, resolved to team +0x5B0), +0x18 / +0x1C region, and +0x20 / +0x24 / +0x28 grid x, z. Kinds 0..8 go to order bank n + 0x14, and 0xF0990 applies them as AI +0x78 = kind and +0x6C = target slot (the kinds are listed under Orders in [12-units-and-ai.md](12-units-and-ai.md)). Kind 9 goes to a second bank n + 0x78 as a tactic, with parameter 3, 5, 7, 13, 15, 18 or 19; its consumer is not traced. In scenario 338, trigger 2 gives slots 2, 3 and 4 `220 kind 9 param 7 target slot 0`, and in play those three officers stay next to the player, so parameter 7 probably means guard or follow.

Action 250 is 12 bytes: 0x18A810 reads the slot at +4 and the new army at +8. Scenarios use it to bring officers into the player's army; scenario 151 moves five rescued officers into army 0 this way.

Action 280 handles unit IDs differently from the alternate pass. Its stock lookup at 0x188D18..0x188D3F requires a unit ID in 0..2205. It reads the signed name code from GD+0x19DC4 + 0x30 × unit and stores -1 for a name outside 0..1899. An out-of-range unit ID fails before the placement writes.

Action 280 (0x188D00) writes only placement record n: +0 at 0x188D4F and +0x34 at 0x188D5A, with no bound on n. Its only caller is case 0x118 of `Trig_MakeAction` 0x1915F0. It does not touch the officer slot, unit records or roster, so a recast reaches the field only when the officer is deployed again through 0x1B8A20 -> 0x1D9600, which rewrites unit record +0x30 from placement +0x34.

### Game-made triggers

The engine builds some triggers at run time from the same vocabulary. `ScnTrig_MakeOfficerNotice` (0x19A9B0) allocates a trigger with header word 0x400000A0 (bit 30 = game-made), an AND group holding condition 10000, and actions 30 (map ping) and 50000 (text message). This is how notices such as "officer X has appeared" are made.

### Suspend and resume

A suspended battle keeps its trigger state inside the suspend blob of the save (GD+0xE4FC0 onward). `Suspend_CaptureTrigQueue` (0x198B50) copies the "other" list into GD+0xE5AC8 (0x2800 bytes) and the 6000s list into GD+0xE82C8. `ScnTrig_RestoreSuspend` (0x19C9E0) rebuilds both lists and restores a trigger that was mid-run, down to its action index. The 7000s list is rebuilt from the pack instead.

## Short in-battle scenes (section 6)

Section 6 is a u32 scene count N, then N x (u32 command count, u32 byte offset); command data starts at 4 + 8N. `ShortEv_Start` points SE at scene k. `ShortEv_Step` (0x1A1E30) runs one command per call. When the player skips, `ShortEv_Skip` (0x1A2C30) runs only the state-changing commands (4, 6, 10, 13, 16/17/29, 20, 25, 28, 30, 31) and jumps over the rest.

| Op | Bytes | Meaning |
|---|---|---|
| 0 | 16 | camera focus on the current actor |
| 1 | 24 | camera move to point x, y, z over n frames |
| 2 | 8 | camera release |
| 3 | 20 | current actor plays motion id + 600 (Gauntlet: id) |
| 4 | 8 | select actor slot 0-2 |
| 5 | 8 | wait n frames (capped at 600) |
| 6 | 16 | warp current actor to x, z on the ground |
| 7 / 8 | 4 | camera look at current actor / camera reset |
| 9 | 16 | camera on a scenario object (gate or base) |
| 10 | 8 | fire trigger-list entry k of this scene |
| 11 | 20 | camera distance, pitch, yaw, fov |
| 12 | 24 | camera path key: sub 0/1 eye start/end, 2/3 target start/end, 9 timing and ease, 10 run |
| 13 | 8 | current actor facing 0-7 |
| 14 | 8 | 0/1/3 follow smoothing 0.1 / 0.05 / 0.03, 4 fixed camera, 5 letterbox off, 6 letterbox on |
| 15 | 8 | show a message window line |
| 16, 17, 29 | 4 / 4 / 8 | end the scene and resume the battle |
| 18 | 8 | play voice line (table of 869 entries) |
| 19-27 | 4-20 | actor and camera variants, never used by stock data |
| 28 | 8 | set scenario flag |
| 30 | 12 | bind actor slot to officer |
| 31 | 12 | fire map event id (kind 0 or 1) |
| 32 | 20 | place / pose a unit for the scene |
| other | | stops the script |

Stock data (91 scenes) uses only ops 4, 5, 10, 12, 14, 17, 18, 28, 31 and 32. The rest of the command set (motion, warp, facing, messages) works in the engine although no stock scene calls it.

## Event scenes

Full event scenes (the in-engine cutscenes) are listed in game-data pack item 21:
- block A, GD+0x35AB68: 87 scenes x 4 bytes (+0 kind 0-3, +1 layout, +2 the scene's own id, +3 movie id or 0xFF). Kind 3 plays a pre-rendered movie instead.
- block B, GD+0x35ACC4: 410 scenarios x 4 bytes, up to three scene ids each (0xFF = none) and a count at +3. 90 scenarios have scenes.

Seen flags are one bit per scene at GD+0x34C30.

The scene script is archive file **9714 + scene** (0x25F2 + scene). `EventScene_PreloadScenario` (0x2C5E60) reads it. When block A byte +1 is below 2 the file is one part; otherwise it starts with a part count (up to 7) and one u32 offset per part. `EventScene_ParsePart` (0x2C6D40) reads each part as a table of u32 section offsets (0 = absent, byte-swapped when the part's big-endian flag is set):

| Section | Content |
|---|---|
| 0 | part header; first int = part id |
| 7, 8 | actor lists, 0x4CC-byte records ended by s16 -1, up to 100 |
| 10 | cue list, 0x2D0-byte records ended by u16 >= 0xFF |
| 0xB-0x14 | ten lists in two groups of five (records 0x14 / 0x18 / 0x18 / 0x14 / 0x24 bytes) |

The loader uses three file ranges for part ids k = 0..86. The first two ranges each have 87 populated stock entries. The third has 75. It has no entry for k = 55, 58, 59, 61, 64, 67, 74, 76, 81, 83, 85 or 86. 0x05C9D0 loads them on the BackRead thread, through the hub's event-scene request ring (02-archives-and-files.md): 0x1E1C + k is the part's motion cart (`MotionCart_Load` 0x0C54D0, a 6-entry pack), and 0x2649 + k and 0x26A0 + k are packs (u32 n, sizes, float key data) whose n entries are registered as motion ids 1000 + i and 2000 + i of the scene actor (0x26A0 + k only when request flag +0x10 is set). `EventScene_PreloadScenario` reads only their sizes, to size the playback buffers. Parts 51 and 52 have two-byte placeholders in all three ranges. The optional third range also has absent IDs. Above the stock part ids these ranges run into unrelated files (0x1E1C + 87 is a G1M). Two stock scenes are patched in code at load: part 0x4F (one actor field forced) and part 0x44 (cues of type 0x0C moved earlier).

`EventScene_Tick` (0x2CC2F0) plays the scene. It forces 30 fps while it runs (frame step 1 becomes 2) and advances frame += speed x step x 0.5. Each tick runs flag cues (Scn_SetFlag or fire a map event), BGM cues, subtitles (35 entries, 16 bytes each), actor motion and placement cues, then camera and render-parameter tracks. Tracks that leave a channel blank start from the values the battle had when the scene began. Scenes 55-86 are authored relative to a movable origin and close with an automatic 120-frame letterbox.

Skipping a scene (`EventScene_SkipToEnd`, 0x2D1E20) still applies every flag cue of the current and later parts and leaves the last BGM the scene would have chosen.

`EventSceneRes_LoadLists` (0x2DA140) reads two u16 counts from the scene's text table: subtitle lines (room for 35) and a second list (room for 8).

## Movies

`Movie_Path` (0x2ED8F0) normally builds `./RES/%03d_2d.bin`. For ids 2, 22, 23, 24, 25 and 30 (mask 0x43C00004), it builds `./RES/%02d/%03d_2d.bin` using scene manager +0x24 for the folder. **Movie 2 is a special case.** At 0x2ED917..0x2ED922, folder 02 becomes 00 for that id alone.

All 54 files have the ASF header GUID. The test installation contains 32 files in RES and 6, 6, 5 and 5 in folders 00..03 respectively. Isolated execution up to the formatter for ids 0..41 and folder values 0..3 gave 151 existing paths in 168 tests. Ids 0, 1, 21 and 41 have no file in any case. The seventeenth miss is `RES/03/002_2d.bin`. This test does not establish whether normal play requests that combination or retries elsewhere.

`Movie_PlayBlocking` (0x2EDB70) replaces unsigned ids above 41 with 0 at 0x2EDC36..0x2EDC39. The subtitle setup repeats that check at 0x2EE36F. The static movie sources are the `Movie_PlayBlocking` constants (3, 6, 9, 12, 18, 19, 20, 26, 27, 31, 34, 37, 38, 39, 40; the site at 0x42C443 plays 40), the story data file 50 (CStoryData, columns 6, 8 and 10: 3-5, 10, 13-17, 22-25, 32, 33, 36), the event table (28, 29, through action 80), stock trigger action 60 (7, 8, 11, 35) and the gallery list at 0xAD29B0 (30 buttons: 2-20 and 30-40).

Movie subtitles come from localized archive file 49. Each of ENG, JPN, CHS and CHT has 1,230 eight-byte XL rows, enough for 41 groups of 30 (ids 0..40). Id 41 passes the movie id comparison but has no corresponding 30-row group. Each row holds two 16-bit frame values and a 32-bit string offset relative to the row area. Text follows the rows. Nonempty strings number 194, 196, 198 and 198 respectively. The longest strings occupy 167, 91, 83 and 69 bytes before the terminator.

`Movie_SetupSubtitles` (0x2EE2F0) tests the window flag at +0x15 at 0x2EE71B and computes the first row as movie id × 30 at 0x2EE765.

## Story flow

`CStory` vf1 (0x415660) runs story mode as one loop over a 27-state machine. The entry state is 0x19. Movies return 4 for "quit to title", which sends every state to 0x16. Scenes return 1 = next, 2 = back, 4 = quit.

| State | What it does |
|---|---|
| 0x19 | DLC check, then 0 (or 8 when resuming a suspended battle) |
| 0 | picks 1 (new story), 2 (camp), or 0x1A (first-time opening) from the story bits |
| 0x1A | first-time opening movie 0x1F, then 2 |
| 1 | movie 3 and the new-story frame |
| 2 | base camp menu |
| 3 | character select |
| 4, 6 | stage movies kind 0 and 1 (6 skipped for stage ids 100-299) |
| 5 | narration |
| 7 | intermission (skipped for stage ids 100-299) |
| 8 | the battle |
| 9 | base camp after battle |
| 0xC | post-battle bookkeeping (`Story_PostBattle`, 0x417340) |
| 0xD, 0xE | stage movies kind 2 and 3 |
| 0xF | intermission mode 1 |
| 0x10 | movie 9 when its condition holds |
| 0x11 | battle result screen; accepting it commits progress (`Progress_Commit`, 0x248C60) |
| 0x13 | ending movies: stage 0x135 -> movie 0x26, 0x1A -> 0x12, 0x1E -> 0x13, 0x1F -> 0x14, 0x13C -> 0x22, 0x143 -> 0x27 |
| 0x14 | save prompt |
| 0xB, 0x15-0x17 | exit codes |

`Story_PostBattle` writes, for stage s, the clear state u16 at GD+0x411D6 + s x 2 (= 3, 410 slots), per-difficulty clear bits at GD+0x34DC8 (13 words per difficulty), the story clear bit at GD+0x41C70 (story stages 0-0x49 and 300-357 except 328, normal story play only), and the chapter u16 at GD+0x40CC2 (0-5). When the story record's first field is 0, 0x300F70 (called from 0x3014E0) also opens side stages: for stages 32, 33, 36, 39 and 41-46 whose clear value is 0 it checks up to three required characters (inline table, -1 = none) for the unlocked flag (character block +0xCA) and sets the value to 4 when all are unlocked. `DlcStages_SyncUnlock` 0x274890 turns 0 or 4 into 1 for owned DLC stages. Readers test (v & ~4) == 0, so 0 and 4 both mean "not yet played". `Story_PostBattle` also counts down the per-row cooldown bytes of the camp conversation table (GD+0x4177A, 1,221 bytes) by one per battle.

### Briefing action unlock grid (file 35)

File 35 is 465 bytes. `BriefingData_LoadDefaults` 0x33C250 copies it to CBriefingData +0x84 (0x33C6A0 resets it to 0xFF). It is a grid of 31 rows (the briefing action entries) by 15 columns (the character's type). `CBriActionWinPart1` 0x3126D0 (from 0x312640) takes a character below 150 (record GD+0x51740 + id x 0x628), picks the column from the s16 at record +0x62 and a level from record byte +0xCF (or a battle override +0x10 from 0x334300), and shows row r when the grid value is not 0xFF and at most that level. Stock values are 0xFF, 3 or n x 4 + 3 for n 0-4; rows 0-3 and 12-15 are zero.

### Base camp events and bond conversations

The camp tables are XL tables loaded on first use:

| File | Rows | Role |
|---|---|---|
| 14103 | 222 | camp events |
| 14104, 14105 | | companion sheets of the event table |
| 14106 | 1,221 | bond conversations |
| 14107, 14108 | | companion sheets of the conversation table |
| 14102 | 145 | one 4-byte entry per character |

`Camp_BuildList` (0x3E3AC0) offers at most 5 entries per visit. A camp event row is tested by up to 4 conditions (character unlocked, stage cleared or not, story bit, event seen or not, bond rank, every pair's bond above a value, stage clear value 4) joined by and / or operators. The ordinary event picker at 0x3E4EF0..0x3E50DF uses the second i32 (column 1) of file 14103. These are per-candidate roll thresholds, before any later filtering or competition for slots.

| Column 1 | Stock rows | Accepted rolls |
|---|---:|---|
| 0 | 129 | 0..99 |
| 1 | 10 | 0..84 |
| 2 | 17 | 0..69 |
| 3 | 46 | 0..59 |
| 4 | 19 | 0..49 |
| −1 | 1 (row 63) | None |

Isolated tests marked each row eligible in turn and checked all 100 rolls for each of the 222 rows. Row 63 never entered the list through this branch.

A bond conversation needs the partner unlocked. The [camp conversation table](18-game-data-tables.md#camp-conversation-rows) also includes two pairs absent from the special relations lists.

At 0x3E4A60, tier 0 requires its own row unseen. Tier 1 requires tier 0 seen, tier 1 unseen and rank 1 or higher. Tier 2 requires both previous rows seen, rank 2 and a zero cooldown byte at GD+0x4177A + row. It can repeat regardless of its own seen bit. For rows 693..695 and 711..713, 2,304 isolated eligibility tests covered both directions, every combination of the three seen bits, locked and unlocked visitors, cooldowns 0 and 1, and scores 0, 332, 333, 665, 666 and 999.

When 0x3E59D0 adds a conversation to the list, before playback, it sets that row’s cooldown byte to 1 on rolls 40..99 (0x3E5D17..0x3E5D54). Rolls 0..39 skip the write. This applies to all three tiers. Only tier 2 uses the byte for eligibility. In 1,000 isolated list builds for rows 693..695 with initially clear cooldowns, the final byte matched the roll in every case and all 100 roll values occurred.

Bond rank comes from the 145 x 145 bond matrix: above 332 is rank 1, above 665 rank 2 (`Bond_Rank`, 0x25F5E0). Seen bits live at GD+0x415E4 (events) and GD+0x41600 (conversations). The writer at 0x45EFCE takes the row ID from +0xD8 of the current record. It calls 0x25F670 for events or 0x25F6B0 for conversations. Starting with clear bits, each of 222 event IDs and 1,221 conversation IDs set exactly bit (ID mod 32) in word (ID div 32) of its own u32 array.

The loops at 0x3BAB06..0x3BAB3F and 0x417864..0x4178A1 each visit all 1,221 conversation cooldown bytes. Both leave zero unchanged and decrement values 1..10 by one. In particular, one pass clears a 1 set during list construction.

### Battle messages

`Msg_PrepareText` (0x2E6CD0) copies a scenario message into the window buffer: up to 0xA0 bytes for languages 0, 2 and 3, 0x200 for the others. The first two characters can be a header (portrait frame and side). Escape 0x1B starts codes: `ESC I x` is rewritten to a colour for whichever player record has id x, `ESC A` takes the colour of the current %s argument, `ESC R` is kept. Messages queue in a 64-entry ring (`BattleMsg_Push`, 0x2365D0).

## Hard limits

| Limit | Value | What breaks past it |
|---|---|---|
| Trigger list nodes | 256 per list | extra triggers are dropped and their record leaks |
| Trigger / flag id | below 256 | flag tests and sets index past the flag banks |
| Timer and scenario variable index | below 16 | actions 90-130, 510, 1360 write past their arrays |
| Officer slot in actions | up to 0x8F | action 480 writes through a null record |
| Army | below 3 | actions 250, 310, 390, 1380 write past the army records |
| Scenario slot | below 120 | actions 280, 430, 440, 560 overwrite the map-event links at BD+0x9C710 |
| Base | below 24 | action 50 reads past the base records |
| Area group | below 5 | action 330 |
| Dialogue line index | below 300 | no voice id |
| Map event id | below 80 | events 80+ are left inactive |
| Short-event actor slot | below 3 | ops 4 and 30 |
| Short-event wait | 600 frames | longer waits are capped |
| Battle messages queued | 64 | the ring wraps over unread messages |
| Suspend "other" queue | 0x2800 bytes | more than about 75 pending message records overflow into the region records after it (save corruption) |
| Event scenes | 87 (check `< 0x57`) | a new scene needs a block A row |
| Event-scene parts | 7 | more overflows a 7-entry stack array and the part records |
| Event-scene actors | 100 per list | |
| Event-scene cues with effects | 40 | handle slots run out |
| Event-scene subtitles / second list | 35 / 8 | writes past the event player object (0xA80 bytes) |
| Movie id | 0..41 | higher ids play movie 0 |
| Movie subtitle lines | 30 per movie | |
| Scenario ids | 410 (0x19A) | stage clear table and block B end |
| Stage point file (0x38B6 + map) | 50 rows | heap write |
| Intermission rows (file 14099) | 50 per scenario block | row 51 overwrites the count and speaker marks |
| Camp list | 5 entries | |

## Unknown / unproven

- **Settled:** trigger header field 9 (record +0x38 in the trigger list at [[0xBC2CB0] +0x13AB8]) has no reader. It is written only by its loader and copiers, and a 120-second battle read watch saw none.

- **Partly settled:** 440 = spawn AI kind; 450 and 490 only matter before battle setup; 470 has no reader; 560 = starting morale; 590 = silence unit dialogue (the same bitset as 940); 950 = army name (text 0x1A60 + v, 0x50 or more = none); 980 (0x18F620) and 1370 kind 0 (0x1900E0) set officer record +0x64 bit 15, which hides that officer's condition marker on the info map (CInfoMap): its only reader is the sprite builder 0x15DDA0 (0x15DEC9), which skips officers with +0x64 & 0xC000 or +0x60 & 5, while the condition window 0x15E830 still shows the name (other 1370 kinds: 1-3 set +0x64 bits 7-9, 4 / 5 slot bits 29 / 30, 6-8 +0x60 bits 16-18; the condition lists come from ops 700 / 710 into battle data +0x160D48 and are rebuilt each update by CInfoMap vf1 0x162510); 1170 and 1370 kind 1 = hide from the info map and briefing. 830, 1060, 1160, 1220, 1250, 1260 and 1290 are unused in stock. 830 (4 bytes, 0x18C890): with mode bit 1 clear and bit 16 set, it requests mode bit 25 (applied by 0x1BFA90) and sets [0xBC2CB0] +0x12768 = 1, stopping triggers for the frame; bit 25 makes 0x1C96E0 set bit 24, and then 0x1D1290 / 0x1D2FA0 / 0x1D3570 skip their work. 1060 (8 bytes, 0x18C840) sets the event-scene table index [0xBC8078] +0x1BC = max(v - 1, 0), read by 0x2CD560, 0x2CF920, 0x2D14F0, 0x2D1750, 0x2D1E20 and 0x1C9830. 1160 and 1250 have no case: the switch default (0x193253) returns the pointer unchanged, so one in a trigger list would stall the walk. 1220 (12 bytes, 0x18FE50) sets or clears bit 29 of AI manager slot k +0x90 when the slot state is below 3, and 0x1D3FE0 skips flagged slots. 1260 (8 bytes, 0x190600) sets mode bit 14 for v != 0 and clears it for 0 (read by 0x1262A0, 0x12F040 and 0x1C8200). 1290 (12 bytes, 0x190350) sets or clears AI slot bit 31 when slot bit 0 is set; 0x12D0D0 returns state 0x1F for a unit of kind 0x14 whose leader slot has bit 31. The mode and slot bits are described in 12-units-and-ai.md. Officer record +0x64 bit 14 is set only at 0x1B9219 in the officer-slot set-up 0x1B8A20, when the lead unit type (officer +0x50, up to 0x89D) has unit-table f17 (GD + 0x19DC0 + type x 0x30 + 0x26) of 8 or 0x17: stock types 1592 'Phantom Soldier' (8) and 1595 (0x17, no name, moveset 0). It is cleared by the record init (0x228046), restored on resume (0x2283BB in 0x228380, from GD + 0xED87C + k x 0x6C + 0x24), and read by the info map (0x15CFD9 / 0x15D290 / 0x15DEC9), the minimap (0x16A622 / 0x16AC32) and 0x1D303B, where the spawn queue skips the unit so it gets no actor. Counting each occurrence in the action lists, op 1370 appears 973 times in 310 triggers across 93 of 218 packs. Kind 4 (slot bit 29) occurs 34 times (scenarios 5, 33, 40, 43, 44, 56, 57, 61, 318) and kind 5 (slot bit 30) occurs 46 times (5, 33, 43, 44, 56, 57, 61, 70, 335, 340).

Condition ops 30, 50 and 80 (16-byte tokens):

- **30 (0x1954F1), objective flag:** +8 = k, +0xC = want (0 clear, else set). k >= 0 tests word +0xC0, k < 0 word +0x1A4, bit k & 31, in block [0xBC2CB0] + 0x12778 + i x 0x660 (i = [0xBC2CB0] + 0x13AB0; + 0x11B68 when i >= 3). Written by action 140 (0x188B70). Stock: 944 tokens, all k >= 0, never negated; want 0 in 649, 1 in 295.
- **50 (0x195593), character in a player team:** +8 = character id, +0xC = team (0 player 1's, 1 player 2's, 2 or more either); lookup 0x242710([0xBC4D20], id), team 0 at +0xF8, team 1 at +0x1A60 / +0x1A64, stride 0xF0. Always false when the battle set-up record +0 is 2; teams 0 and 1 swap when scenario +0x12771 / +0x12772 is set (online). Stock: 9,235 tokens.
- **80 (0x195893 -> 0x193F30), officer state:** +8 = slot (0x78 = the team's own slot at +0x5B0), +0xC = state. If army +0x48 is above 2 only state 4 is true; if +0x60 bit 4 is set states 2 and 3 are true; otherwise 0 = on the field ((+0x60 & 7) == 0), 1 = not yet appeared (bit 0), 2 = defeated (bit 1), 3 = bit 2. Stock: 20,782 tokens, state 4 never, slot 0x78 once (scenario 309 trigger 11).

In scenario 347, trigger 9 = flag 0 clear AND (slot 4 on the field OR character 51 in either team); trigger 10 = flag 0 clear AND character 51 in neither team AND (slot 3 on the field OR character 136 in a team); trigger 11 = slot 23 on the field. (The census skipped 121 condition lists, because op 730 has a variable size.)
- **Settled:** `Officers_PickRandomKind12` writes 0x12 into officer drop slot +0xC8: pickup row 18, the 20-second power-up.
- **Settled:** the event-scene motion banks are plain G1A packs, and the motion-cart files 0x1E1C + k (archive 6783 + 925 + k) are ordinary motion cartridges loaded by MotionCart_Load 0xC54D0: u32 6, six u32 section sizes, padded to 0x20, then 0x40-byte action records (0xC38B0), 0x60-byte attack records (0xC3D10), 16-byte item-2 records, a G1A pack (0xE03C0), a second pack (empty in the files read) and raw data kept only for unit ids 0x84 / 0x86 / 0xCB. Stock 7708 has 320 action records and 9 motions; 7709 / 7710 have the same layout.
