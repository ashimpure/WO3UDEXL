# Save data

This file covers SAVEDATA.BIN and its companion files: where they live, the byte layout, the serializer and its stream modes, the working / committed copy pair with commit and rollback, the suspend snapshot, the importers for older saves, and which saved data is keyed by character section, by Gauntlet tactic or by weapon row. Checked in WO3U PC (Steam, current build). The layout was confirmed by running the stock serializer in load mode over a real 2,169,290-byte save: the cursor ended exactly at the file size.

Addresses are RVAs (offsets from the start of the loaded exe); they match a dumped image only, since SteamStub encrypts the code section on disk. GD is the game-data block (pointer at RVA 0xBC4D48). A "section" is a playable character's row number.

## Files and the save pipeline

The save folder is `Documents\KoeiTecmo\WARRIORS OROCHI 3 Ultimate\SAVEDATA\` (`Save_BuildDocumentsPath`, 0x27C450, CSIDL My Documents). It holds:
- SAVEDATA.BIN, the whole save;
- inputmap0.dat and inputmap1.dat, one 0xC0-byte key map per player slot: inputmapN.dat belongs to player N + 1 (format "inputmap%d.dat" with %d = slot, buffer input +0x18 + slot x 8). They are written right after a successful SAVEDATA write (0x282A50) and read back after a load (0x282970); a file whose size is not 0xC0 is reset to defaults. The keyboard binding readers always use slot 0, so inputmap0.dat also holds the keyboard layout.

The save manager is the object at RVA 0xBC4D30 (+0x28 buffer, +0x38 size). A request (0x26F610) with kind 0, 2 or 5 serializes first; a worker thread then saves (0 / 2), loads (1 / 3) or checks (7) through the CWINSaveDataSave / Load / Check classes. `SaveJob_WriteFile` (0x27B9E0) hands the buffer to `SaveFile_Write` (0x274F90), a plain WriteFile plus flush.

There is no encryption and no checksum; numbers are little-endian. An outside tool can edit SAVEDATA.BIN directly as long as the magic and the block sizes hold.

`SaveFile_OpenWrite` (0x274E50) opens with OPEN_ALWAYS and never truncates. A file written shorter than the one already on disk keeps the old file's tail past the new end. This applies to SAVEDATA.BIN, the inputmap files and the log. `SaveFile_Read` (0x275110) does not check the byte count it gets back; its caller must.

## Stream modes

Every block is serialized one element at a time through a stream object: +0x10 cursor, +0x1C mode. Mode 0 writes little-endian, 1 reads little-endian, 2 writes byte-swapped, 3 reads byte-swapped. The swapped modes exist for big-endian (console) save images. The same serializer function both writes and reads, so the layout below is the same in both directions.

## SAVEDATA.BIN layout

`Save_Serialize` (0x2488F0) writes the blocks in this order. Memory addresses are the committed copy.

| File offset | Size | Memory | Serializer | Content |
|---|---|---|---|---|
| 0x0 | 4 | GD+0x10 | 0x2465B0 | magic 0x140318F1 (version 0x14031801 OR 0xF0); any other value fails the load |
| 0x4 | 0xEBF4 | GD+0x42760 | `Save_SerializeProgress` 0x25D060 | general progress block |
| 0xEBF8 | 0xF0 | GD+0x51360 | `Save_SerializeProfile` 0x2691D0 | settings and profile |
| 0xECE8 | 150 x 0x2B0 | GD+0x51AB0 + i x 0x628 | 0x258CA0 | per-character records (150 sections) |
| 0x28008 | 4 + 0xA0000 | GD+0xA50B0 / +0xA50C0 | inline | suspend snapshot (only when GD byte 0 is 0) |
| 0xC800C | 145 x 16 x 0x1C | GD+0x1DADB0 + i x 0x6C0 + j x 0x40 | 0x26C8C0 | weapon inventory, 16 weapons per officer |
| 0xD7DCC | 0x1AC | GD+0x35B32C | 0x2629C0 | Duel block: owned-card bits, decks, presets; gates the rest |
| 0xD7F78 | 0x79E | GD+0x370626 | `SaveBlk79E_Serialize` 0x264D40 | Gauntlet progress head |
| 0xD8716 | 150 x 4 | GD+0x370DC4 | 0x2656D0 | per-section u32 |
| 0xD896E | 160 x 0xA8 | GD+0x37101C | `GauntletSave_Serialize` 0x265AF0 | 160 Gauntlet stage records |
| 0xDF26E | 5 x 4 | GD+0x37791C | 0x2683C0 | |
| 0xDF282 | 100 | GD+0x377930 | raw bytes | |
| 0xDF2E6 | 0x2E4 | GD+0x51450 | 0x268A80 | four 13-byte names, 26 sub-records of 0x18, small fields |
| 0xDF5CA | 20 x 0x6200 | GD+0x218050 + k x 0x6200 | 0x260650 + 0x2609B0 | Customize (edit) data slots |
| 0x159DCA | 30 x 0x6200 | GD+0x292850 + k x 0x6200 | same | 30 more slots (only when GD byte 0 is 0) |
| 0x2119CA | | | | end |

Fixed loop counts set the record counts: 150 character records and 145 x 16 weapons. New characters cannot fit in SAVEDATA.BIN without changing the file layout.

The character loop stops at the first record it rejects (for example a costume value of 25 or more) and leaves every later record zeroed. One bad record therefore wipes the rest of the character data silently.

The Duel block serializer (0x2629C0) checks preset section ids against 0x95; a failing check cuts the save short at that point.

### Progress block (file 0x4, GD+0x42760)

The working copy of the same block is at GD+0x33B60; add 0x33B60 to a block offset for its working address. Fields with a known meaning:

| Block offset | Count x size | Meaning |
|---|---|---|
| +0x08 | 42 bits | story flag bits (read by 0x25F960; a new game sets bits 0, 1, 2 and 30) |
| +0x10 | bits | BGM unlock bits for ids below 0x11D except 0xB8-0xD6 and 0xE2-0xEA (0x25FA70; a new game sets 0-2) |
| +0x10DC | 0xB96 bits | bit set read by 0x25F410 (a new game sets 2903-2908) |
| +0x125C | u32 | play time |
| +0x1260 | u32 | lifetime KOs |
| +0x1378 | u32 | pooled EXP |
| +0x137C | u32 | gold |
| +0x1380 / +0x19E8 / +0x2050 / +0x26B8 | 410 x u32 each | per-stage bests: KOs, clear time (starts at 216,000 frames), party EXP, gold; written by `BattleResult_Compute` 0x30AB20 |
| +0x2D20 | 145 x 145 u16 | bond values (working GD+0x36880); every pair starts at 0 and only `Bond_Add` 0x252BB0 raises it |
| +0xD162 | u16 | story chapter 0-5 |
| +0xD258 | 150 x u32 | per section |
| +0xD4B0 | 150 x u16 | per section |
| +0xD676 | 0x19A x u16 | stage clear values (410 stages; 3 = cleared) |
| +0xDA84 | 7 x u32 | camp event seen bits (222) |
| +0xDAA0 | 0x27 x u32 | bond conversation seen bits (1,221) |
| +0xDC1A | 0x4C5 x u8 | bond conversation cooldowns |
| +0xE0E2 / +0xE0EC | 5 x u16 each | saved camp list rows |
| +0xD5DC | u16 | second currency (cap 999) |
| +0xD5DE | | set to 30 at a new game |
| +0xE110 | struct | covers the story clear bits (working GD+0x41C70) |
| +0xE7B0 | | lifetime gold |

A new game is seeded at the end of `GameData_LoadEntry32` 0x247000: the working block is zeroed, the bits above are set, stage 0's clear value becomes 1, and characters 30, 47 and 101 are unlocked (0x251E00).

The rest of the block (header, a 0x427 x u32 array at +0x34, lists from +0xE144) has a known element layout but no named meaning.

### Settings block (file 0xEBF8, GD+0x51360)

0xF0 bytes. Known fields: +0 display option, +4 / +6 / +8 BGM / SE / voice volume 0-15, +0xC display flag bits, +0x10 menu background (signed short, -2 / 0xFFFF are sentinels), +0x14 and +0x7C two 0x68-byte controller blocks (one per player, also used for the card key and pad prompts). Option bit 4 at GD+0x5136C is the network setting; bit 2 skips seen event scenes; bit 5 swaps A and B in menus. After loading, if the saved language differs from the current one the Options code wipes all 20 Customize slots.

### Character record (file 0xECE8)

Each saved record is 0x2B0 bytes of the 0x628-byte in-memory character block at GD+0x51740 + section x 0x628 (the saved part starts at block +0x370). See file 18 for the block's fields.

### Customize slots

Each 0x6200 record is a 0x98-byte header plus a 0x6168-byte body (the same size as one online storage slot). The body holds 300 entries, three arrays of 540, 100 records of 0x7C and 100 records of 0x48. `CustomData_CopySlot` (0x2626E0) copies one of the 20 own slots; 0x262800 one of the 30 others. Loading a slot copies it raw into the working edit area GD+0x15A6F0, checking only the slot index, the header scenario (< 0x19A) and locked content.

### Gauntlet progress block

Working copy GD+0x3692B8, committed copy GD+0x370626, 0x736E bytes: a 0x79E head (serialized at file 0xD7F78) followed by 0x6BD0 bytes that include the 160 x 0xA8 stage records at +0x9F6 (GD+0x369CAE). `GauntletProgress_Reset` (0x2661E0) sets the defaults.

Each 0xA8-byte stage record is five 0x20-byte team-slot records plus an 8-byte header. The header comes first in the file and last in memory. A team-slot record holds 8 u16 officer sections (0xFFFF = empty) and a u16 flags word at +0x1E. In a live run, entering the Gauntlet hub changed stage record 0's five flags words from 1, 1, 0, 0, 0 to 3, 3, 2, 2, 2 and its header byte 0 from 1 to 5.

Head fields:

| Offset | Size | Meaning | Keyed by |
|---|---|---|---|
| +0x00 | 10 x u16 (160 bits) | Gauntlet unlock bitset; `GauntletUnlock_TestBit` (0x265390) accepts s < 0x96 | section |
| +0x14 | 5 x u16 | Gauntlet party sections (GD+0x3692CC) | section value |
| +0x1E | 41 bytes | includes a name field (GD+0x3692D6) | |
| +0x48 | 4 bytes | keystones | |
| +0x50 | 150 x u8 | per-section counter, cap 99 | section |
| +0xE6 | 3 x u16 | saved tactics set (GD+0x36939E) | tactic id |
| +0xEC | 256 x u16 | tactic EXP; `0x265420` turns it into a level 0-9 | tactic id |
| +0x6EA | 16 x u16 | owned tactics bits | tactic id |
| +0x78A | 3 x 5 bytes | formation order per team | |
| +0x79A | u16 | last leader (GD+0x369A52) | section value |

The party shorts at +0x14 follow the 160-bit unlock set directly, so the set cannot grow in place. Widening its compare alone would read the party shorts as unlock bits.

## Working copy, committed copy, commit and rollback

Game data keeps two copies of the save state: a working copy that play changes, and a committed copy that the file holds.

| Data | Working | Committed |
|---|---|---|
| progress block (0xEBF8) | GD+0x33B60 | GD+0x42760 |
| character blocks (0x96) | GD+0x51740 + i x 0x628 | the +0x370 half of each block |
| weapon row records (0x578) | GD+0x8B2F0 (16-byte halves) | the other halves |
| weapon stores (145 x 16) | GD+0x1DAD90 | the +0x20 halves |
| Gauntlet block (0x736E) | GD+0x3692B8 | GD+0x370626 |

`Progress_Commit` (0x248C60) copies working to committed and writes the version word. It runs after every accepted battle result (story, free, Gauntlet), in the Duel and Musou Battlefields menus, after a failed load, and when a new mode starts over a suspend save. `Progress_Rollback` (0x248D70) copies committed back to working. It runs when a mode starts fresh, at the title and on quit to title.

Consequences:
- A battle quit before the result screen leaves the committed copy untouched.
- Saving mid-battle writes the last committed state.
- An edit to the working copy reaches the file only after a commit.
- Both functions loop over the stock counts only (0x96 character blocks, 0x578 weapon rows, 0x91 x 16 stores). Data kept elsewhere is neither committed nor rolled back.

The commit-and-save routine (0x2E4550) either captures the suspend snapshot or clears it and commits, and adds elapsed play time to GD+0x34DBC and GD+0x439BC (each capped at 3,599,999).

## Suspend snapshot

The suspend blob is GD+0xA50C0, 0xA0000 bytes. `Suspend_Capture` (0x26A390) fills it with the character blocks (0x2B8 bytes each), the weapon stores packed to 0x20 per entry, and `Suspend_CaptureBattle` (0x1C5D00): the mode struct, both trigger lists and trigger state, unit, area, base and region records, team blocks, HUD panel lists, two fields of each of the 120 placement records, and sound state. A battle can resume only what this list copies.

Resume (main menu row 7) copies back GD+0xA5150 (0xEBF8) to the working progress block, GD+0xB3D48 (0x6200) to the edit area, 145 x 0xB8 bytes into the character blocks and 145 x 16 x 0x20 weapon entries. GD+0xA50C4 holds the owning mode (0 story, 1 free, 2 battlefields).

Packing limits: `Suspend_PackOfficerRec` copies an officer's troop list into a 30-word field with no length check (more than 30 entries overwrite the record's own fields, 35 or more the next record); the "other" trigger queue area is 0x2800 bytes. The resumed trigger id is not range-checked.

## Importers for older saves

The load path recognises two foreign save sizes:

| Kind | Size | Entry | Magic | Origin |
|---|---|---|---|---|
| 1 | 0xDB955 | `SaveImport1_Run` 0x24D7E0 -> 0x24D450 | 0x11011200 | Warriors Orochi 2 (RTTI OO2_*) |
| 2 | 0x74B49 | `SaveImport2_Run` 0x251BC0 -> 0x251830 | 0x12052000 | Warriors Orochi 2 Special (RTTI OO2SP_*) |

Both use the same element stream as the progress serializer. Top-level order: Magic, a large struct block, a second block, 149 records of 0x40, then a u32. Their per-record shape is one 0x9AC (kind 1) or 0x9C8 (kind 2) record: small fields, 300 x u16, 38 bytes, 100 records of 18 bytes; kind 1 has one extra u16.

Neither importer applies anything. Both parse into a temporary heap object (0xDB960 / 0x78888 bytes), store one byte back onto itself (0x24D92B) and free the object; their sub-serializers touch no globals. The dispatcher 0x248810 then only calls `Progress_Commit` 0x248C60 and the volume apply 0x49D4C0, so the load path commits the current state. No imported field reaches game data, and the field maps (and the 149-record list) have no effect in this build.

## Keying summary

| Data | Address | Keyed by | Count |
|---|---|---|---|
| character blocks | GD+0x51740 | section | 150 |
| bond matrix | GD+0x36880 (committed GD+0x45480) | section pair | 145 x 145 |
| weapon stores | GD+0x1DAD90 | officer (section) | 145 x 27 slots |
| per-section arrays in the progress block | +0xD258, +0xD4B0 | section | 150 |
| per-section u32 | file 0xD8716 | section | 150 |
| Gauntlet unlock bits | Gauntlet block +0x00 | section | 160 bits, 150 used |
| Gauntlet counter | Gauntlet block +0x50 | section | 150 |
| Gauntlet party | Gauntlet block +0x14 | holds section values | 5 |
| tactic records | GD+0x35B700 | tactic id | 256 |
| tactic EXP, owned tactics, saved set | Gauntlet block +0xEC / +0x6EA / +0xE6 | tactic id | 256 / 256 bits / 3 |
| weapon row records | GD+0x8B2B8 | weapon row | 1400 (rows 0..0x577) |
| alchemy recipes | file 14119 | weapon id 1250 + i | 145 |
| stage clear values | progress +0xD676 | stage | 410 |
| Duel card ownership and decks | GD+0x35B32C / +0x35B3AC | card id / deck slot | |

## Hard limits

| Limit | Value | What breaks past it |
|---|---|---|
| Character records in the file | 150 | no room; the loop is a fixed count |
| Rejected character record | first one | every later record is left zeroed |
| Weapons in the file | 145 officers x 16 | no room |
| Customize slots | 20 + 30 | index refused |
| Play time | 3,599,999 | capped |
| Gauntlet unlock bits | s < 0x96 | no bit for higher sections; the next bytes are the party shorts |
| Duel preset section check | 0x95 | save cut short |
| Shorter rewrite | | old tail stays in the file |
| inputmap files | 0xC0 bytes | other sizes reset to defaults |

## Unknown / unproven

- **Settled:** progress block header (element layout from 0x25D060). +0 is the CCommonData vtable (low dword written and skipped on load, +4 not saved), +8 the story flag qword, +0x10 nine dwords of BGM bits, and +0x34 0x427 dwords: a 34,000-bit Customize content-unlock set whose only setter is 0x49E1D0 (unlock manager 0xBC8258), read by 0x2621A0, 0x3844D0, 0x384A40 and 0x3C5260.
- **Settled:** per-section arrays. The only writer is 0x3BB140, from the player-0 team members of 0xBC4D20: +0xD4B0 (u16) officers defeated in that character's last battle and +0xD258 (u32) troop KOs in it (from member fields +0x118 KOs, +0x11C playable officers and +0x120 generic officers defeated, credited in 0x1DDA30); it also fills +0xD168 (the last 10 teams, through 0x25F740) and GD+0x4240D (battles sat out, cap 10). The only reader is the camp voice-line picker 0x3E6600 (CBaseCampCharaInfoVoiceData), which tests character block +0xA0 kinds: 0 at least 300 troop KOs, 1 at least 3 officers, 2 at least 10 battles sat out, 3 in at least 4 of the last 10 teams, 4 at most 50 troop KOs.
- **Partly settled:** the lists from +0xE144: +0xE144 410 u32 per stage (set to 2 by 0x417340); +0xE7AC a camp value 100..299 (0x3BFD80 / 0x45C4D0); counters +0xE7B4 (0x30AB20, 0x375230, 0x432D10), +0xE7B8 (0x4111B0 / 0x4198C0) and +0xE7BC (0x3F0DA0); +0xE8AD 150 sat-out counters; +0xE943 an s8; +0xE944 100 bytes (0x4073F0 / 0x42EF50); +0xE9A8 (GD+0x42508) 0x200 u8, the Gauntlet material stock by material id, cap 99, added in 0x42EF50 from team +0x1648 and spent in 0x41F0F0; +0xEBA8 (GD+0x42708) a 512-bit set by material id with no code writer (only whole-block copies, the serializer and the constructor write it), read by 0x2579B0 / 0x257C50 / 0x257D40 / 0x43C130 for type-1 materials only; +0xEBE8 a 9-bit set written by trigger action 3050 (0x1914B0, used with arguments 0-8 by packs 5403, 5412-5416 and 5422), read by trophy checker 10 (0x4ECC80); +0xEBEA the alchemy-operation count, capped at 100 (+1 for each weapon, orb and item alchemy), read by trophy checkers 5 (at least 100) and 20 (at least 1); +0xEBEB a 60-bit set of team switch-in records (set by 0x35620 from 0x35430), read by trophy checker 2 (all 60); +0xEBF3 5 bytes touched only by the serializer.
- **Settled:** the profile block's first 0x14 bytes: +0 a display option, 1 or 2 (writer 0x317210, readers 0x167C50, 0x16DCC0 and others); +2 the saved language (0x2E4E60 / 0x3DF820 wipe the 20 own Customize slots on a mismatch); +4 / +6 / +8 volumes; +0xA / +0xE / +0x12 touched only by the serializer 0x2691D0.
- **Settled:** the 0x2E4 block (reset 0x268910): two 13-byte names, then 26 records of 0x18 bytes from +0x1A, byte 0 of each a one-shot flag. Record 2 (GD+0x5149A) is set when story stage 31 is cleared, record 3 (GD+0x514B2) for stage 323, record 5 (GD+0x514E2) when every story stage is cleared (all in 0x417340), and record 4 (GD+0x514CA) in the Gauntlet clear 0x42E390 when all five party sections are 0x95 or below and a kind-2 Gauntlet stage is cleared (0x266460). Nothing in game logic reads the block: the flags are byte +0x16 of records 0-3 (+0x4A / +0x62 / +0x7A / +0x92), set at 0x417C6D, 0x417C8C, 0x417D99 and 0x42EA38, and otherwise only the reset 0x268910, the serializer and a name copy touch it. +0x62 and +0x7A share their conditions with trophy checkers 11 (0x4ECCE0) and 9 (0x4ECC60), which read the source conditions, not these flags.
- **Settled:** the 5 x u32 and 100-byte blocks are the tail of the committed Gauntlet block (+0x72F6 / +0x730A; working copies GD+0x3705AE / 0x3705C2): the five active quest slots {u16 row, u16 progress} (serializer 0x2683C0) and the per-quest states (0xFF locked, 0 available, 2 done; 0x42FB90).
- **Settled:** the 150 x 4 records at Gauntlet block +0x79E (file 0xD8716) are unused storage in this build. They stay zero through a failed mission, a cleared mission and both saves, and only the constructor, destructor, reset and serializer touch them.
- **Settled:** the 1022 bytes at Gauntlet block +0x2EC and the 128 bytes at +0x70A are unused storage too: zero in memory, in both commits and in SAVEDATA after a clear. On a clear, the clear handler 0x42E390 sets stage header bit 1 (cleared), head +0x799 (a one-shot camp event id, read and reset by 0x462590), the tactic points at +0xEC + id x 2 and a stage-kind team counter. The result step 0x42EF50 adds keystones at +0x48 and the per-section counter at +0x50 + section (the defeated-officer count, bounded below 0x91). 0x42FB90 -> 0x266500 unlocks the quest map entry, +0x79A is written at every battle end, and Bond_Add 0x252BB0 adds 80 to the party pairs.
- **Settled:** the 20-slot Customize store (0x2626E0 / 0x262630) is the own store: only it gets the upload-done bit (0x375C20, header byte +9 bit 0), only its text is wiped on a language change, and the Edit save list shows only it. The 30-slot store gets no new content in this build. A download (ranking decide vf5 0x38D160 -> 0x375230; state 8 fills the edit area GD+0x15A788, state 9 copies the author to GD+0x1608CC) writes neither store and is saved only through 0x371620, into the 20-slot store. The list modes (window +0x174D0) are 2 both stores (Edit frame load, 0x36FFB0 / 0x370FB0), 0 the 20 own slots (save 0x371620 case 0x12, and the online frame's load) and 1 the 30 slots, which nothing sets. The 30-slot store's only writer is 0x262750; 0x390A80 sets header +9 bit 1 when a slot is loaded, 0x391540 deletes, and the saves in 0x38FB70 / 0x390060 cannot reach ids 0x14 and up. In mode 2, 0x391D90 greys out records whose header +0x94 differs from the session language.
- **Settled:** character block +0xD2 / +0xD3 count KO points against the thresholds 0, 1000, 2200, 3640, 5360, 7430, 9910, 12890.
- **Settled:** the battle progress record (static, returned by 0x1D3BC0). +0x3C is the Gauntlet stage bonus, read by BattleResult_Compute 0x30AD8E, BattleResult_ListWeapons 0x3006FB (the rating for the weapon-drop roll) and Team_RebuildMemberList 0x42FC46 (compared with a table word), and copied to battle setup +0x30 at 0x1BBE61. The mod's costume clamp widening at 0x2534F1 lets the values 25 and 26 reach these readers. +0x08..+0x1B and +0x1C..+0x2F are two blocks of five dword section ids (team slots), which can hold extension sections from 2207 up. About 35 functions read them; of 33 re-read, 17 are covered by the mod's hooks, 8 only copy or compare, and the rest are known open gaps: the party-member line trigger 0x1883D0 (line below 300), the bond trigger 0x194C90 (0x60D / 0x95 tests), the suspend capture KO gate 0x26A7F6 and the special camera loader 0x2BBE30 (range 0x41..0x6C).
- **Open, save corruption:** CastleFrame_EnterCamp 0x456530 calls the unlock routine 0x251E00 with the last leader. When that leader is an extension section, the routine sets a bit past the 150-bit Gauntlet unlock set at GD+0x3692B8 and corrupts the bytes after it. No mod hook covers this path yet. The stock `<= 0x95` gate before the unlock call in 0x36C680 must stay.
