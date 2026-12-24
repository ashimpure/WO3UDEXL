# Game data tables

This file covers the main data tables the engine loads at boot: the game-data pack (archive file 32, 22 items) with the unit table, character master table and weapon table, plus the Gauntlet tactic tables, growth and EXP tables, alchemy recipes (file 14119), bonds, the camp tables and the move-list text. Reference version: WO3U PC (Steam, 11 December 2026 capture).

Addresses are RVAs (offsets from the start of the loaded exe); they match a dumped image only, since SteamStub encrypts the code section on disk. GD is the game-data block (pointer at RVA 0xBC4D48). A "section" is a playable character's row number: 0-144 stock, with 150-row tables whose rows 145-149 repeat a nonzero template.

## XL tables

Most tables are XL tables, the game's self-describing format: `'XL'`, u16 version (0x13 in file 32, 0x14 in file 14099), low 16 bits of the byte size, u16 field count, u16 record count, u16 record size, u32 header size, then one type byte per field.

| Type | Meaning |
|---|---|
| 00 | u32 string offset from the end of the header |
| 02 | u16 |
| 03 | u8 |
| 04 | u32 |
| 05 | s16 |
| 06 | s8 |

XL items go through the XL reader (0x2703D0) first. Several loaders stop at a fixed count whatever the file's record count says, so extra rows in the file are never read.

## The game-data pack (archive 000, file 32)

`GameData_LoadEntry32` (0x247000) processes the 22-item pack in file 32, skipping item 5. The pack is u32 count 22, then (offset, size) per item.

| Item | Rows x size | GD offset | Meaning |
|---|---|---|---|
| 0 | 2206 x 40 | +0x19DC0, stride 0x30 | unit table |
| 1 | 91 x u8 | +0x42758 | only byte 0 is copied (a default flag) |
| 2 | 150 x 160 | +0x51740, stride 0x628 | character master table |
| 3 | 1400 x 18 | +0x8B2B8, stride 0x48 | weapon table |
| 4 | 100 x 6 | +0xA3C80 | weapon type table (CAllWeaponTypeData); the loader ignores the 6-byte rows and copies the first 240 bytes as 120 byte pairs (see below) |
| 5 | 94 x 7 (u16, s16, s16, s8) | | not unpacked by the loader |
| 6 | 16 x 23 | +0xA47C8, stride 0x20 | animal / mount data; fields 0-2 become actor stats |
| 7 | 73 x 2 | +0xA49D0 | skill table: effect id and value slot |
| 8 | 145 x 9 u16 | +0x1450C8, stride 0x134 | bond partner lists |
| 9 | 50 x 6 | +0x15A380 | battle pickup items (`Item_ApplyPickup`); type 0xB is a weapon box |
| 10 | 145 x 3 s8 | +0x15A4C1 | per-character values 0-8 used in team scoring |
| 11 | 9 x 6 s16 | +0x15A678 | mission definitions (class CMissionDefine) |
| 12 | 64 x 5 | +0x1DA3D1 | weapon attribute to up to three effect ids |
| 13 | 64 x 22 | +0x1DA510 | items / accessories; +1 effect id, +2 value slot |
| 14 | 128 x 6 | +0x1DAA90 | effect strengths: u16, s16, s16 per effect id (XL types 02, 05, 05). Both signed columns contain −1, +2 = per-level strength in 0.01 % |
| 15 | 100 x u32 | +0x1DA240 | cumulative EXP for levels 1-100 (0, 800, 1620 ... 437600) |
| 16 | 309 x 4 | +0x34A45A | BGM catalogue; the loader reads 285 rows (ids 0-0x11C) |
| 17 | 100 x 24 | +0x377998 | orbs (weapon shop) |
| 18 | 512 x 8 | +0x378618 | materials |
| 19 | 1000 x 62 (raw) | +0x34A8D0 | Duel card table |
| 20 | 145 x 28 (raw, 150 slots) | +0x359B00 | Duel character stat templates |
| 21 | raw, 2 blocks | +0x35AB68 / +0x35ACC4 | event-scene table (87 scenes, 410 scenarios); see file 15 |

Fixed loader counts: units 0x89E, characters 0x96, weapons 0x578, item 4 0x78 pairs, item 6 0x10, item 7 0x49, bonds 0x91 x 9, item 16 0x11D.

Item 4 in stock data is 100 rows of 6 bytes (u16, u8, u8, u16). The loader runs 120 times, copying 2 bytes from the XL body and advancing 2 bytes each time, into GD+0xA3C88 + i x 0x18 (+8 = index). It therefore reads rows 0-39 as 120 byte pairs. No code touches GD+0xA3C80..0xA3C9F besides the constructor (0x246F46) and the loader (0x2475C0), so the in-memory copy has no known reader.

Item 5 (stock: 94 rows, for example 300, -1, -1, 2) is skipped: the loader goes from item 4 to item 6. `GameData_LoadEntry32` is the only code found that loads file 32, and it frees the buffer at its end.

The game-data constructor (0x2466E0) gives each block a class: CAllUnitTypeData (+0x18), CCommonData (+0x33B60), CSaveCommonData (+0x42760), CAllMusouBushouData (+0x51738), CAllWeaponData (+0x8B2B0), CAllWeaponTypeData, CAllAnimalData, CAllSkillData, CSuspendData (+0xA50B0), CBond (+0x1450C0), CItemData, CMissionFix, CMissionDefine, CBGMSourceData (+0x34A450).

## Unit table (item 0)

2206 (0x89E) rows. In memory: GD+0x19DC0, 0x30 bytes per row. The file row is 40 bytes laid out by the XL types as 17 x u16, 3 x u8, u16, u8. The title scene re-initialises all 0x89E records on every visit (0x26B2F0).

