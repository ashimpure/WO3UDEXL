# Animation: motion files, pose queues, sampling, foot IK and per-frame pose memory

This file covers how the engine stores and loads motions, how each model's pose is built every frame (the pose command queues and their 192-joint scratch), how blends and root motion work, the player foot IK, and the per-frame memory that posed models draw from. Reference version: WO3U PC (Steam, 11 December 2026 capture). Addresses are RVAs (offsets from the start of the loaded exe), read from the unpacked image.

How to carry motions over from another game (keeping joint rotations, rescaling hip travel, weapon helper bones) is in [CHARACTER_PORTING.md](../../CHARACTER_PORTING.md). Skeleton parsing and bone ids are in [07-models-g1m.md](07-models-g1m.md).

## Motion files

### Motion packs

A character's moveset lives in motion packs. All 580 stock packs in 6792..7081 and 7115..7404 begin with a u32 count of six, six u32 byte sizes and four padding bytes. Item 0 starts at 0x20 and occupies 0x5000 bytes. Item 1 starts at 0x5020 and occupies 0x4800 bytes. In every pack the six sizes sum to the file length minus 0x20, and each size is a multiple of 16. Compute later offsets by adding the preceding sizes.

| Item | Content |
|---|---|
| 0 | action records, 64 bytes each, index = action id |
| 1 | attack records, 96 bytes each |
| 2 | per-attack bullet trigger list, 16-byte records (0xD73E0) |
| 3 | motion bundle |
| 4 | weapon motions (used by the action record's weapon motion slot) |
| 5 | 2,048 bytes in nine stock cartridges, otherwise empty. Its purpose is unconfirmed. |

**Gauntlet and Duel.** The selector at 0x5C8F0 normally uses words 1..3 of the seven-word row in file 10102 when its fourth argument is nonzero, otherwise words 4..6. If mode bit 32 or 56 is set, slots 0 and 1 use the overrides below. Slot 2 retains its table value. Add 6783 to the relative id to obtain the archive id.

| Section s | Slot 0 relative id | Slot 1 relative id |
|---|---|---|
| 0..135 | 0x27B + s | 0x30C + s |
| 200..208 | 0x23B + s | 0x2CC + s |
| All other stock rows | Table value | Table value |

Isolated execution checked 255 rows × 2 banks × 3 slots × 4 flag combinations. The overrides cover archive ids 7418..7562 and 7563..7707. All 290 files have six items, a 0x5000-byte action table and a 0x4800-byte attack table.

Of 1,010 six-item cartridges, all have a 20,480-byte action table (320 records) and a body motion bundle. The attack table is present in 904 and holds 18,432 bytes (192 records). Item 2 is populated in 319, and item 4 in 305.

The motion bundle holds a u32 slot count and a u32 G1A size per slot (0 = empty slot), padded to 16 bytes, then the G1A files in slot order. The pack loader is at 0xC54D0. An action record names its body motion by slot (u32 at +8) and its weapon motion by slot (u16 at +0x18). Slot 0x1FF (511) means none; for the weapon that leaves the weapon in its bind pose.

### Action and attack record fields

The loader (0xC54D0 / 0xC38B0) converts each 64-byte file action record into a 0x50-byte record in memory; file bytes +0x2F and +0x34..+0x3F are never copied. 63 of the 64 action bytes have a known reader (only +0x11 has none), 92 of the 96 attack bytes, and all 16 bytes of the item 2 records. Of 1,010 six-item packs, 1,003 have distinct decoded contents. Counting only item 0 gives 331 distinct action tables. The 904 nonempty item 1 tables have 320 distinct contents. Entry 7112 has a little-endian pack header but its action fields show reversed byte order. For example, the four bytes at +0x18 of the first action record are 00 00 01 FF in 7112 and FF 01 00 00 in both neighbouring packs. The low little-endian u16 at +0x18 therefore reads 0 in 7112 and 511 in 7111 and 7113.

Action record:

| Offset | Meaning |
|---|---|
| +0x08 | body motion slot (u32) |
| +0x0C | next action, played when the motion ends (Unit_PickNextAction 0x25BA0); next = self loops up to the repeat limit |
| +0x12 / +0x13, +0x1C / +0x1D | weapon-part hide window for hand 0 / hand 1, end then start (reader 0x2F2F0); the window is [start - 8, end], end 0xFF = the motion's end, and action flag bits 44 / 45 invert it |
| +0x0E | blend frames into this action: Unit_PickNextAction (0x25BA0) takes the incoming row's value, or 0 when its next equals the current action, and 0x37070 cross-fades over that many frames. 0 is a hard cut |
| +0x14 / +0x18 | weapon motion slots (0x1FF = none) |
| +0x1E / +0x22 / +0x24 / +0x26 | four sound or effect cue ids, with frames at +0x20 / +0x21 / +0x28 / +0x29 (UnitSound_Tick 0x6C950) |
| +0x2D | camera mode |
| +0x2E | repeat limit |

Attack record (Motion_GetAttackRecord 0xD960):

| Offset | Meaning |
|---|---|
| s16 +0x08 | sign marks a buffered combo row (Y picker); 1 = X / 2 = Y on link rows 0x172-0x17F |
| +0x0A | from: the row is offered while the current action equals it (0xFFFE and 511 never match) |
| +0x0C | the action the target plays when paired or grabbed (Paired_Start 0x80240) |
| +0x0E | start-frame cap when the row begins with a target search |
| +0x0F | cancel frame for the buffered follow-up (0x74740) |
| +0x10 / +0x21 | hit shape kind, channel A / B (see 13-battle-and-hits.md) |
| +0x17 | damage scale |
| +0x18 / +0x28 | guard reaction index into the u16 table at 0xA5BEB0 (20 rows of 0x61; live memory matches the file image) |
| +0x19 / +0x29 | guard push speed (0xCC150) |
| +0x1A / +0x2A | grounded reaction motion |
| +0x1C / +0x2C | ground knockback slide (0x27D00): a speed in world units per 60 Hz frame, halved before each frame's move, so the total slide equals the value (checked in game). The reaction clip's own root travel adds to it |
| +0x1E, +0x20, s16 +0x22 / +0x2E, +0x34, s16 +0x36 | airborne and landed reaction and knockback set, used when unit +0x148 bit 8 is set (0xE010, 0xCDBE0) |
| +0x46 / +0x47 | voice line and its frame (see 11-sound.md) |
| +0x48 / +0x49 | map-object hit sound gate (0xD4FF0, then 0x28A200) |
| flag bits 30 / 31 | guard break for channel A / B (the guarded hit plays action 0x54) |

Chaining: X runs 0x7F7C0, which scans attack rows 128-218, and Y runs 0x7F8C0, which scans 224-319 and 369-379. A row matches on its from field plus its gates (tier +0x4E, unit type +0x54, and +0x55 event 0x26 with status 4), and the first match in scan order wins. Action flag bit 0 makes an action cancellable, bit 13 marks it airborne (X then starts row 158 instead of the ground pickers), bit 17 is the mounted chain and bits 12 / 10 pick an alternate combo branch; attack bit 2 makes the search key the current attack's own from, bit 20 accepts Y during the attack, bit 44 is the link-row test in 0x74380 and bit 53 makes a link row switch at once (0x74890). Code starts some rows by literal id: 158 (jump attack), 171-173 (switch-in attacks), 148 (dash), 224, 234 and 360. The stock jump-X loop (158 -> 159 -> 159, X restarting 158, landing to 160) is driven by code; both rows carry from = 511.

Item 2 trigger kinds index the same table as the shape kind (0xA5B6F0): 0-7 hand part points, 8-35 body bones, 36-75 part bones, 80-88 the carried model; +0x0A is the repeat interval. Tier gate: 0x1A890 offers a row only when +0x4E is at or below the member's rank, and only on player sides. Rank comes from the character's level byte (save character block +0xCF, D48 + 0x5180F + officer x 0x628), copied to member record +0x08 at battle setup (0x9A270, 0xAD980). With level = byte + 1: levels 1-3 rank 0, 4-7 rank 1, 8-11 rank 2, 12-15 rank 3, 16-19 rank 4, 20 and up rank 5. The X picker also has a per-class override table at 0xABB010. So a tier-4 move unlocks at level 16 and a tier-5 move at level 20 (stock section 65 action 264 and section 69 action 275).

Attack +0x4A is the grab attach point, read by Hit_TryGrab (0x80890) through the same kind table as the item 2 records (0xA5B6F0): 0x24-0x4B is a weapon-part bone, anything else a body bone. Attack +0x42 is the third shot angle of shot channel B (a byte times a degree constant, read by 0xD6000 for Bullet_Create; channel A's is +0x3C), and +0x43 is the shot repeat interval in frames inside the channel window when above 1. Action +0x11 is copied (to memory +0x15) and never read: a scan of every record lookup, AI included, finds no reader, and a live read watch on Xu Shu's own action-0 record for 35 seconds, about 30 of them in that action, saw none. The game does not rewrite it either; every byte field in memory matches the file, apart from the loader-linked 8-byte slots +0x08, +0x18, +0x20 and +0x40. Converters can write 0xFF.

Attack +0x53 and +0x58 (getters 0xD960 / 0xDA10) and action +0x15 (written by the loader 0xC38B0 at 0xC3A2B / 0xC3A2F) have no reader. Every copy was traced (bullet +0x158 at 0xAA01F / 0xA20A9, hit object +0x28 at 0xA56C2, the three static default records, the raw file buffer at 0xC54D0) with no read, and a 60-second read watch on Deng Ai's rows 198 / 203 / 208 saw none. No code tests input value 8. Rows 198, 203 and 208 have from = 511, which the pickers never offer, so code starts them: 203 by 0x72C80 (the branch at 0x73491 sets 0xCB and jumps to the shared queue call at 0x72D84) when command 9 (Back on the default layout) is pressed in a cancellable ground state, 198 by the siege-unit push contest in 0x25BA0 (models 0x9D / 0x9E); 203 is also what AI state 69 uses in a one-on-one standoff. No requester for 208 was identified in the code, AI states, behaviour trees or data examined here; on sections 1 and 26, rows 198 and 208 are alternates of 203 (same motion slot 105, same flags), and no requester for 208 has been found. The level is a tag in the data, not chosen by code: attack +0x53 is 4 on rows 198 / 203 / 208 of the eight sections that have all three (1, 16, 26, 33, 38, 48, 52, 53), 3 on rows 198 / 203 of the two-level sections (5, 41, 54) and 0 / 1 / 2 on single-level 198 rows. No stock path starts these rows for a playable section: the route controller 0x109B0 gets its type-1 records only from the adder 0xFCC0, with fixed ids (0x80, 0xBF, 0xA8, 0x19, 0xD4, 0x173-0x175, 0) or the unit's current action (0x3579B); the Back start at 0x73491 is skipped for sections 0-145 and 200-208; and the paired start 0x80240 makes a target play 203 only after an attacker is already in 198. A 300-second battle as Deng Ai (section 48), with an execute watch on the +0x214 store at 0x2D076 in Unit_QueueAction (entry 0x2D070) for these three ids, saw none. No non-playable stock unit reaches the officer level rows either. The only chain is a push contest between soldiers of sections 157 / 158 (0x9D / 0x9E), whose packs (6783 + the s16 from entry 10102, loaded by 0x58390 and read by 0x5C8F0: 7084 and 7085) hold different rows under the same ids: 203 is slot 0 with input 8 and +0x53 = 255, and 198-201 are slots 50-53. No pack from 7082 to 7114 has an input-8 row 208. The AI side: 0xF28E0 returns state 0x43 only when both units are the same section, 0x9D or 0x9E (0xF2A7A..0xF2A9A); state 68 (0xFF260) assigns roles 69 / 70; the state 69 phase-2 handler 0xFF4A0 builds Back (0x1000000200 at 0xFF797) into AI unit +0x80 (0xFF7BC), which 0x129DF0 copies to unit +0x100 (0x12C9E3). Back then starts 203 through 0x72C80 for sections 0x92..0xC7 and 0xD1 up (action flag 17 clear, bit 0 set; 0x73491, vf 0x260 at 0x72DC3). The picker 0x7FD00 (from 0xC8640) finds through 0x7F7C0 the first row whose from is 203, row 198, refuses it unless the target is 0x9D / 0x9E, and 0x80240 starts 198 on the attacker (0x80457) and 199 on the target (0x80479). Section 158 can only be the target, because its row 198 has from = 511. The clash 0x25BA0 runs only inside this cycle (next action 0xC6..0xC9, both units 0x9D / 0x9E) with a 20 % swap of 198 / 200 and 199 / 201 (LCG at 0xC0746C), and mirrors a KO'd partner; it never starts the cycle and never produces 203 or 208. Only 0xFF7BC puts Back (bit 9) into AI unit +0x80. A field trace over all 190 handlers of the state tables 0xA5C180 / 0xA5C330 / 0xA5C4E0 / 0xA5C680 and every store to that word, with each stored value resolved, finds no other source: 0x10E615 (the Duel-mode AI 0x10DEA0, run only for the two player slots from 0x1C08E0 when mode byte +7 bit 0 is set) ORs a command from the unit's own queue; 0xFDEBC stores command 0; 0x138F03 (the behaviour-tree executor 0x138960) stores command 4, and all its stores are constants; 0x12EE32 copies a record word (+0x30 at [0xBC2BC0] +0x384C0 + (id - 0xB4) x 0x80) whose every writer stores 0; and route record type 10 (0x109B0) copies the leader's +0x100 to a follower minus bits 5 and 32, so it passes Back on only when the leader already has it. Virtual calls and whole-struct copies were not tracked. The second state-0x43 writer 0x14365D never runs in stock: it sits in CAlgBTActLotSoldierConfront vf3 (0x1434C0, vtable 0xABE0E8), built only by the node factory 0x136920 case 6 for node kind 0x0D, and none of the 23 stock trees (archive 0x37D5, loaded by 0x134830) has a kind 0x0D subtype 6 node. So the contest starts only through 0xF28E0, from AI states 0x33 / 0x34.

Section 157 uses unit types 1601 / 1602 (corporal) and 1605 / 1606 (private); section 158 uses 1596-1598 (major), 1599 / 1600 (corporal) and 1603 / 1604 (private). Scenario placements come from file 5101 + s (read in 0x223080; 120 placements of 0x84 bytes, copied by 0x237E40 to battle data +0x98570 + i x 0x8C; dword 1 is the side, 0 the player army; dwords 12-31 are (unit type, squad kind) pairs). 177 of the 225 stock scenario packs place them on both sides 0 and 1, and 140 place both sections on both sides; Gauntlet 380-399 and DLC 400-409 have them on one side only. Scenario 1 (Battle of Yiling) is the densest: 1605 x 26 and 1603 x 26 on side 0, 1605 x 84 and 1603 x 127 on side 1. Side hostility, the placement dwords and the type swaps are settled in 12-units-and-ai.md: a live actor's section never changes, and the respawn and reinforcement swaps turn only officer leaders into the captains 1596 / 1599 (section 158) or 1601 (157). 0x38C50 is not a Gauntlet routine but the generic non-officer init in every mode (type at +0x54, life through 0x642D0 / 0x64340 / 0x641F0 / 0x64260, speeds from f13-f15; callers Unit_Spawn 0x39D60, event spawn 0x3AF60 and 0x3B820 for type 0x33A only). 0x2372C0, called only from Scn_LoadLayout 0x237E40 (0x2389F2), acts only in Gauntlet (mode bit 32): seeded from 0xBD746C or the saved seed [0xBC8200]+0xD4 when [0xBC8200]+0x28 is below 2, it turns type 2000 into the next entry of a shuffled copy of the 681-entry table 0xA7DF20 (generic officers 150..1543, sections 136..145, never 157 / 158) and type 2001 into a random pick from the 0x237CC0 list (stage record +0x16..+0x1D, + 0x7D6) with pair kind 32..36, special-cases stages 394..409 and never writes the side. So sections 157 / 158 are on one side in Gauntlet only because of the data: packs 5481-5500 and 36150-36159 put only the player slots 1986 / 1987 on side 0, and every 1603 / 1605 pair and 2001 placeholder on side 1 (side 2 in 392 / 404). 0x3CA50 replaces an actor whose model slot is not loaded, keeping type +0x54: with mode bit 56 clear it sets +0x32C bit 8 and takes the first hub generic-list entry with section other than 0xA2 (hub +0x6B2AC, stride 0x20, count hub +0x54914; +0x48 = entry +4, +0x4C = entry +8, +0x5A = 0x100, +0x40 = 0xE3A0(hub, body, variant)); with bit 56 set it copies team-0 player +0x48 / +0x4C / +0x50, sets +0x5A = 0x101 and +0x40 = 0x4F7C0; then it calls 0x39310(section) and 0x39460(0x578, -1). Callers: 0x39D60 / 0x3AF60 when 0x54400 returns 0, 0x58780 (hub tick 0x588B0) for live actors in an evicted slot, and 0x59490 (bit 56) for the team-1 player. The list is filled by 0x514E0 / 0x52080 (generic bodies only) in the 0x1C9BC0 preload order and cleared by 0x53740. Which entry is first at run time is open (static guess: scenario 0 type 1601, 1 / 2 type 1603, 3 type 1605). Live in Free Mode scenario 1, same-section 157 / 158 AI pairs on opposite sides cycle through states 0x33 / 0x34 -> 0x43 / 0x44 -> 0x45 / 0x46 -> 0x33 hundreds of times in five minutes; the 0x45 unit stores Back at 0xFF7BC (95 hits in 120 s) and the action handler then queues 203 (Unit_QueueAction store at 0x2D076 with 0xCB, 81 hits, from 0x72DC9) for both sections. The paired start was not seen: no 0xC6 / 0xC7 / 0xD0 request, no call of 0x1434C0 and no state 0x47 / 0x48, so the 198 / 199 step through 0x80240 is still unproven in play. Its path is now read: state 0x45 (0xFF4A0) sends Back only when the partner targets this unit and is in state 0x46 or 0x48, this unit faces it within 22.5 degrees (0x14B410), and the distance is at least 200 (0xFF646) and at most 300 or the path test 0x14ABA0 fails; under 200 it only turns. Row 203 (packs 7084 / 7085) has flags 0x2680801 (bit 11 paired, bit 21 unblockable) and fires bullet 42 (file 6729: +0x60 bit 25 set, radius 30, speed 60) on frame 0 only. A hit runs 0xA4E40 -> CReceivedAttack 0xC68B0 -> vf1 0xC72D0 -> 0xC8640, which checks bullet bit 25 and attack bit 11 and calls the picker 0x7FD00 at 0xC9C89. The picker returns row 198 only in pack 7084 (in 7085 row 198 has from = 511, so a section 158 shooter gets none) and needs a section 157 / 158 target within 90 degrees of the shooter's facing, on another side, not behind a wall (0x2F590), in state 6 or lower but not 5, with action bits 17 / 19 clear; 0x80240 then needs target +0x19C >= 2.0, links both units and starts 198 / 199. So the paired start needs a section 157 shooter whose frame-0 bullet hits an opposing 157 / 158 unit 200-300 away; why that did not happen live is still open. 203 requests come from contests near a fighting player 1: runs with player 1 parked saw 0-2 (two from section 158, return 0x2D23B, chain 0x72DC9 -> 0x6E1C4 -> 0x80042), and scenario 1 always ends about 3 minutes in through trigger 133 (slot 3, officer 58, defeated), so a longer watch needs another scenario with section 157 on both sides and player 1 fighting nearby. A 360-second watch in Free scenario 0 with player 1 walked into the contests saw 2,063 requests for 203 (section 157: 1,075 from 153 units; section 158: 988 from 149; chain 0x2D23B -> 0x72DC9 -> 0x6E1C4) and no 0xC6 / 0xC7 / 0xD0 request, no call through 0xC9C5D / 0xC9C89 with bullet 0x2A, no state 0x47 / 0x48, and no 198 / 199 pair. The paired start 0x80240 itself did run, with other ids: 4 calls, through its only caller 0x80210 in the picker 0x7FD00, whose only caller is 0xC9C89 in the hit resolver 0xC8640, starting 235 (0xEB) on a section 140 shooter and 239 (0xEF) on a section 157 target. So the path is live, but the section 157 pair 198 / 199 has still not been seen in play. The pair id comes from 0x7F7C0, the first attack row in 0x80..0xDA whose from field (+0xA) equals the shooter's action; id 0xC6 also needs a target of section 157 / 158 (0x8004E) and 0x80240 needs target life +0x19C of at least 2.0 (0x80290), and only for 198 / 199 does it link the units (+0x2E8) and set +0x8C bit 4 on both. States 0x47 / 0x48 (0xFF920 / 0xFF9B0) are results, needing a partner already in 199 / 201 (0xFF5AF). In the watch, 203 was requested 2,063 times but bullet 42 never reached 0xA4E40; a second live watch showed why: 942 requests for 203 from 52 units (28 of section 157, 24 of section 158), but 0xD9940 (shape 18), 0x7FFF7 (shooter in 0xCB) and the bullet-42 tick never ran, so bullet 42 never spawns and 198 / 199 cannot start. A third watch showed that 203 does commit (0x2C3E0 with 0xCB 2,505 times, on section 157 / 158 units only, through the driver 0x46A20), is never overwritten, and plays all 80 frames, and that the attack tick calls 0xD6000 on frame 0 (0xD37C2, 141 times): the spawn is skipped inside 0xD6000, before its 0xD9940 call at 0xD6397. In AI state 0x45, abort A (0xFF4F2) ran 3,825 times, abort B (0xFF545) never, the under-200 turn (0xFF64F) 228 times and the Back store 731 times. The request goes from 0x72DC9 (0x2D23B is a stale stack value) through SetAction 0x2D070 with no branch; the frame drivers 0x46A20 / 0x46B70 call vf 0x88 (0x25BA0, keeps the pending id) and vf 0x98 (0x27070, commits at once), and Unit_SetAction 0x2C3E0 writes +0x88 unconditionally. The attack tick is 0xD2AF0 -> 0xDB10 (0xD3795) -> 0xD6000 (0xD37C2) -> 0xD9940 (0xD6397). In packs 7084 / 7085 action 203 plays motion 0 (stand; only actions 0, 203 and 204 use it), and its attack row is block A, part 18, window 0 / 0, bullet 42. The reason is a stock data rule: 0xD6000 rejects 203 at 0xD60BB because 0xD960 returns the static zero row (0xBC9D20), the map entry 0x4B being 0x1FF. The table builder 0xC3D10 (from 0xC54D0, pack item 2) keeps attack row k only if the action row exists, its motion is not 0x1FF, and k is 0 or the motion is not 0 or the table id (+0x1C, the motion id m, archive 6783 + m, stored by 0xC53A0 -> 0xC54D0) is 0x135, 0x139 or 0x142 (packs 7092, action 225; 7096, actions 128-130, 294, 295; 7105, action 294). Stock packs 7084 / 7085 (m 301 / 302) give actions 203 / 204 motion 0, so their attack rows are dropped and 203 never fires bullet 42; the push contest's paired start can never come from it in stock. (0x64000(unit +0x128, 0x20, -1), the other half of the 0xD60BB gate, checks for status 0x20, described below; it does not revive 203, because 203's row is already the zero row.) **Settled: the soldier push contest 198 / 199 is dead in stock.** The only writer of the contest id is 0x80240, reached only from 0x7FD00 <- 0xC9C89 in the hit resolver; the hit must also pass 0xC9C61 (bit 11 of the hit's own action row), and only row 203 has bit 11, the row that is dropped at load. Rows 198 / 199 spawn nothing themselves (flags 0, parts 0xFF, bullet 5999), so 198 never starts and the AI states 0x47 / 0x48 (0xFF920 / 0xFF9B0), which need the 0x80240 link, never run; live, id 198 at 0x80042 never appeared. Reviving it would take an engine change (adding motion ids 301 / 302 to the 0xC3D10 exceptions) or giving 203 a non-zero motion. Port rule: an attack row on an action whose motion is 0 is dropped unless the pack is one of the three exceptions. Actions 174-176 are the bond switch-in attacks: file 10105 holds 145 rows of 0x14 bytes indexed by officer id (team +0x1960), each with up to three (partner id, action) pairs and a record bit, played by 0x35620. The row getter (0x48F50) reads team +0x1960 from the first team if unit +0x148 bit 0 is set, the second if only bit 1 of those two is set, and a third block otherwise (stride 0x1968). It returns null for ids outside 0..144 or when neither data root is available. In isolated emulation, 3,672 cases covered all low-three-bit combinations, ids −1..151 and three root configurations.

Each stock row starts with u16 values 224, 65535, 65535. The partner ids at +6, +0xA and +0xE are read at 0x355A3 and 0x355F3. The matching action words at +8, +0xC and +0x10 are read at 0x35904, 0x35911 and 0x35923. All 60 populated rows use three pairs. The other 85 rows have three (65535, 0) pairs. Across the 180 populated pairs, actions 174, 175 and 176 occur 145, 32 and 3 times respectively.

Dismounting is command 2 (A in the default layout). Rider_Update (0x82770) calls Rider_WantsDismount (0x85D90), which needs unit +0x100 bit 2, action flag bits 7 and 17 and a horse link at +0x390; 0x83199 then queues action 0x23. Live, one press ran actions 37, 35, 23, 25, 0 and cleared +0x390. Unit +0x100 is the per-pad command word: bit c is command c pressed, bit 27 + c held; commands map to buttons through game data +0x51374 or the fixed list at 0x269AC0. Free Mode battles on some saves start the player mounted. Attack +0x58 is 1 only on Xu Shu's 224 / 229 / 236 / 255 (battle packs 7073 / 7396). No code reads it, and a live read watch on all four records saw no reads in 120 seconds while 224 ran five times and 254 to 255 twice. 229 has input -2, so only the buffered picker (0x74740) offers it, and only while Y is held through 224's cancel frame (input bit 28; otherwise 0x69E90 sets +0x148 bit 12); a second Y press goes through 0x74380 and takes 225 instead. 236 needs Y pressed again during 234 before frame 48 (cancel frame 34 plus the 14-frame grace at 0x7FF7694EFBC4); a later press is ignored and 234 runs on to 235. The general rule: rows with input -2 need the button held through the cancel frame, and follow-up presses count until the cancel frame plus 14.

Action rows 59-66 are the directional quick get-up out of a knock-down. The only producer is 0x831E0: while the unit lies in actions 425-428 (0x1A9-0x1AC) with life of at least 1.0, and the stick or input bits 0-3 have been held long enough (+0x11C counts those frames, 0x69E90; it needs lying repeat count +0xDD of 2 or more, or 1 with +0x11C above 0, or 0 with +0x11C above 3), it sets next = action x 2 - 0x317, so rows 59 / 61 / 63 / 65, one per direction; 60 / 62 / 64 / 66 follow as their next. The lying actions come from reaction 0x1A4 plus a direction (ground reaction selector 0xCD8E0, called from RecvAtk_PickReaction at 0xCBD46, for a victim hit in states 8-10), on page 2 of the shared reaction pack. Word 6 of the character's 10102 row picks that pack: 6783 (116 rows), 6784 (rows 65-122, 129 and 131, which includes the Samurai Warriors officers such as Kojiro, 107) or 6791 (73 rows, with the lying rows empty). Actions 425-428 are page-2 rows 41-44 and play body slots 39-42. A ported character with the wrong word 6 gets no lying pose.

Porting from Samurai Warriors 4 (checked in SW4 PC, not WO3U): SW4 also plays knock-down, lying and wake-up as shared actions (records in 1ST file 2119, transitions in 2120): lying loops 1065 / 1066, wake-up 1072 / 1073 handing over to the character's own 72 / 73, and air recovery 1090 handing over to the character's 71. Their clips come from a shared motion table (action ids of 1000 and up, or record +0x40 bit 31) held in 1ST file 1718, stored uncompressed: lying is slots 42 / 43 and the rises are 74 / 76. A converter that only reads the character's own bank never sees them. SW4 loads them with the battle's common resources (0x...44E20): moveset index 99 is 2119, and motion banks 99 / 100 / 101 are 1717, 1718 (shared reactions) and 1719 (musou camera clips), plus 1715 (soldiers) on a full load. Each officer's own moveset and bank are requested at spawn from 1ST file 1625 (+0x14 + id x 0x90). The height in those clips is ordinary bone 1 position y. A second route runs through status 0x58 (action 0x1FD, then 0x1FE, then 61), added by Status_StartReactionMotion (0x909D0) from kind-3 status records; the only one is file 14283 part 1 row 17, applied to bullet hits in Gauntlet. These are shared get-up motions, so a new character needs them like any stock one. The +0x214 writers: 0x25C04 repeats the current action, 0x25C44 writes the record's next link, 0x2D07D is the generic queue-action virtual (slot 76, +0x260), 0x2D229 and 0x278B8 clear it, and 0x2C449 sets +0x88 at action start.

Further flag bits named from the masks passed to the flag testers: attack bit 21 unblockable (the guard check 0xC8320 returns before testing guard), bit 25 element and drain (see "Bit 25: weapon element and drain" in 13-battle-and-hits.md), bit 35 keeps officer-class victims off the alternate reaction pick (0xCCAE0), bit 36 no reaction motion, bit 39 knock direction follows the attacker's facing (0xCC940), bit 40 with 39 clear keeps the hit's own yaw (bullet hits otherwise use the bullet's), bit 48 grab attack (runs Hit_TryGrab), bit 46 a gate in 0xCA6C0, and bit 8 is tested with bit 3 (mask 0x108) in 0x914B0. Bits 59 and 48 together block the charge or link follow-up. Action bit 50 is read by the reaction gate 0xCE1D0. Further bits with a reader but no settled role, and the full per-bit list, are in the field table on the research copy. No scan finds a reader for attack bits 0, 1, 6, 7, 15, 22, 26, 29, 38, 45, 52, 56 and 58 or action bits 23, 39 and 57, so they are probably unused.

The motion cartridge entries are u16 with 0x1FF as the empty marker, so a pack with more than 511 entries breaks.

### Porting attack records from Samurai Warriors 4

The SW4 side of this table was read from the SW4 PC exe and its data files, not from WO3U. SW4 attack definitions keep their f32 fields in file units after loading. The ground slides scale by 2: SW4 moves first and then halves the speed, so its total slide is twice the speed, while WO3U halves before moving, so its total slide equals the stored value The SW4 per-unit scale +0xEC4 is 1.0 for player officers: its only writer copies class record +0x38 from 1ST file 1625, which is 1.0 in all 99 rows. One SW4 world unit matches one WO3U unit as far as measured (identical bind skeletons, the same root travel, a hips ratio of 1.0 after porting), though no code proves it. Airborne horizontal speed is constant in both games. A launch hit takes the victim off the ground at once, so its horizontal speed is not doubled.

Vertical speed is unit +0x2C8, up positive. Each logic frame the human action update (0x814B0) adds gravity and stores the result through the speed setter 0xD450: g = -1.0 (0xAE095C) x logic steps this frame x unit +0xF4, halved (0xADF878) when the current action record has flag bit 20 set, and scaled by record +0x14 / 36 when action word 1 bit 29 is set. The result is clamped to -30..+64 (double that under word 1 bit 27); there is no other terminal speed. Jumps (actions 21 / 22) fall at 1.0 a frame. Knock-up and bounce reactions (384, 420, 476, 0x1DC-0x1DE) have bit 20 set and fall at 0.5 a frame, which is almost SW4's 0.49 (0.98 x record +0xC4, floor -50). Checked by a write watch in game.

| WO3U attack field | SW4 source | Rule |
|---|---|---|
| +0x18 / +0x28 guard index | none (SW4 code always uses guard action 15, or 65 on a guard crush) | write 0, as stock |
| +0x19 / +0x29 guard push | definition f32 +0x1C | round(2 x value), clamped to 0-254 |
| +0x1C / +0x2C ground knockback | f32 +0x20 | round(2 x value), corrected for the difference in clip travel: add the SW4 knock-down clip's root travel and subtract the WO3U one (SW4 about 98; WO3U 121 into 416, 137 for 406 into 430). For a launch, copy the value (the victim leaves the ground at once, so the halving never applies) |
| +0x1E / +0x2E airborne reaction | s16 +0x38 (landed +0x36, direction mode +0x34; -1 means the code tables in files 1040 / 1042) | the id has to be translated; the SW4-to-WO3U reaction id table is not done yet |
| +0x1D launch speed, +0x20 / +0x34, +0x22 / +0x36 airborne set | f32 +0x28 / +0x2C | copy (strictly x 1.0102, the square root of the gravity ratio 0.5 / 0.49). The victim does not move on the hit frame; after that gravity (0.5) is applied before each move, so a launch speed of 9 peaks at 76.5, 8 at 60.0 and 7 at 45.5. Checked in game on surviving victims. A byte field caps the knockback at 254 and the launch speed at whole numbers, below some SW4 values |
| +0x42 / +0x43 shot angle and interval | files 1618 (+0x7C / +0x80 / +0x84) and 1619 | only for shots the WO3U record drives itself |
| +0x4A grab point | none (an SW4 throw moves the victim onto the attacker's action table) | write 0xFF |
| flag 21 unblockable | flags0 bit 23 | copy |
| flag 36 no reaction motion | flags1 bit 19 | copy |
| flag 39 knock follows attacker facing | close to flags0 bit 19 | copy |
| flag 48 grab | flags1 bit 31 | copy |
| flag 53 | transition +0x1C bit 1 (inferred) | copy |
| flags 25 / 40 | no matching SW4 bit | clear, as stock |

Flag 44 gates the link attacks (actions 0x172-0x17F, checked in 0x84890 / 0x86D80) on unit +0x148 bit 9, which means the current attack string has landed a hit: the hit handler sets it (0xC8640, at 0xC8B78) and 0x2C3E0 clears it (mask ~0x40001600). Players always pass the check (0xB20390). SW4 has no matching bit: it gates links per unit with the unlock pair +0x22 / +0x23 on the link transition. The working rule is to set 44 on rows that come from SW4 link transitions with a non-zero unlock pair. Rows 198, 203 and 208 are levels 1-3 of one move (in Deng Ai's data they differ only in their projectile, 541 / 542 / 543). The stock game never requests them for playable characters: the Back-button route to 203 (0x73491) is skipped for every playable section, and no battle watch has seen 208. Attacks that SW4 runs from a schedule take their hit values from the 1618 definition (or 1619 when the 1953 record's +0x10 is 999), not from the action record, so a converter has to read the definition for those rows. A killing hit uses the same reaction fields: unit +0x99 marks it (set by 0xCA6C0 / 0xC7560 from the damage call 0x3BB90), sends the victim to RecvAtk_PickReaction instead of 0xCCAE0, and both read the same +0x1A / +0x1E. SW4 uses a transition's own blend (+0x18) when it switches through a transition. WO3U has no transition record: the caller passes the blend (0 on attack chains, -1 = use the row's +0x0E on some starts). Blend frames: SW4 takes them from the incoming action record +0xB4 (4.0 on every shared reaction), or from the transition's +0x18 on a transition switch, so a ported action's +0x0E is SW4 +0xB4.

Reactions are mapped by what they do, not by number. SW4 reaction ids below 1000 belong to the character, ids of 1000 and up are shared (file 2119), and a hit from behind adds 1. -1 means a direction table (ground 50 / 52 / 54 / 56, airborne 1040 / 1042, mode in +0x34). In WO3U the ground pick is 0xCD8E0 (0x1FF = directional flinch, actions 67-74) and the airborne pick is 0xDDBE0 (0x1FF = 0x180 plus direction).

| SW4 reaction | What it does | WO3U |
|---|---|---|
| -1, 50-57 | flinch | 0x1FF (fixed SW4 flinches map only roughly) |
| 1000-1026 | knocked down from standing | 406-417, 486-490 |
| 1010-1013 | upright stagger | the 491 chain |
| 1044 | launch | 476 |
| 1040 / 1042 | hit in the air | 0x180-0x183 |
| 1060-1063 | bounce | 420-423 |
| 1065 / 1066 | lying | 425-428 |
| 1030 / 1031 | | 394 then 396, or 395 from behind |
| 1046 | | 0x1FF on the airborne reaction, or 476 on a ground launch |
| 1053 / 1055 | | no matching clip; use 0x1FF on the airborne reaction |
| 1070 / 1071 | hit while lying | 420 plus direction |
| 1080-1087 | special-unit knock-down | nearest is 416 / 417 |
| 1090 | air recovery | no match: let the fall chain run, then the quick get-up 59-66 |

Inside the ranges: the flinches 50 / 51 / 54 / 56 are WO3U 67 / 68 / 69 / 70, but WO3U attack data can only ask for 0x1FF and let the pick choose. Knock-downs 1000-1026 map even to 416 and odd (from behind) to 417. Stagger 1010 / 1011 is 491. Airborne 1040 / 1041 / 1042 are 384 / 385 / 386-387, again through 0x1FF. Lying 1065 / 1066 is 425 / 426, and bounces 1060-1063 are 420 plus direction. In SW4 the reaction motion comes from +0x36 / +0x38. The SW4 "93 plus reaction value" lookup indexes the hit effect list at +0xD80, not a motion.

**Mounted musou in Samurai Warriors 4** (SW4 PC exe; Ghidra addresses). FUN_7ff625f85450 handles musou on horseback (unit +0x9F8 bit 59): at 0x7ff625f8587c it requests action 164, or 165 when life is under 25 %, and sets +0xA00 bit 21. 164 and 165 continue to 167 through their next field. FUN_7ff625f7bdd0 starts a 5.5 s timer (+0x630) that f85450 counts down; when it runs out, 0x7ff625f7c3fc sets the pending action to a fixed 168 for both normal and true musou (the horse gets 70). Nothing in SW4 requests 166 or 169: no literal, no computed call site, and no next or transition entry in files 1953, 1954 or 2120-2124. WO3U's mounted musou (Musou_BeginHeldMounted 0x7D480: 0xB9 / 0xBA, then 0xBB by next, finisher 0xBC / 0xBD) therefore maps 185 / 186 / 187 to 164 / 165 / 167 and 188 to 168. Open: a runtime action swap list (FUN_7ff625f84130, record +0x120) was not traced.

**Weapon element in Samurai Warriors 3** (SW3 Wii decompile). SW3 has no per-attack element flag. FUN_8007de98 rolls the element once per attack chain, on action entry, and only while the gauge is full (unit +0x4B8) or in musou mode (unit +0x50C bit 0x800000). The move's category comes from its sec 2 +0x0C class byte through FUN_8006ce2c (plus sec 1 +0x18 bit 0 for horse moves); class byte 0 means the move cannot roll. The chance per category is in the unit's +0x484 table. FUN_8007d418 then applies it per attack with a hit window; sec 2 +0x54 is a fixed element that replaces the roll when non-zero. Open: the writer of unit +0x514 bit 0x4000000, which could also stop the rolled element, was not found.

### G1A

A scan of the four numbered archives identified 61,989 G1A headers with version 0042 and a size that fits the containing entry. The u32 at +8 counts 16-byte units. Of these headers, 60,286 are in motion cartridges and 1,703 elsewhere, including 599 in file 10059. All 1,205 type 0x0101 records have one track at +0x30 and opcode 0x66 at +0x40. Times are in seconds, rotations are quaternions. Musou camera clips use the same container: version 0042, type 0x0101, one track with opcode 0x66 (9 cubic-spline components: camera position, look-at target, roll, field of view and a weight).

Camera clips from Samurai Warriors 4 (checked in Samurai Warriors 4 data) use the identical format, so they load as they are.

### Motion ids and slots

The motion pack manager (`CMotionCartridgeDataMgr`, vf1 at 0xC53A0) places motion id m (archive entry 6783 + m) by range:

| Motion ids | Where |
|---|---|
| 0-624 and 635-924 | pooled slots of 0x70 bytes, first free slot |
| 925-1011 | one fixed shared slot |
| 625-634 and 1012 up | array at +0x90, index m - 625, no bound check seen |

The slot calculation and archive contents are separate. In the 1,012-entry range 6783..7794, 1,010 files contain six-item cartridges. Files 7759 and 7760 are two-byte placeholders. The next file, 7795, starts with a G1M model. In 7795..8382 alone, 395 entries start with G1M and 183 with G1T. Do not assume that 6783 + m contains motion data for m ≥ 1012. The resource table holds at most 96 motion cartridges at once and drops requests past that.

### Motion memory and compaction

World set-up builds a motion allocator at world +0x268. It takes all of its parent allocator's free space minus 0x47FF1 bytes as one block, with 120 entity slots (0x60 bytes) and 120 block records (0x20 bytes: data pointer, id with -1 = free, start, size). When all 120 records are in use, a unit that needs a new pack waits to spawn.

Freeing a block (0xC65E0) sets a "needs compaction" bit. MotionPool_Compact (0xC6650) then moves up to three used blocks down per call, fixes each block's internal pointers by the move distance, merges free neighbours, and calls the world's relocation callback (World_RelocateMotion, 0xC50F0). That callback walks every place that can hold a pointer into the moved range (the unit list, 392 records of 0x130 bytes, groups of 0x490-byte records and more) and adds the distance. Any code that keeps a pointer into motion data across frames must read it again after a compaction.

Before a unit spawns, Spawn_ResourcesReady (0x5BAC0) asks the motion slot tables at world +0x1B0 (0xC62E0) whether the unit's motion set fits. Those tables are fixed lists of 612 entries x 0x18 bytes, set up by 0xC41B0.

## Timing

Actions run on a 60 Hz clock: the unit's current motion frame is unit +0x78 and its end frame +0x7C. Samurai Warriors 4 uses the same 60 Hz action clock, so frame counts carry over one for one (checked in both games). When the engine samples a motion it divides the frame by 60.0, the float at RVA 0xADFCB8 (bytes 00 00 70 42; 82 code sites read it), to get seconds. Every pose writer does this, the animal and vehicle writer (0x24430) included: it loads the constant at 0x24463, 0x24671 and 0x248AD and divides at 0x24511, 0x24595, 0x245FA and 0x24BF0. The 0.5 it multiplies by at 0x248BE scales unit +0xD8. A motion header whose +0xD low nibble is 1 stores its length in seconds, and the engine multiplies it by 60.

## Building a pose: commands and ops

Each frame, every model with a pose source adds one record to a pose command queue, and its model object writes the ops for that record. The ops are byte codes; each takes a payload of 0 to 40 bytes (sizes in "Queue capacity" below):

| Op | Meaning | Written by |
|---|---|---|
| 0x17 | sample a motion at a time into the pose | model objects, animals |
| 0x14 | blend-sample a motion with a weight (24 bytes) | model objects (0x467F3..0x469ED) |
| 3 | two-motion blend into pose buffer A (payload 0x20: two pointers, three floats), body 0x4EEFF0 | |
| 0x16 | sample into pose buffer B (payload 0x18: two pointers, two floats), body 0x4EFA90 | |
| 0x15 | sample into pose buffer B (payload 0x10: one pointer, two floats), body 0x4EFCA0 | |
| 0x13 | per-bone masked sample-and-blend of a motion into the output pose (mask bytes from payload +8; body 0x4EF4D0) | animals and vehicles |
| 0x1A | applies a pointed array of 16-byte entries (payload: count, pointer), 9 entry kinds, each writing or adding into one bone (body 0x4ED7A0) | animals and vehicles |
| 0x12, 0x1C | copy joint transforms between the scratch and a caller buffer | per-frame emitters (0x12); no writer of 0x1C found |
| 0x19 | copy the skeleton's bind pose into the scratch | record runner |
| 10 | skeleton step, no extra tracks | 0xE6870 |
| 0xD, 0xE | cloth steps sent to the cloth worker pool | 0xE6870, 0xE6690 |

### Cross-fade, overlay and root motion

ModelObj_EmitPoseSamples (0x467A0) is the shared pose writer of 19 model-object classes:

- Cross-fade (frame +0x78 below 0, blending allowed, a previous motion at +0xA0): sample the old motion at +0xA8, blend in the old secondary motion (+0xB8 at +0xC0, weight +0xC4) if any, then blend in the new motion (+0x70 at +0x94) with weight +0x78 / +0x90 + 1. The frame counts up from minus the fade length to 0, so the weight goes from 0 to 1.
- Overlay (byte +0x8D set): sample +0x70 at +0x78, then blend motion +0xC8 at the same time with weight +0xD0.
- Otherwise one sample of +0x70 at +0x78.

ModelObj_RootMotionAndBlend (0x25930) moves the model by the motion's root. With bit 3 of +0xB2 set it samples the root delta of the motion at +0x70, scales it by frame step x speed (+0xF4) / length (+0x90), rotates it by the unit's facing and adds it to the position (+0x220 / +0x228). During a cross-fade with bit 2 of +0xB2 it keeps the old and new motions phase-aligned, each wrapping at its own length.

Motion_SampleRoot (0x471A0) evaluates only the root track of a motion at a time. Unit_ActionChangeRootAdjust (0x2D3C0) uses it when an action changes. It samples the root of the old motion at the current frame and the new motion at 0, and adds the root-height difference so the body does not jump.

Animals and vehicles (falcon, horse, elephant, vehicle classes) share one pose writer (0x24430). For attacks (actions 0x80 to 0x17F) and motions 900 to 1199 it samples bones 2 and 0xB of both motions, moves them into one space and lerps them by the fade weight, so the blend does not slide the body.

## The pose command queues

The scene's worker set-up (0xBADF0) creates 4 pose command queues at scene +0x68 to +0x80, all from the same config (one loop at 0xBB1A0..0xBB1BF, the only caller of the constructor). Each queue has its own thread (priority 4, stack 0x10000) and is double-buffered. The config it passes holds 0xC0 (192) at +0x18; the immediate sits at 0xBB174.

### One heap block per queue

The queue constructor (0x569AA0) makes a single heap allocation per queue:

size = (cfg +0x18 + 2) x 0x30 + ((2 x command bytes + 0x57) rounded down to 16)

| Part | Size |
|---|---|
| "OM00" header | 0x48 bytes |
| two command buffers | command bytes each (a weighted sum of 30 budget fields x 8, rounded to 16) |
| queue object | 0x58 bytes in a 0x60-byte slot (the "+ 2" records) |
| joint transform scratch | cfg +0x18 x 0x30 bytes, pointer stored at queue object +0x50 |

The 30 budget fields are built at 0xBB0CC..0xBB15D and passed to the constructor. Stock values: 0xD5 for fields 0, 5, 7, 8, 12, 13 and 18; 0x1AA for fields 14 and 16; 0x27F for fields 10 and 17; 5 for field 9; 2 for field 11; 0 for the rest. The constructor weighs each field in 8-byte units (0x569AD3..0x569B78): field 0 by 6 (0x30 bytes, the record header), field 3 by 5, fields 2, 16 and 21 by 4, fields 5, 15 and 24 by 3, fields 8, 19 and 29 by 1, fields 9 and 11 by 0, every other field by 2. That gives (sum x 8 + 15) & ~15 = 0x11790 (71,568) bytes per command buffer. Which field belongs to which op is not proven.

With the stock 192, the scratch is 192 x 0x30 = 0x2400 bytes per queue. A joint transform record ("TRS") is 0x30 bytes: scale at +0, rotation quaternion at +0x10, translation at +0x20.

### Running a record

The queue thread (0x56A3F0) runs its records one after another through PoseCmd_RunRecord (0x569D20), 16 per pass with a yield between passes. PoseCmd_RunRecord switches on op byte - 1 through a 33-entry table at 0x56A360 (bound test at 0x569E70). Op 0x1C (case 0x56A28A, jump-table entry 27 at 0x56A360) joins op 0x12 at 0x56A123: it reads the record's model (record +0 -> +0x40 -> +0x10) and LOD word +0x20 like op 0x12, and consumes a 16-byte payload (a direction dword and a buffer pointer; rbx += 0x10 at 0x56A144 / 0x56A15A). One thread per queue means one record at a time per queue, and every record reuses the same scratch. The 192-joint limit therefore applies per skeleton; the number of models on screen does not use it up.

For each record the runner binds two views of the scratch to the record's skeleton (skeleton index = record u16 +0x20, model = record +0):

- Sampling ops write the scratch at the joint's local index from the bone-id table (id < table length checked, local = table entry, -1 skipped). The bound is local index < joint count. Nothing checks the scratch size.
- Ops 0x12 and 0x1C copy count x 0x30 bytes between the scratch and a caller buffer, where count is the skeleton header's main joint count (the joints without physics chains, see [07-models-g1m.md](07-models-g1m.md)). Op 0x19 (Anim_CopyTRSRecords, 0x4EE3C0) copies the bind pose with the same count.
- Skeleton_BindPoseToMatricesMasked (0x4F14D0) turns the bind pose into matrices only for joints whose mask byte is 0, so animated joints keep their sampled matrices. The unmasked version (0x4ED9C0) converts every joint.

So a skeleton must have at most 192 joints in total. A skeleton with more main joints overruns the scratch on every copy; a skeleton with more total joints overruns it as soon as a motion targets a joint past 192.

### Queue capacity

Each command buffer is 0x11790 (71,568) bytes, and each queue has two that the flush swaps (0x56A8BF..0x56A8E6). A buffer descriptor is {base +0, capacity +8, used +0xC, record count +0x10}; one sits at block +0x18 and one at +0x30, and queue +0x30 points at the active one. A queue whose heap block cannot be allocated is NULL (0x569BA4 -> 0x569D03 returns 0, stored at 0xBB1B4), and the opener 0xB16F0 dereferences it.

The capacity is in bytes, so the number of records depends on their size. A record is a 0x30-byte header followed by its ops' payloads in the same buffer. Payload bytes per op, from the runner's jump table 0x56A360:

| Payload | Ops |
|---|---|
| 40 | 1 |
| 32 | 2, 3, 0xE, 0x13, 0x21 |
| 24 | 8, 0x14, 0x16 |
| 16 | 4, 5, 7, 9, 0xA, 0xD, 0x10, 0x12, 0x15, 0x17, 0x18, 0x1A-0x1E |
| 8 | 0xF, 0x11, 0x20 |
| 0 | 6, 0xB, 0xC, 0x19, 0x1F |

Six opener sites start a record, and every writer's payload bumps match these sizes:

| Opener | Record | Largest record |
|---|---|---|
| 0xB16F0 | model, pass 1 | 0x30 + 176 = 224 bytes |
| 0xB2060 | model, pass 2 | 0x30 + 112 = 160 bytes |
| 0xB26D0 (two exclusive branches, 0xB2797 for view 3 and 0xB28C0) | model, pass 3 | 0x30 + 88 = 136 bytes (view 3: 0x30 + 72) |
| 0xB0240 | dynamic mesh, pass 1 | 0x30 |
| 0xB0330 | dynamic mesh, pass 2 | 0x30 + 40 |

Records are spread over all four queues in three passes per frame, and each pass ends with a flush of all four (0xBC3D6..0xBC3EB, 0xBC771..0xBC786, and after the pass-3 loop):

1. ModelList_BuildFrame (0xBC210) clears the per-view, per-queue counters (manager +0x17A580, 0x50 bytes). It queues every model with a pose source, without culling, on the queue with the lowest counter among 0..2 for its view (+0x58A), stores the choice at +0x58C and opens the record with 0xB16F0. Dynamic meshes (list at scene +0x133D08) go round-robin over queues 0..3 to 0xB0240.
2. 0xBC400 picks the least-loaded queue among 0..3, except that an attached model (+0x1F0 non-zero) takes the +0x58C of its root (found by walking +0x1B8). Records go through 0xB2060; dynamic meshes go round-robin over 0..3 to 0xB0330.
3. The callers loop the models again (for example at 0x99FEA) into 0xB26D0, each on its stored queue +0x58C.

Each model counts once per pass: a body, each weapon model and a horse body are separate records. Dynamic meshes come only from a 100-slot array at scene +0x115FC0, so there are at most 100. In pass 1 a queue gets at most about a third of each view's models plus 25 dynamic meshes. In passes 2 and 3 attached models follow their root, so a root with many attached models can put all of them on one queue.

Every opener checks only `used + 0x30 <= capacity`, the header. When that fails it still jumps into its op-write path, which stores the op bytes through builder +0x38 = 0 (address 0x28 + n, near NULL) and appends the payloads past the buffer. Payloads after a header that passed are never checked either. A full queue therefore crashes the game; no record is dropped.

## Sampling

- Anim_EvaluateTRS (0x4EF4D0) writes a joint's transform at buf + local index x 0x30.
- AnimTrack_Evaluate (0x4FD420) stores the joint's local index as its output slot.
- Anim_SampleScaleKey (0x502650) fills the whole 0x30-byte transform record (position, rotation and scale).
- The stub at 0x501540 executes `ret 0` (C2 00 00). The zero specifies no extra stack cleanup. RAX keeps its incoming value, as confirmed by emulating the instruction with four different inputs. The real sampler code starts at 0x501550. Anim_BlendMotionPair (0x4EEFF0), Anim_SampleMotion (0x4EFA90) and Anim_SampleRotationTrack (0x4EFCA0) call the stub first.
- Those three are the bodies of pose ops 3, 0x16 and 0x15, each with one caller in PoseCmd_RunRecord (0x569F50, 0x56A1F9, 0x56A1CF). Op 3 calls 0x4EEFF0, which makes four direct calls in order to 0x502650, 0x501EA0, 0x5028E0 and 0xE8580. This sequence appears twice (0x4EF100..0x4EF1B0 and 0x4EF256..0x4EF307), which fits a two-motion blend into pose buffer A. Ops 0x16 and 0x15 use 0x5020E0 (0x4EFA90 also 0x502790) into pose buffer B.

## Per-frame pose buffers

The same set-up also allocates three per-frame pose buffers, each a {pointer, used, capacity} triple at manager +0x0, +0x18 and +0x30. Each buffer is 0x400000 bytes (4 MiB) in the main mode and 0x100000 or 0x80000 bytes in the other modes. Posed models take space from them with a bump allocator:

- ModelList_AddModel (0xB1620): for player-type models, jc x 0x30 bytes for a saved pose (stored at model +0x5A8), used as the destination of op 0x12.
- DynMesh_AllocVerts (0xE6F00): jc x 0x40 bytes of bone matrices plus, per LOD set, (palette total, LOD set +0x1C) x 0x30 bytes, or x 0x60 when the set's skin mode is 1 and the record asks for two ([07-models-g1m.md](07-models-g1m.md)).

Both return NULL when the buffer is full, and the callers do not handle the NULL: the copy still runs and the game crashes. A 192-joint model takes at least 12 KB of matrices (21 KB if it is a player-type model); a 114-joint model takes about 7.3 KB. The sum over every model drawn in a frame has to fit in one buffer.

### Skel_BeginFromModelPose and the frame arena

Skel_BeginFromModelPose (0x6A90C0) takes bones x 0x30 + bones x 4 bytes from the model list's frame arena (list +0). When the arena is full it gets NULL and still writes every bone record through it. It fails for the same reason as the pose buffers above, when too many posed models are drawn in one frame.

## Bone overrides after sampling

Model_OverrideSixBones (0x2E1F0) rewrites the matrices of skeleton bones 15, 16, 61, 62, 63 and 64 for a drawn model, after the body motion. Its only caller is 0xB2AD4 (in 0xB29B0), and it runs when model +0x58A is 0, model +0x57C bit 3 is clear, model float +0x510 or +0x514 is above 0, actor byte +0x188 is 1 and the actor kind +0x48 is 0xBE, 0xCE or 0xDD. The bones come from the table 0xAE2440 (15, 16, 61, 62) plus 63 and 64 as immediates. For each bone, L is identity, or the bone's track in the actor's own current body motion (+0x70) at frame +0x78 / 60 through 0x4FD420 when the actor has a model block (+0x40); a motion with no track for that bone falls back to track entry 0. The new rotation is Rx(90 degrees) (constant at 0xAE1760, separate calls to 0xE86D0 at 0x2E22D and 0xE8810 at 0x2E46D) x L x bone 12's matrix (0xC120), multiplied through 0xE8580 at 0x2E489 and 0x2E492, with the translation kept, and the model is re-skinned (0x4F3480 / 0x4F2250 / 0x4F2840). Actor +0x48 is unit table field 3 (spawn path 0x3CA50 -> 0xE3A0 / 0x4F7C0): 0xBE is section 145's Orochi demons (Pestilence 1442, Flood 1443, Brimstone 1446, Diamondback 1450, Yellowbelly 1460 and others, 31 rows; model 8152), 0xCE the generic soldiers (Corporal 1776, Privates 1834 / 1836, Cavalry 1839, Engineer 1841, Thrower 1842, Messenger 1845, Qigong Sorcerers 2077 / 2078, Majors 2177 / 2178, 13 rows; model 8168) and 0xDD the Orochi soldiers (1491, 1873-1885, Defense Captain 1773, Base Captain 1884, 37 rows; model 8183). All three models share one 97-joint skeleton, in which bone 12 is the chest (parent 11, the waist), 15 / 16 the shoulder roots, 61 / 62 chest-front helpers and 63 / 64 upper-back helpers, all children of 12; so the override is normal forward kinematics plus a fixed quarter turn. Actor +0x188 = 1 means the actor is playing an event (cutscene) motion: only the event player sets it (0x2C8BBB, 0x2CA5D1, 0x2CCAF8 / 0x2CCC98 / 0x2CCCE6, 0x2CE412 / 0x2CE7BE / 0x2CE960), and 0x27930, 0x29DF0 and 0x69AA0 skip their update while it is 1. So the override runs only for these three kinds during event playback. Stock bug: when a bone id is missing from the model's joint map, the joint index is -1 (0x2E4BF) and the function writes one matrix before the array. Every static writer of +0x188 stores 0 or 1 (0x2C9B55, 0x2C9E8B, 0x2CE96C, 0x9EDDD), although readers handle more: 0x9CEF7 treats 1..3 as visible in an event, the pose builder at 0xB1CDD emits a frame-0 bone-height op and a vtable op for value 3 with motion below 700, and the event end 0x2D1B40 clears +0x57C bit 3 on cast part models. Live, over about 600 s of battle in two runs, with a musou, nothing wrote player 1's +0x188, 0xB1CE5 read 0 on all 29,660 passes and 0x2D1BEA never ran; no event cast player 1, so the event-end case is unchecked. An event's cast list is u16 +0xE of the 16-byte records in scene section 0x11, one per section-1 actor: EventScene_ParsePart 0x2C6D40 stores the section at slot +0xD0 (0x2C77DA), the part start 0x2CB3D4..0x2CB4B6 copies it to player +0x10 with the count at +0x138, and 0x2CA440 reads player +0xE0 / +0x13C. An event's id comes from file 32 item 21 block B (which starts at 0x170): op 80 (0x18C610) -> 0x1C94E0 -> 0x2C8310 stores the scenario's scene index at player [0xBC8078] +0x1BC and the global event id, byte [[0xBC4D48] +0x35ACC4 + scenario x 4 + index], at +0x1B8; 0x18C610 also sets [[0xBC2CB0] +0x12768] = 1, and returns early when the event's bit in [[0xBC4D48] +0x34C30] and option +0x5136C bit 2 are both set (probably "already seen, skip"; not decoded). The cast flag is stored by 0x2CA5D1 (byte +0x188 = 1) in 0x2CA440; 0x23BCD in CActData vf1 is the actor reset (dword +0x188 = 0xB4000000), not event code. Scenarios whose event cast includes a kind-0xBE unit that the battle also places: scenario 44, scene 49 (unit 1456, through trigger 12, a gather whose conditions are partly decoded) and scenario 332, scene 72 (units 1450 / 1451, through op 400, possibly the opening event); scenario 333's trigger 5 points at index 1, which is 0xFF (no scene). (An earlier table read block B at 0x15C, putting every scenario's row 5 scenarios late; the scenario 338 and 49 picks came from that error.) Live in scenario 338, after its trigger 74 chain (slots 30 / 27 / 31 defeated, the team in grid cells 58-59 x 37-39), the global event went from -1 to 9 and the cast store marked 4 actors of bodies 0x6C / 0x74 / 0x7A / 0x7F, matching stock scene 9's cast (108, 116, 122, 127); 0xB2ABA ran 4,215 times on them and 0xB2AD4 / 0x2E1F0 never ran, as expected for a cast of none of the three kinds. 0x2C9030, which swaps a cast type that maps to the player's character for player 1, is still to check. **Seen live** in scenario 332's opening event (global event 72; team 31 / 58 / 136): the cast store ran 34 times, marking among others a kind-0xBE actor (cast as 1450, then re-cast as 1451) and a kind-0xDD actor (type 1882); 0xB2AD4 ran 4,960 times with dword +0x188 = 0xB4000001, and 0x2E1F0 ran 4,959 times over 132 s, every frame of the event (4,518 on the 0xDD actor, 441 on the 0xBE actor; [rcx+0x88] = -1.0 each time). The op 80 flag [[0xBC2CB0] +0x12768] stayed 1 for about 171 s, which marks the event's span. 0x2E1F5 and 0x2D1BEA did not run after this event. Values 2 and 3 are never set on an actor in stock: the only writes of 2 or 3 at that offset are on other objects (0x30754A = 3 in the CBattleResultMission constructor 0x3072D0, 0x413B88 = 3 in CNarrationWindow vf10, 0x63CA02 = 2 on a stack local in 0x63C540), every actor writer stores 0 or 1 (the register sources at 0x2C9B55 / 0x2C9E8B / 0x2CE96C / 0x9EDDD are zero; CActData vf1 0x23BC3 writes dword 0xB4000000; 0x123870 / 0x124F98 is a save / restore copy), so the value-3 readers 0xB1CDD and 0x2D1BDD are dead in stock (the scan does not see stores through a pre-offset pointer or memcpy). Cast swap 0x2C9030: each cast record is gated on byte 0 == index, byte 2 == 0 and mode bit 2 clear, and compares the cast's body (runtime record +0xA = file +6; 0x26A900 builds the runtime copy) with player 1's (copied by 0x9A270 to [BD48] +0x31220, body at +0x3122A). When both are below 0xFF and equal, the roster (BD +0x97160) entry for type 1986 (the player placeholder) gets player 1's actor and the cast type is dropped (nothing spawns); otherwise the roster is searched for the type, or a new event actor is made (0x118 bytes), and then 0x2CA5D1 sets +0x188 = 1. Stock playable sections 0..144 use bodies 0..135 and 230..238 only, so no stock event loses a 0xBE / 0xCE / 0xDD cast; an extension officer whose body equals a cast body would replace that cast member.

## Player foot IK

CActPlayer vf98 (0x49C30) runs foot IK on the leg bones by fixed id: 3, 5, 7, 9 for one leg and 4, 6, 8, 10 for the other (hip, knee, ankle, toe in that order). The ids are not checked against the skeleton's joint count, so a ported skeleton has to keep these joints at these ids.

Foot IK runs only where CActPlayer vf99 returns true. The actor has a player bit set (+0x148 & 3) and mode bit 0 is clear. That limits it to at most 2 units (the human players).

The solve path:

- IK_UpdateChain (0x4B2E50): when the target offset is within a small range on every axis, no IK is needed; it copies the rest pose to the output and marks the chain solved. Otherwise it halves the target, rejects degenerate lengths, honours the enable bytes (+0x1F0, +0x1C0) and the limit (+0x1C8), and calls the two-bone solve.
- IK_SolveTwoBone (0x4B34A0): measures the upper and lower segment lengths from the joint points, applies a law-of-cosines reach test, picks the bend side by the sign of a pole dot product, and sets the solved flag +0x1C1. It returns 0 when the target is out of reach.

## Hard limits

| Limit | Value | Where (RVA) | Past it |
|---|---|---|---|
| Joints per animated skeleton | 192 | 0xBB174 (size), 0x569D20 (use) | scratch overrun on copy or sample |
| Pose command buffer | 71,568 bytes per buffer, 2 per queue, 4 queues; records of up to 224 bytes | six openers (0xB16F0 and five more) | op byte written near NULL, payloads past the buffer, crash |
| Pose queue heap block | one per queue, from the manager's heap | 0x569BA4, 0xBB1B4 | NULL queue dereferenced by 0xB16F0 |
| Per-frame pose buffer | 4 MiB (main mode) | 0xBADF0, 0xE6F00, 0xB1620 | NULL, then crash in the copy |
| Frame arena for Skel_BeginFromModelPose | bones x 0x34 per call | 0x6A90C0 | writes through NULL |
| Motion pack entries | 511 | cartridge entries | 0x1FF read as empty |
| Motion allocator block records | 120 | 0xC6410 | unit waits forever to spawn |
| Motion cartridges held | 96 | resource table | request dropped |
| Foot IK leg bones | 3/5/7/9 and 4/6/8/10 | 0x49C30 | wrong joints bent |

## Unknown / unproven

- **Settled:** ops 3, 0x15 and 0x16 read a packed cubic-spline motion format: 16.16 time, binary key search, coefficients c0..c3 packed as three 20-bit values plus a 4-bit exponent, and track types rotation (axis x angle), translation and scale. Op 3 pairs joints by index, 0x16 uses a mask byte (2 overwrite, 3 blend) and 0x15 blends all. Nothing in the exe writes ops 3, 0x15, 0x16, 0x1B, 0x1D or 0x1F, so stock never runs them.
- **High bone IDs in character motion packs.** Among 51,657 body clips and 8,629 weapon clips in cartridges 0..1011, 277 body clips and no weapon clips name bone IDs of at least 114. The seven motion IDs and clip counts are 150 (90), 295 (71), 473 (23), 618 (2), 627 (7), 776 (65) and 921 (19). Only the first four occur in words 1..6 of file 10102, all in row 205. IDs 776 and 921 follow the two Duel formulas for character 141 (Hundun). Body 8104 has 174 main joints in one layer. The absence of 627 from file 10102 leaves other load paths unconfirmed. File 10102 (255 rows x 7 shorts, copied to the hub static exe+0xC07650 +0x4EBF6 by 0x58390, indexed by moveset section) holds motion pack ids in words 1-6 (archive 6783 + id, 0x55364): battle loads words 4-6, the Gallery loads 1-3, and Duel uses 635 + c / 780 + c. For mods: do not pair moveset 205 with a body that has 114 main joints (such as 8044).
- **Settled:** no code emits op 0x1C. A byte-wise .text scan (not limited to .pdata) of every byte store to [base (+ index) + 0x28], each checked as a real instruction, finds op stores (each followed by the +0x48 bump) of 0x7, 0x8, 0xA, 0xB, 0xD-0x10, 0x12-0x14, 0x17, 0x19 and 0x1A only, and no 0x1C store of any width. It also ran 0 times in a crowded battle.
- **Settled:** the model faces +Z (measured), so bones 3, 5, 7 and 9 are the left leg and 4, 6, 8 and 10 the right.
- **Settled:** the 3-joint IK solver belongs to the player actor: CActPlayer vf101 (0x49E80) calls 0x6AA1E0, which reaches 0x6AE440.
- **Settled:** the 612-entry lists are per-cartridge loaded-motion tables (add 0xE03C0, find 0xE04D0). More than 612 fails the load; the stock maximum is 142.
- **Settled:** the budget fields at 0xBB0CC only size the buffer (0x11790 bytes). No field maps to an op at run time.
- **Settled (stock crash risk, reachable in code, not seen at run time):** a pose record header is 0x30 bytes with 8 op slots. Writers bump builder +0x48 with no check, and the runner 0x569D20 stops at 8. The body path 0xB16F0 -> 0x24430 (vtable +0x20, cross-fade branch) -> 0xB19F0 -> closer can emit 0x19, 0x17, 0x13, 0x1A, 0x13, 0x1A, 0x1A, 0x1A and then 0xB or 0x12 as a 9th op (unit type 0xEB adds a 10th). The 9th overwrites the low byte of the first motion pointer; a 0x12 closer or the 0xEB case misaligns every later record in the queue. More units on screen make it likelier. The header size appears only at the six take sites (`lea eax,[rcx+0x30]` at 0xB026D, 0xB0367, 0xB183A, 0xB237B, 0xB27B4, 0xB28DD), the six matching header checks, the six slot clears and the runner (payload start 0x569D47, slot limit `cmp esi,8` at 0x56A31F). The runner reads header +0x00, +0x08, +0x10, +0x18, +0x20, +0x22 and +0x24, and the op bytes from +0x28. Ops 0xD and 0xE pass the header pointer to the cloth task ring (producer 0x56A590; entry +0x18 payload qword, +0x20 float time step, +0x28 job counter, +0x30 header, +0x38 extra). Its only consumer, the worker loop 0x569750, reads header +0x00..+0x23 only, steps the cloth (0x57CD90), runs the op 0xA handler 0x4F3480 when the extra is non-zero, and then decrements the job counter that the flush waits on (0x56A8A5..0x56A8BD). Ops 0x13, 0x17 (0x4F0720), 0x19 (0x4EE3C0) and 0x1A work in place on the one output pose at context +8 and keep no state per op, and the runner's frame has no array indexed by op number, so the slot count is the only thing sized for 8 ops. A fix widens the header to 0x38 (16 slots): the header size at six builder sites (0xB0258, 0xB0354, 0xB1825, 0xB2366, 0xB279F, 0xB28C8 and their pairs), the matching clears, the runner payload start 0x569D47 and the limit at 0x56A31F.

### Status 0x20: timed self-buff from the unit's own attack

Status type 0x20 is added only by a unit's own attack data, through AddOrSet 0x632F0 at the channel start frame (from 0xD2AF0): attack +0x55 kinds 5 / 8 through Motion_EffectA 0xDB1D0 (0xDB3A6-0xDB3D3, source 4), and kind 34 through Motion_EffectB 0xDB7C0 (0xDC085-0xDC0AD, source 3). No other adder passes 0x20 (indirect adders are not ruled out). Its duration is attack +0x56 seconds x 60 frames (so +0x56 is a duration here, not an event frame); using it again refreshes to the longer value and does not stack. It ends by countdown (0x62DF0), on a drop hit (0x2B7D0, which cuts every status by 10000) or at unit reset (0x3CEA0). Readers, from all 202 calls to 0x64000: 0xD6000 (0xD60A3-0xD60BB) and 0xD73E0 (0xD749F-0xD74B6) run bullet channels and sub-attack triggers when attack +0 bit 19 is set or the status is present; channel B in 0xD6000 (0xD634A-0xD6376) and the weapon-part hide 0x2F2F0 (0x2F449-0x2F459) need the status for attacks with bit 51 (+4 bit 19); 0x423E0 shows aura effect 0x55C on unit kinds 0xD / 0x81 that have a source-3 status; and 0xB2E30 (0xB38A1-0xB390A) sets model draw mode 1 when the status meets weapon type 0x10. In stock, 21 packs grant it, mostly from action 0xDA, for 6, 7, 12 or 20 s, and those characters' normal attacks carry bit 51 with a channel-B bullet, so the buff makes their normal attacks fire extra bullets. Still open: which characters own those packs, what draw mode 1 looks like, and FUN 0x18EE0.

