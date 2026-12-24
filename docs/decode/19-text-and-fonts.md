# Text tables and fonts

This file covers where the game's text comes from: the XL text tables in the language archive, the readers that fetch rows from them, the row caps (all of which sit in the callers, not in the tables), and how the font maps a character code to a glyph. Reference version: WO3U PC (Steam, 11 December 2026 capture).

Addresses are RVAs (offsets from the start of the loaded exe); they match a dumped image only, since SteamStub encrypts the code section on disk.

## The language archive and its seven tables

Language archive entry 0x21 (33) holds the game's text. The loader 0x2DF210 splits it into seven XL tables and stores a table object for each at 0xBD4728 + 0x10 × i, for i = 0 to 6.

| Table | Object | What it holds |
|---|---|---|
| 0 | 0xBD4728 | system confirm prompts (11 readers, including the briefing, edit confirm, options and Gauntlet windows) |
| 1 | 0xBD4738 | start-up save and DLC messages (CStartupSavedataFrame, CStartupDLCFrame) |
| 2 | 0xBD4748 | network and online messages (0x26FAB0, 13 call sites plus 5 direct reads) |
| 3 | 0xBD4758 | button-guide bar strings (Overlay_SetButtonGuide 0x1EED00, 233 call sites) |
| 4 | 0xBD4768 | rows read by 0x26FAF0 |
| 5 | 0xBD4778 | the names table: character, officer and item names, move descriptions (17,277 rows) |
| 6 | 0xBD4788 | key-binding names, read by 0x26FBA0 |

## XL table format

| Offset | Size | Meaning |
|---|---|---|
| +0 | 2 | magic `XL` (or `LX`, the byte-swapped form) |
| +2 | 2 | version, 0x13 in every stock table |
| +4 | 2 | table size, low 16 bits |
| +6 | 2 | column count (one type byte each) |
| +8 | 2 | row count, used as a row cap or loop bound by some callers (0x247146, 0x26BA94, 0x26BC3F, 0x1AA667 / 0x1AA7A9, 0x3D5102, 0x2E6C8E) |
| +0xA | 2 | row size in bytes |
| +0xC | 4 | offset of the row data |
| +0x10 | | column types, one per column |

The readers are 0x2703D0 (byte swap, the only code that touches +4 and +6), 0x2705A0, 0x270650, 0x2706D0, 0x270730 (a float getter) and 0x270530. Checked against all 7 tables in entry 0x21 and the 19 in entry 32. 0x270650 is the generic "get text by row" call and has 222 callers.

## Row caps live in the callers

0x270650 does no row check at all. It computes the row address from the index it is given, whatever that index is. Every safe range is enforced, if at all, by the function that calls it:

| Caller | Table | Row used | Cap |
|---|---|---|---|
| 0x26FAB0 | 2 | id | below 100 |
| 0x1EED00 | 3 | id | below 200 |
| 0x26FAF0 | 4 | id | below 1000 |
| 0x270010, 0x2700D0 | 5 | id + 0x2148 | row at most 0x437C |
| 0x2701C0 | 5 | id + 0x26C6 | none found |
| 0x311700 | 5 | move descriptions by section (see [18-game-data-tables.md](18-game-data-tables.md)) | section below 150 |

0x270010 and 0x2700D0 also handle edit officers. For ids 0x4F to 0xB2 and 0xEB to 0x11C they do not read the table; they take the name the player typed from the save, at [0xBC4D58] + 0x14E90.

A new row past the end of a table is never "missing" to the engine. A caller without a cap reads whatever follows the table in memory. Anything that adds text ids has to extend the table itself and check the caller's cap.

## Font

Font_GlyphIndex (0x1E7F80) turns a character code into a glyph number through a double-byte lookup table chosen by the current language. Language 0 is Shift-JIS: the table starts at code 0x8140 and covers 0x1CCA glyphs. Codes outside the table have no glyph.

The message-window draw and the text formatting calls (Text_SPrintf and its relatives) sit on top of these tables; see [16-ui-and-menus.md](16-ui-and-menus.md) for the windows.

## What a text mod has to cover

A mod that only rewrites table 5 rows (names) misses most of the text. These come from other places:

- subtitles, read by 0x26BDB0;
- edit-officer names, from the save, not the tables;
- move lists, read by 0x311700;
- the other six tables;
- the per-section 5502+s packs.

## Language index

The language index lives at app object 0xEFCE90 +0x24 (read through 0x2E0CA0). App_Boot (0x2DF2BE) copies it from the config object +0x64. The config code (0x27AB60) sets it from Steam's game language through the table at 0x27ADD0: japanese 0, english 1, tchinese 2, schinese 3. Without Steam it falls back to the registry value `Language` under `Software\KoeiTecmo\WARRIORS OROCHI 3 Ultimate\Graphic Setting` (values of 4 or more become 1); the built-in default is 1. So every "language 1" layout in [16-ui-and-menus.md](16-ui-and-menus.md) is the English one, and English text skips the glow pass.

## Story text packs (5502 + s)

Each scenario s has a text pack 5502 + s with five items:

| Item | Content | Readers |
|---|---|---|
| 0 | battle info message list | ShortEvOp0F_Message 0x19F8F0, InfoHistory_FormatEntry 0x235E50, LineId_GetText 0x26BFDD (all capped by the list count) |
| 1 | one flag byte per message | as item 0 |
| 2 | dialogue lines (300) | the same battle readers; StageRec_TextAt 0x2E8510 in Musou Battlefields |
| 3 | 300 x u32 | none found yet |
| 4 | 300 voice ids | StageRec_ValueAt 0x2E8550 in Musou Battlefields |

In battle, Battle_SetupScenarioMap (0x223CCF..0x223F7A) binds items 0-3 to the scenario object [0xBC80B0] +0x38 / +0x50 / +0xD8 / +0xF8. The battle voice table (D28 +0x9CB30) does not come from this pack; it is copied from scenario pack 5101 + s, item 3 +0x60 (0x510 bytes at 0x238A03). Musou Battlefields editing binds all five items per scenario (CustomizeRes_PollLoads 0x2E8250, 0x68-byte records at [0xBC80D8]), and its line ids are 100000 + line x 410 + scenario.

## Unproven

- **Settled:** story pack item 3 has no reader. The battle copy ([0xBC80B0] +0xF8) is written only at 0x223F7A, and live read watches saw no access. The editor cache copy ([0xBC80D8] + s x 0x68 + 0x40) has only the writer 0x2E8340 and the clear 0x2E7E80. Speaker and line come from the voice id (item 4) instead, with line id = 100000 + s x 410 + k.