- Rows 0-144 are the playable characters in section order (136-144 are the later additions, Xu Shu to Sophitia).
- In battle, rows 136-144 run as sections 200-208, not 136-144. Row 136 reads 136, 3, 171, 230, 200. PlayMode +8 holds the select id (136) while the unit's +0x50 holds 200. A tool that guards or picks a DLC officer in battle must use 200 + (row - 136). Measured live on 29 Nov.
- Fields include name, voice, model, moveset, life, parameters, jump, speed, behaviour level, weapon (a weapon-table row) and costume. Model and moveset are independent fields; among the first 145 unit rows, only rows 136..144 have unequal f3 and f4 (230..238 versus 200..208). These are different numbering systems, so a mismatch alone does not establish moveset sharing. Field readers (u16 fields counted from 0): f0 name text id (getter 0xB1F0, below 0x76C), f1 a 0-8 class (0xFFFF also occurs outside the playable rows) (0x1B1B10, role inferred), f2 voice set (getter 0xB240, capped at 0xC5, though banks load only below 0xB4), f3 body section, f4 moveset section (0x8D-0x91 are stand-ins), f5 / f7 / f9 / f11 stat bases (0x1CEA00, Unit_InitNormal 0x38C50) with the level-99 values in f6 / f8 / f10 / f12 read only as part of 8-byte copies, f16 rank (written, never read alone), f17 class (0xEAAF0, below 0x18), f18 AI type (0xEAB40), f13-f15 actor floats, f19 mount kind, f20 weapon row (0x1A350) and f21 model variant or costume 0-24 (0x1A5C0). The writer 0x221E30 (probably the custom officer editor) rewrites whole field groups, so a new character's row needs real values in every field, not only the ones battle reads.
- Officer tests treat unit types below 0x60E as officers; generic officers are ids 150..0x60D.

Row loader 0x26A900 places the file fields in the 0x30-byte record:

| Record offset | File field | Meaning |
|---|---|---|
| +0x00 | | u32 row index |
| +0x04..+0x24 | f0-f16 (u16) | f5 / f6, f7 / f8, f9 / f10 and f11 / f12 are four stat pairs; all four pairs differ by +588 in 1,379 of the 1,400 rows from 150 through 1549. No playable row follows that rule. In rows 0..144, f11 equals f12 throughout. f16 is the rank (0 / 3 / 5 / 7) |
| +0x1C, +0x1E, +0x20 | f13, f14, f15 | tenths turned into actor floats by Unit_InitNormal 0x38C50: f13 / 10 clamped to 0..50 -> actor +0x1C0, f14 / 10 capped at 50 -> +0x1B8, f15 / 10 capped at 25 -> +0x1BC (f11 feeds the +0x198 block) |
| +0x26 | f17 (u8, 0-23) | value 1 makes the unit spawn (0x1D9600) use 100.0 instead of 20.0 |
| +0x27 | f18 (u8) | AI type |
| +0x28 | f19 (u8) | mount kind (0xFF = none; 12-units-and-ai.md) |
| +0x2A | f20 (u16) | weapon row |
| +0x2C | f21 (u8, 0-9 in stock, 2,188 rows 0) | model variant: stored at actor +0x4C next to the model id (+0x48) and passed to the model lookup 0x5F7C0 (from 0x3BB90) |
| +0x2E | | runtime flags (u16) set by 0x26B2F0; bit 0 = named (name id below 0x61C or 0x708-0x76B, not 0x616; names 0x319 / 0x63F / 0x643; rows 0x337-0x339) |

## Character master table (item 2)

150 rows of 160 bytes (80 x u16). Each row is copied to GD+0x51740 + section x 0x628 + 8, inside a 0x628-byte character block that also holds the section's live progress. Fields seen from the block base:

| Block offset | GD offset (section 0) | Meaning |
|---|---|---|
| +0x08 | 0x51748 | name text id (< 0x76C) |
| +0x0A | | master field 1 (gender), a binary value across all 145 playable rows |
| +0x10..+0x1C | | four stat caps (each <= 999), each with a u16 beside it (+0x12, +0x16, +0x1A and +0x1E) |
| +0x26 | 0x51766 | faction tab 0-8 (master field 15); 9 or more = no tab |
| +0x64 | 0x517A4 | type / growth type: 0 Power, 1 Speed, 2 Technique, 3 Wonder (master field 46) |
| +0x66, +0x68, +0x6A | 0x517A6..0x517AA | skill ids (three) |
| +0x6C.. | 0x517AC | s16 slots, -1 = empty, in groups of 5 up to 25 |
| +0xCA | | unlocked flag (read by list and alchemy filters) |
| +0xCB, +0xD4 | | bit fields |
| +0xCF | 0x5180F | level |
| +0xD2, +0xD3 | 0x51812 / 0x51813 | rank bytes 0-7, points at +0xDC |
| +0xD0 | | best-value record |
| +0xD8 | 0x51818 | EXP |
| +0xE0 | | u32 counter carried into battle |
| +0xE4..+0xE9 | | six equipped slots |
| +0xEA, +0xEB | | UI and "seen" flags |
| +0xEC, +0xF0, +0xF4, +0xF8 | | personal bests; +0xFA a running total |
| +0xFC | 0x5183C | byte shown on the character view |
| +0x100..+0x106 | | bonus to the stat caps |
| +0x10C | | array of 0x18-byte entries |
| +0x370 | | committed half, 0x2B0 bytes go to the save |

Master field 1 is gender and fields 20-44 are bond-related. A new character must supply +0x0A, +0x62, +0x64, +0x66..+0x6A, the stat caps and +0x368; the rest is save progress and can start at zero. Still unnamed: +0x0E, +0x30, +0x42, +0x8C, +0xF2 and +0x108. Rows 145..149 are identical templates. Their first u16 is 145 and their next nonzero word at +8 is 858.

## Weapon table (item 3)

1400 (0x578) rows, valid rows 0..0x577. The file row is 18 bytes (tier, attack, value, weapon id, owner section; 65535 = unused, 296 rows). In memory each row is 0x48 bytes from GD+0x8B2B8. Each stock character has four standard tier rows (0..3) in addition to the special bands below. The loader (0x26C120) fills +0x08 type, +0x0A class (0 or 1), +0x0B tier 0-4, +0x0C attack, +0x0E price, +0x10 (file +8, with 1,173 zeros, 20 ones and 207 twos in stock data), +0x12 weapon id and +0x14 owner section; +0x16 is never read and +0x18 is unnamed.

| Resource | Rule |
|---|---|
| name | text table 5, string 3900 + row |
| model pack | selected by 0x5C110 using the bands below, with up to seven model and texture pairs |
| parts | file 10106 (weapon to 7 part ids), 10107 (type to 7 x (mode, bone)), 10108 (2500 part records) |
| textures | pooled slots of 256x256, 256x128, 256x64 and 128x128 (64 each); other shapes show garbled |

Code tests the row against 0x577 in several places (for example the alchemy row filter at 0x257C50); a row at 0x578 or above takes the "not a weapon" path. Commit and rollback copy 0x578 row records.

### Weapon model file IDs

The preload at 0x5B58E calls 0x5C110 with the weapon row. The following ranges come from the comparisons and returns at 0x5C120..0x5C20E. The gameplay categories below use separate tests.

| Weapon row | Archive file ID | Populated IDs in the stock indexes |
|---|---|---|
| 0..543 | 10151..10694 | 544 |
| 550..742 | 10695..10887 | 193 |
| 750..899 | 20883..21032 | 20 (rows 750..769) |
| 908..917 | 10888..10897 | 10 |
| 938..969 | 10898..10929 | 32 |
| 1000..1035 | 10930..10965 | 36 |
| 1050..1063 | 10966..10979 | 14 |
| 1100..1244 | 10980..11124 | 145 |

Within a band add the row minus the first row to the first file ID. X weapons (1250..1394) first map to the owner's tier 3 row. For section s = row − 1250 the replacement is 4s + 3 for s below 136 and 1003 + 4(s − 136) otherwise. For example, row 1386 maps to row 1003 and loads file 10933. Other rows outside the table return −1.

All 994 populated files have a 0x40-byte header starting with a u32 count of 14 followed by 14 u32 sizes. The sizes sum to the remaining file length. Across these packs 1,822 nonempty even slots start with a G1M signature and 1,815 nonempty odd slots start with G1T. A part can lack its own texture slot. See [weapon loading](07-models-g1m.md).

### Weapon row bands

Code classifies a weapon row by fixed bands, with s the owner section:

| Rows | Band | Notes |
|---|---|---|
| 0..0x21F (0..543) | tiers 0-3 of sections 0..135 | row 4s + tier |
| 0x226..0x2E6 (550..742) | its own class | tested at 0x20807B (row - 0x226 against 0xC0); meaning not identified |
| 0x2EE..0x383 (750..899) | per-section DLC weapon | row 750 + s; name from the table at 0xBC4D60 |
| 0x3CA (970) | single-row class | `cmp 0x3CA` at 0x1F4C72, 0x1F4CDA, 0x3C8005, 0x3C807F, 0x34FFF6, 0x3500F4 and others |
| 0x3E8..0x40B (1000..1035) | tiers 0-3 of sections 136..144 | row 1000 + (s - 136) x 4 + tier |
| 0x41A..0x427 (1050..1063) | class with an extra info panel | tested at 0x208091 in 0x207BF0, panel 0x203870 |
| 0x44C..0x4DC (1100..1244) | Mystic weapons | row 1100 + s |
| 0x4E2..0x572 (1250..1394) | X weapons | row 1250 + s; the alchemy recipe rows |

The weapon list line (CWeaponStructDataListLine vf3 0x1F4AC0) and the model change line (CModelChangeLine vf3 0x3C7EE0) both check the row (`cmp 0x577` at 0x1F4AE4 / 0x3C7F7B), take the name row from weapon row +0x38 (0x1F4C15 / 0x3C7FA8) and pick the name by its band. Rows up to 0x21F, the 0x3E8 / 0x44C / 0x4E2 / 0x226 bands and row 0x3CA take the text path (row byte +0x12, text string 0xF3C + row; 0x1F4CE2 / 0x3C8087). Any other row runs `add -0x2EE; cmp 0x95; ja default`: rows 750..899 read their name from the DLC name table at 0xBC4D60, 150 entries of 0x18 bytes (index row - 0x2EE), and everything else gets the default name. Rows 1036..1049 fall through to that subtraction and get the default. The same `add -0x2EE` form appears at 0x437D81, 0x402A57, 0x350100, 0x3285C3, 0x207E43 and 0x207F59.

PlayableModelReq_Add 0x4F830, for a unit id rather than a party slot (branch 0x4FE0E), reads the equipped row from the unit's record (+0x40, at 0x4FE7F) and keeps it only when it is 0x21F or below (0x4FE83), in 0x3E8..0x40B, in 0x44C..0x4DC or in 0x4E2..0x572. Any other row is replaced by the section's default weapon (0x1A440).

The weapon info code in 0x207740 computes row - 0x4E2 at 0x2078F9; when that is above 0x90 (not an X row) the rank is capped at 3 (`cmovg` at 0x20792B), and the same value feeds the X-row tests at 0x20797A, 0x2079B8 and 0x2079EC. 0x207BF0 sets an extended EXP-curve flag only for X rows (`setbe` at 0x207D7E, after the subtraction at 0x207D5D).

The officer model-key preload 0x50A40 adds a weapon term to the key. It takes the row when it is 0x577 or below and 0x578 otherwise (0x50F34..0x50F43), then at 0x50F88 adds row x 0x3128 unless the value is above 0x578. The spawn path builds its key the same way (row x 0x3128 at 0x4FF59 and 0x53167). A mod that lets rows above 0x577 through the cap at 0x50F3E also has to handle the test at 0x50F88: otherwise those rows lose the weapon term, the preload key differs from the spawn key, and the load-list entry (world +0x54920, 0x1D0 bytes per entry) is not given flag 0x400.

### Weapon stores

Not a pack item. Each of 145 officers has a 0x6C0-byte store at GD+0x1DAD90 + officer x 0x6C0: +8 is the officer id (4 x i, or 4 x i + 0x1C8 for i = 136-144), then 27 slots of 0x40 (16 owned, then 11 more at +0x400). About 40 sites read it (fusion, catalogue, lineup, purchase, sell, lot, title).

## Gauntlet tactics (file 14283)

`GauntletTactics_Load` (0x2643A0) loads archive file 14283 and memcpys its two parts using the file's own sizes, with no cap:
- part 0 to GD+0x35B700: 256 tactic records of 0xA6. Row index = tactic id = s16 +0. Rows 0..79 have kind 0, 1 or 2 at +0x98 (30, 30 and 20 rows respectively). Rows 80..255 have kind −1. Names are text 0x37C1 + id.
- part 1 to GD+0x365D00: 128 per-slot ability records of 0x22, s16 +0 = row id. A tactic points to one through +0x86 (getters 0x2ACF0, 0x90E50). Each row holds an s16 scale at +4 and up to three (kind, value, value) effects of 8 bytes from +6, plus an s16 at +0x1E; the effects apply to units in Gauntlet only (details in 12-units-and-ai.md).

| Tactic record offset | Meaning |
|---|---|
| +0x02..+0x15 | 5 x (2 s16) formation slots |
| +0x16..+0x51 | 5 x 0xC slot entries |
| +0x52..+0x83 | 5 x 10 per-slot stat factors |
| +0x86..+0x8F | 5 s16 |
| +0x98 | s16 kind 0-2 (-1 unused); picks one of 3 functions in 0x182E50 |
| +0x9A | 3 x (kind, value) s16 bonus pairs |

The level getter at 0x265420 reads one of 256 u16 EXP values from its argument +0xEC + 2 × tactic id. It selects the highest reached threshold at 0xA633A8. Isolated tests checked 20 EXP inputs per id, including both sides of every level increase.

| Level | 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 |
|---|---|---|---|---|---|---|---|---|---|---|
| Minimum EXP | 0 | 1,100 | 3,300 | 7,700 | 14,300 | 22,000 | 30,800 | 40,700 | 51,700 | 63,800 |

`CharBonus_Value` (0x265480) searches three bonus pairs from +0x9A. It returns −1 for an absent kind. For the first matching stock pair it returns `floor((value − 1) × (level + 1) / 10)`. Tests covered 922 lookups at levels 0 and 9. Ids 0xFD-0xFF are user tactics. A Gauntlet unit group's first word is always a tactic id.

An enlarged file 14283 overflows part 0 into part 1 and then the memory after GD+0x35B700 + 0xB700. A kind of −1 does not prove a row is free to reuse. All 176 such rows have five −1 ability indices, but their other fields vary. Rows 80..99 still contain bonus pairs (0, 20) and (1, 20). The getter returned 1 at level 0 and 19 at level 9 for both kinds. This tests the lookup only. It does not establish whether a stock menu offers those rows.

### Other Gauntlet tables

`Gauntlet_LoadTables` (0x266540) reads three files with fixed row counts and no stream-length check (a short file is over-read):

| File | Rows x size | GD offset | Role |
|---|---|---|---|
| 14284 | 160 x 0x14 | +0x366E00 | stage rows (+6 / +8 pick the start area level) |
| 14291 | 200 x 0x0E | +0x367A80 | pool records with consecutive first words 2006..2205. The first 100 fill 96 cell lists |
| 14285 | 100 x 0x22 | +0x368570 | Gauntlet quests (side objectives, not the missions): +0 index, +2 type (1 KO N of a unit type, 2, 3 capture points), +4 target, +6 target count; stock has 80 type-1 and 20 type-2 records, with ids 0..99. No stock row uses type 3. Active quests sit in a 5-slot table from GD+0x3705AE (4 bytes each: s16 quest id, u16 progress), with a 100-byte per-quest state array at GD+0x3705C2 (0xFF locked, 0 available). The call at 0x42FBA0 reaches 0x256500. It clears EBP at 0x256520 and writes BPL to indexed state bytes at 0x256695, 0x256792, 0x256802 and 0x2568FD on conditional paths. Progress also counts in team block +0x1950. Readers: Mission_CheckKillTarget 0x23FF26 (+2 == 1, +4 target), Mission_CheckType2 0x2400A6, ScnPoint_Capture 0x1AC1B1, 0x256728 (item-unlock requirement words), QuestEntry_Build 0x432D48, QuestInfoWin_Layout 0x3552E3 and CUnlimitedQuestInfoWindow vf11 0x43064E |

For file 14285, `Mission_CheckKillTarget` 0x23FF00 raises team +0x1950 on a KO of the unit type at +4 when the row type is 1, `ScnPoint_Capture` 0x1AC140 raises it on a point capture for type 3, and the battle-end check 0x42FB90 handles type 2 by sub-kind (row +4): 0 team counter +0x1950 (raised by 0x240080 from 0x1DDA30), 1 playable officers defeated (0x23EE20), 2 generic officers defeated (0x23EE80), 3 troop KOs, 4 troop KOs / 100; progress at or above row +6 sets state 2. For sub-kind 0, a KO whose killer record (world +0x97160 + slot x 0x1C) has byte +0x19 bit 6 set is credited through 0x2433D0 to member slot (active +0x5A0 + 1 + k) mod 3 or 5 (0x23F400), so value 2 credits member slot 2 while another member is controlled. Bit 6 means "deployed team partner": its only setter is officer spawn 0x1D1290 (0x1D182D), for a spawned officer found in a team's off-field roster list +0x1614 (partners are deployed by Team_DeployToggle 0x79AB0), so sub-kind 0 counts KOs scored by deployed partners. Live, 0x1D182D and 0x240080 did not run after a deploy press, so the deploy path is not yet seen in play.

## Growth and EXP

- File 32 item 15 contains 100 u32 EXP thresholds starting at +0x11. The runtime table starts at GD+0x1DA240. Its final two values are 432,600 at index 98 and 437,600 at index 99 (GD+0x1DA3CC). The level cap is 99. Isolated camp tests covered one point below and exactly at each of the 99 increases for all four growth types.
- Per-KO EXP base (table 0xAC6C58): 900 listed target officer, 600 playable officer (id < 150), 300 generic officer (150..0x60D), 100 other, 3 / 2 soldiers; times difficulty x1.0, x1.0, x1.5, x2.0; times the EXP-up skill and boosts.
- `Battle_GiveExp` (0x240BE0) adds EXP to the member's battle record; `Battle_CheckLevelUp` (0x239250) levels up while EXP reaches the next table entry and rolls stat gains.
- Each stat uses three weights selected by the growth type at block +0x64. The camp calculation (0x25B240) and battle check (0x239250) read the same tables. Stat caps use the fields at +0x10 through +0x1C, limited to 999 before adding bonuses from +0x100 through +0x106.

| Roll order | Gain choices | Weight table RVA | Type 0 | Type 1 | Type 2 | Type 3 |
|---|---|---|---|---|---|---|
| 1 | 5 / 6 / 7 | 0xAC6D30 | 40/50/10 | 70/30/0 | 80/20/0 | 60/40/0 |
| 2 | 2 / 3 / 4 | 0xAC6D00 | 50/50/0 | 40/60/0 | 30/60/10 | 30/70/0 |
| 3 | 5 / 6 / 7 | 0xAC6CC0 | 80/10/10 | 80/20/0 | 90/10/0 | 70/30/0 |
| 4 | 5 / 6 / 7 | 0xAC6C70 | 80/20/0 | 80/10/10 | 70/30/0 | 90/10/0 |

The game takes the upper 16 bits of the updated random state modulo 100 and selects the first cumulative weight **greater than or equal to** the roll. For the first stat at type 0, rolls 0..40 give 5, 41..90 give 6 and 91..99 give 7 before caps. The inclusive comparisons are at 0x2393D5, 0x239435, 0x239488 and 0x2394EA in battle. In isolated camp tests, an independent calculation matched all 8,000 rolled gains across 500 starting states per growth type.
- Pooled EXP from the result screen goes to GD+0x34ED8 (cap 9,999,999) and is spent at camp (`Camp_LevelUp`, 0x32DFD0). Gold is GD+0x34EDC (cap 9,999,999); the second currency spent by alchemy is GD+0x4113C (cap 999).

## Alchemy recipes (file 14119)

`AlchemyRecipes_Load` (0x2573E0) loads archive file 14119, two XL sheets, into the recipe table (pointer at RVA 0xBC4D40):
- sheet 0: reads exactly 145 (0x91) rows of 0x12 bytes, whatever the sheet holds (the stock sheet has 150; rows 145..149 retain weapon IDs 1395..1399 with all 16 remaining bytes set to 0xFF);
- sheet 1: reads 26 (0x1A) rows into table +0xA32 (= 145 x 0x12) with the same row reader (0x257080) and the same 12 field types as sheet 0. It is item (accessory) alchemy for item ids 32-57: `CItemAlchemyWin` vf5 0x43AEE0 and 0x43B410 use row = item id - 0x20 (below 0x1A), +2..+8 material ids, +0x0E gold (from GD+0x34EDC) and +0x10 second currency (GD+0x4113C). All 32 stock rows are placeholders (ids 32-63, no materials). The window itself is never opened: CItemAlchemyWin (vtable 0xAD77E8, 0x2FF0 bytes) is built only in the CMaterialAlchemyMenuWin constructor 0x43B720 (at menu +0xBFA0), and the attach helper 0x2E6310 leaves it hidden (state +0x20 = 0). Nothing sets it visible, the alchemy menu's decide callback 0x43C130 handles only row 0 (weapon alchemy, 0x438070) and row 1 (orb alchemy, 0x439720), and its recipe fill 0x43B160 runs only from its own after-craft callback 0x43B410. It is unfinished stock UI with no opener.

| Sheet 0 offset | Meaning |
|---|---|
| +0x00 | u16 weapon id (XL type 02). Stock row i holds 1250 + i |
| +0x02, +0x04, +0x06, +0x08 | Four u16 material IDs. In rows 0..144 these are 256 + row index, an ID in 64..79, 0xFFFF and 0xFFFF |
| +0x0A..+0x0D | Four u8 counts. Rows 0..144 store 2, 1, 0xFF, 0xFF |
| +0x0E | u16 gold (XL type 02), 20,000 in every loaded weapon recipe |
| +0x10, +0x11 | two u8 fields (XL type 03), both 2 in rows 0..144 |

An offline run of the loader loops at 0x25749B..0x2575EC with stock file 14119 reproduced all 3,078 output bytes. The first 2,610 match sheet 0 rows 0..144 and the remaining 468 match sheet 1 rows 0..25. The eleven trailing rows across the two sheets are absent from the decoded recipe table.

Recipes are keyed by weapon row. The maker computes id - 1250 and accepts 0..0x90. A weapon row with no recipe row is never listed.

Two alchemy screens look the recipe up from a listed weapon row with no null check after it. CAlchemyWeaponStructDataListLine vf3 0x437B40 checks the row against 0x577 (0x437B63), then at 0x437BAC takes row - 0x4E2: for 0..0x90 the recipe is [0xBC4D40] + index x 0x12, otherwise the pointer is 0, and 0x437BD8 reads recipe +0xE through it. CWeaponAlchemyWin vf5 does the same at 0x43884A (cap 0x438842) and reads recipe +2..+8. Stock never lists such rows, because AlchemyWin_Init builds the list from recipe rows 0..0x90, the X rows 0x4E2..0x572. A row outside the X band put in the alchemy list reads near address 0.

## Bonds

- Partner lists: item 8, 145 rows x 9 u16 at GD+0x1450C8 (stride 0x134). The Bonds Info special relations list reads the first 9 of a row.
- Treat the stock partner lists as directional. Excluding 0xFFFF, the 145 rows contain 627 distinct ordered pairs, including 183 with no reverse entry. For example, row 0 lists 11 and row 11 omits 0.
- Bond matrix: 145 x 145 u16 at GD+0x36880 (index a x 0x91 + b), committed copy GD+0x45480. Rank 0 up to 332, rank 1 333-665, rank 2 above 665 (`Team_PairBond`, `Bond_Rank` 0x25F5E0). New-game initialization clears 0xEBF8 bytes at GD+0x33B60, applies defaults outside the matrix and copies the block to GD+0x42760. An isolated run of 0x2471F5..0x247313 starting with both blocks filled with 0xAB left all 21,025 scores at zero in each copy. The incremental writer is `Bond_Add` 0x252BB0 (clamped to 0-999, writes both a,b and b,a), called from battle and camp code (0x3029B0, 0x307AC0, 0x315820, 0x3EFA80, 0x3F01C0).
- Before adding a bond delta, 0x252BB0 calls 0x259D40 for both characters. Outside mode 9 each character needs a nonzero byte at GD+0x51740 + id × 0x628 + 0xCA. In mode 9 the check uses the section ID at character +0x368 (0..149) and its bit in the u16 array at GD+0x3692B8. If either check fails, both scores stay unchanged.
- Isolated tests covered all 1,000 bond scores and 56 updates for IDs 0 and 144. With the mode getter stubbed to return a mode record for 0 or 9, only the cases with both characters eligible applied the delta, clamped the result to 0..999 and wrote both directions.
- A 150-byte bond-item table at GD+0x369308 lies inside the Gauntlet block, one byte per section. The Gauntlet result (0x42F98B) adds each section's sworn-ally token count from the battle into it (sections 0..0x90; see 12-units-and-ai.md). Five UI builders read it (Bonds Info grid, below). Two of them index it by the section in a list entry, each behind a stock `<= 0x95` test that substitutes 0xFF, and both only when the gate 0x33C800 returns 1: the favourites grid 0x3F2450 (read 0x3F26CA, test 0x3F26C3, result into cell byte +0xA1F2), whose list holds -1 or the counter 0..0x90, and the Bonds Info partner pages 0x3F2930 (read 0x3F2C1A, test 0x3F2C12, result at +0x98E2), whose list 0x3EEB90 fills in mode 9 from the partner-list row (entries kept when below 0x96) and in mode 10 from the counter 0..0x90. A mod that puts sections past 0x95 into either list must keep the test or give those sections their own value: a byte read at GD+0x369308 + 0x89F lands in the Gauntlet block. **Unproven:** how the cell bytes +0xA1F2 / +0x98E2 are shown on screen; their readers were not traced.
- Camp tables: 14103 (222 camp events), 14106 (1,221 bond conversations), companions 14104 / 14105 and 14107 / 14108, and 14102 (145 four-byte entries, one per character). See file 15 for how the camp reads them.
- File 14102 gives each character's camp idle motion. 0x45FB60 loads it into camp event data +0x14E0 (145 x {u16, s8, s8}); For character IDs 0..144 in state 3, 0x462590 reads the first word as a signed index. Indices 0..199 select motions 700..899. Other values, including −1, select motion 700. The routine writes the resulting zero-based index back to the actor’s motion field (camp data +0x3C for the first actor). Stock motion values are 35 (62 rows), 41 (25), 47 (22) and 53 (36). The trailing bytes are (0,0) in 83 rows, (0,1) in 59 and (1,1) in three.

An isolated run of 0x45FD62..0x45FDC5 copied all 580 bytes from the stock XL payload. With an existing motion index of 15, the selector at 0x462623..0x462692 used the sheet in state 3 and kept index 15 in states 0, 1, 2 and 4 across all 145 rows. Synthetic indices −1, 0, 1, 199 and 200 tested the fallback and both endpoints.

### Camp conversation rows

- In stock file 14106, each 36-byte row contains nine little-endian i32 values. The two character IDs at +4 and +8 stay constant for three consecutive rows while the tier at +0x0C runs through 0, 1 and 2.
- Counting a pair once regardless of order gives 407 conversation pairs. File 32 item 8 covers 405 of them. IDs 73 and 129 (rows 693..695) and IDs 77 and 128 (rows 711..713) have conversation records but no partner-list entry in either direction. Both pairs can appear in the camp conversation list with either character leading. The eligibility check at 0x3E4A60 matches the leader against either ID in 14106 and checks the other character’s availability directly.
- Offline runs of the complete list builder (0x3E3AC0) selected all 1,221 rows in both directions. Each of the 2,442 runs checked the selected row, visitor, line count and line IDs. The tests supplied stock sheets 14103 and 14106, stubbed the mode and context getters to return records with zero mode fields, marked ordinary events seen, unlocked just the pair and set the previous tiers seen. Scores were 0, 333 and 666 for tiers 0, 1 and 2 respectively. This verifies selection under controlled conditions. It does not show an on-screen conversation or guarantee a slot when other events compete.
- For both exceptional pairs, locking the visitor blocked selection. A score of 332 blocked tier 1 and 665 blocked tier 2 with the corresponding earlier tiers seen. A nonzero cooldown blocked only tier 2.
- The archive reserves five line slots at +0x10..+0x20. The list builder reads at most four, stopping at −1 (0x3E5C50..0x3E5C92). There are 1,193 three-line rows, 14 two-line rows and 14 four-line rows. For example, row 135 uses 405 and 406, then row 136 uses 407..410.
- Across all tiers each line ID 0..3662 occurs exactly once. File 14107 has 3,663 records of 12 bytes and 14108 has 3,663 four-byte text offsets. In 14108, adding the XL data start (0x14) to each offset gives 3,663 distinct string starts. Each string terminates before the next start or the end of the file.

### Bonds Info grid

CBriBondPanelListWin builds its cells, 0x10 bytes each (+0 partner id, +8 relation u16, +0xA bond-item byte), in five builders. Each one stores the id, calls the gate 0x33C800, writes the relation from the bond matrix (0xFFFF for the subject itself), calls the gate again and writes the bond-item byte GD+0x369308[partner], or 0xFF when the gate is closed or the partner is above 0x95. The gate changes only rax and rcx.

| Builder | Pages | Partner list | Cell base | Bond-item read | Test |
|---|---|---|---|---|---|
| 0x3F1D10 | category tabs 0..8, on open | 0x3EEA00 (loop 0..0x90; its tail 0x3EE980 only removes the subject) | panel +0x7FE0 | 0x3F1FD5 | 0x3F1FCD |
| 0x3F2750 | category tabs 0..8, refresh | 0x3EEA00 | panel +0x7FE0 | 0x3F28BD | 0x3F28B5 |
| 0x3F2070 | tabs 9 (special relations) and 10 (favourites), on open, subject change and cursor move | 0x3EEB90 mode 9, then mode 10 (0x3F21AB..0x3F21BB) | panel +0x98E0 (tab 10 after 0x91 entries) | 0x3F2377 | 0x3F236F |
| 0x3F2930 | tabs 9 / 10, grid RB when the tab is not 10 | 0x3EEB90 mode 9, then 10, plus a dedup loop | panel +0x98E0 | 0x3F2C1A | 0x3F2C12 |
| 0x3F2450 | favourites grid | its own list | the +0xA1F0 area | 0x3F26CA | 0x3F26C3 |

In 0x3F2070 the byte is written at 0x3F2384 (`mov [r10+r8+0x98E2],cl`), where cl is the read at 0x3F2377 or 0xFF from bl (0x3F2381). The lists from 0x3EEA00 hold only ids 0..0x90, so 0x3F1D10 and 0x3F2750 never see a partner past 0x95. The three builders fed by 0x3EEB90 or their own list are the ones where added sections meet the test.

## Other per-character and story files

| File | Loader | Content |
|---|---|---|
| 35 | `BriefingData_LoadDefaults` 0x33C250 | 0x1D1-byte briefing defaults |
| 48 | `EditParts_Load` 0x25FB80 | edit-mode parts. The file is an 84,020-byte pack with two items. Item 0 is 300 × 0x14 bytes at +0x14. Item 1 is 0x130B0 bytes (78,000 decimal) at +0x1784. The constant 0x781E0 at 0x25FCA8 is a runtime copy length |
| 49 | `Movie_SetupSubtitles` 0x2EE2F0 | movie subtitles, 1,230 rows (30 per id for 0..40). Each eight-byte row contains two frame values and a relative text offset. See chapter 15. |
| 50 | Free scenario list | maps (< 99) and chapters (< 10) |
| 10100 | | costume table: 145 sections x 106 bytes. In memory at +0xE18, read by 0x5C2F0: row = character id (0-0x87, with 0xE6-0xEE folded onto rows 0x88-0x90), a 6-byte header, then 25 entries of 4 bytes whose second u16 is the model id. A costume of 25 or more returns -1, so stock has no model for costume banks past 24. The bonus campaign check (0x26F3C0) clamps the same way and pays campaign kind 0 only for costumes 10-24 |
| 14099 | CStory | intermission table (50 rows per scenario block) |
| 14286 | `StoryTables_Create` 0x42FDE0 | ten 26-byte rows (260 bytes total), count = file size / 0x1A |

## Move-list text

The Battle Preparations "Action" page takes its move descriptions from the names table (language archive entry 33, table 5; table object at 0xBD4778, 17,277 rows), read through the generic XL text getter 0x270650. The only reader is 0x311700, called from CBriActionWinPart1 vf11 0x310190. It takes the section s from the character record +0x368 and turns any s of 0x96 (150) or more into -1 (`cmp eax, 0x95` then `cmovbe`). It then reads three rows:

| Read at | Row | Stock example |
|---|---|---|
| 0x3117DC | 0x25DA + s (9690 + s) | "Unleash a fiery shockwave." |
| 0x311823 | 0x2A27 + s (10791 + s) | a jump-and-slash description |
| 0x31186A | 0x2AB8 + s (10936 + s) | a giant-shockwave description |

Each row is read only when it is at most 0x437C, the last row of the table. No other code adds these three bases. A section of 150 or more, clamped to -1, reads rows 9689 and 10790 (blank) and 10935, the last row of the 0x2A27 block, which shows another character's move text. Raising the clamp alone does not work either: 9690 + s reaches the English help titles from row 9835 (section 145), and the other two bases run into skill text.

No officer biography text was identified in the English data examined. A search of all 2,022 English language entries, entry 33 tables 0-6, entry 34 (subtitles), entries 49-59, the per-officer files 55-199, the stage message packs from 5502 and the story narration file 6064 found none. The Officer Info window (CCharacterInfoWin) draws stats; its "moves" are the three rows above.

## Hard limits

| Limit | Value | What breaks past it |
|---|---|---|
| Unit table rows | 0x89E (2206) | loader count; extra rows unread |
| Officer unit types | below 0x60E | higher types count as soldiers |
| Character rows | 0x96 (150), 145 stock | loader count and save layout |
| Faction tab | 0-8 | dropped from character select; -1 in the Musou Battlefields list writes outside it |
| Weapon rows | 0x578 (1400), last 0x577 | loader count; higher rows fail the 0x577 tests |
| Weapon stores | 145 officers x 27 slots | |
| DLC weapon names | rows 0x2EE..0x383 (750..899), 150 x 0x18 | rows outside the band and the text-path classes get the default name |
| Alchemy list recipe lookup | X rows 0x4E2..0x572 | 0x437BAC / 0x43884A give a null recipe pointer, read near address 0 |
| Preload weapon term | rows up to 0x578 | 0x50F88 drops the term; the preload key no longer matches the spawn key |
| Recipe rows read | 145 + 26 | extra rows ignored; ids outside 1250..1394 have no recipe |
| Tactic records | 256 x 0xA6 | a larger file overflows into part 1 and past it |
| Gauntlet stage / pool / third table | 160 / 200 / 100 rows | short files over-read |
| Bond partners | 9 per character, 145 characters | |
| Bond matrix | 145 x 145 | |
| Event scenes | 87 | |
| Level | 99 | EXP stops |
| BGM ids | 0x11D (285) | |
| Move-list section | below 0x96 (150) | clamped to -1 at 0x311700; shows blank rows and one wrong row |
## Unknown / unproven

- **Partly settled:** item 5 (94 x 7). The only constant-id load of file 0x20 is 0x247000 (0x2DDCD0), which skips item 5 and frees the buffer, and the wrappers 0x2DE4A0 / 0x2DE5A0 have no caller passing 0x20. Every computed-id loader of 0x2DDCD0 is bounded away from 0x20 (for example the stage loaders from base 0x2FD1, 0x5B410 / 0x5C110 from 0x2698, 0x49E1D0 0x397E..0x399E), including CCharaStllWin +0x9C: its writers (constructor 0x3EF240 at 0x3EF309, vf8 0x3EF601, vf9 0x3EF63F, Hide 0x3EF570 at 0x3EF59F) all write 0x8D68, and Show 0x3EF490 writes 0x8D68 or 0x210100(type, k) + 0x43E (0x3EF521 / 0x3EF539), which is 0x43D..0x807, so it is never 0x20 (the candidate 0x3E1920 writes COptionMenuWin +0x3A58, a CControllerSettingWin, constructor 0x31C200). No request path reads item 5 through this window. Live, 0x2DDCD0 was never called with id 0x20 from the first frame through the title, Free Mode, battle load and 115 s of battle (351 other loads), so the 0x247000 load runs before the first frame; camp and Gauntlet were not visited. A second live run saw no id 0x20 call of 0x2DDCD0, 0x2DE4A0 or 0x2105D0 through boot and five battle loads; camp and the gallery are still not covered.
- **Settled:** item 1: only byte 0 is copied (to GD+0x42758 at 0x2471EF), and nothing reads it; bytes 1-90 are never copied.
- **Settled:** actor +0x198 is life, +0x1A4 Musou, +0x1B0 attack and +0x1B4 defence.
- **Partly settled:** see 12-units-and-ai.md (hub entry id, duration, gauge cost, target).
- **Partly settled:** item 10 starts at GD+0x15A4C0 and file 14285 uses all 100 quest rows. File 14102 bytes +2 / +3 are never read: the unpacker 0x45D7F0, called 145 times from 0x45FB60, writes and clamps +0..+3, and the only other uses are the destructor set-up 0x456A7A and the u16 read at 0x46263D. Quest type 2 is settled (see Gauntlet tactics, file 14285).
- **Partly settled:** the 11 extra weapon-store slots are unsaved shop stock. Unit f13 (actor +0x1C0) is read only by the getter 0x2C0F0 (CActHuman vf75, shared by at least 12 actor vtables, no direct caller); f14 (+0x1B8) at 0x43EAA in vf23 0x43E50 as frame factor x +0xF4 x +0x1B8, adjusted by kind-0x1F statuses; f15 (+0x1BC) by vf24 0x44220 (with kind-0x1F status factors, capped) and vf29 0x442D0 (+6.0 when +0x138 > 0), both as frame factor x +0xF4 x +0x1BC. f17 has only the known reader 0x1D9600 (writers 0x38C50, 0x38620, 0x38A90, 0x383D0, 0x388A0). Live, on an AI officer over 20 s: +0x1B8 was read at 0x43EAA 57 times (virtual calls returning to 0x289CD / 0x6BE83), +0x1BC at 0x442FC about 55 times a second (return 0x2886C) and at 0x44248 (return 0x289E0), and +0x1C0 not at all; every value read was 0. All three callers are in the shared position update (actor vf8 0x27D00), which gives the meanings: f14 is the ground move speed for actions with flag bit 10 (vf23, applied along the facing by vf102 0x2EF80; vf26 = min(f14 x 1.6667, 36.0)); f15 is the ground speed for actions with bit 9 but not 10 (vf24, capped at 12.0 per frame) and, through vf29, the horizontal air-carry speed copied each grounded frame to +0x2CC for airborne bit-16 actions; f13 is the jump take-off vertical speed (vf75, passed to 0xD450 before action 0x15, and a cap on +0x2C4 at 0x28635 / 0x82EAE). In stock packs bit 9 is on actions 6-9, 17-20 and 31 and bit 10 on 5, 13-16, 37 / 38 and 80. Live on player 1: the vf23 f14 read ran 313 times, all in action 5 (run); the vf29 carry copy ran in actions 0, 2, 4, 5, 0x18, 0x44-0x48, 0x1AA, 0x1AB and 0x1EB; the jump take-off read was not hit.
