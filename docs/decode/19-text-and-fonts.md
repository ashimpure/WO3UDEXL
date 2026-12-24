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
| 3 | 0xBD4758 | button-guide bar strings (Overlay_SetButtonGuide 0x1EED00, 232 direct calls and one direct jump) |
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

The readers are 0x2703D0 (byte swap, including +4 and +6), 0x2705A0, 0x270650, 0x2706D0, 0x270730 (a float getter) and 0x270530. Checked against all 7 tables in entry 0x21 and the 19 in entry 32. 0x270650 is the generic "get text by row" call for type 0. The scan of direct branches to this address found 367 calls and 21 jumps. Multiple sites can belong to one function.

For a type 0 cell in a little-endian table, let B be the table address plus the u32 at +0xC. Read the u32 at B + row × row size + column byte offset, then add it to B to locate the string (0x270607..0x270625 and 0x2706AA..0x2706B2). All seven tables in entry 33 have the same row counts across the four languages, in order 100, 50, 100, 200, 1000, 17277 and 128. Entry 32 contains 22 items, of which items 0..18 are XL tables.

## Row caps live in the callers

0x270650 does no row check at all. It computes the row address from the index it is given, whatever that index is. Every safe range is enforced, if at all, by the function that calls it:

| Caller | Table | Row used | Cap |
|---|---|---|---|
| 0x26FAB0 | 2 | id | below 100 |
| 0x1EED00 | 3 | id | below 200 |
| 0x26FAF0 | 4 | id | below 1000 |
| 0x270010 / 0x2700D0 | 5 | id + 0x2148 / id + 0x227D respectively | row at most 0x437C (0x2700AC / 0x270191) |
| 0x2701C0 | 5 | id + 0x26C6 | row at most 0x437C (0x2701E8) |
| 0x311700 | 5 | move descriptions by section (see [18-game-data-tables.md](18-game-data-tables.md)) | section below 150 |

**Music labels and titles.** In English table 5, rows 0x2148 and 0x227D start the two music text series. IDs 0x4F..0x8E still use the table. IDs 0x8F..0xB2 and 0xEB..0x11C use 64-byte slots relative to [0xBC4D58]. The first range uses slot id − 0x4F and the second uses id − 0x87. Reader 0x270010 uses base +0x14E90. Reader 0x2700D0 uses +0x17410 and returns the fallback immediately for language 3 (0x2700DD). See [the sound chapter](11-sound.md) for playback.

**Exceptions to table lookup.** 0x26FAB0 returns its fallback for IDs 90..99 (list at 0xA7E9CC). 0x26FAF0 redirects IDs 990..999 to language-specific strings (0xA60A74 and 0x26FB70). Likewise 0x2701C0 redirects IDs 79..90 (0xA6328C and 0x270242).

A new row past the end of a table is never "missing" to the engine. A caller without a cap reads whatever follows the table in memory. Anything that adds text ids has to extend the table itself and check the caller's cap.

## Font

Font_GlyphIndex (0x1E7F80) uses a binary search. The upper index is inclusive (0x1E803D..0x1E807F and 0x1E80F0..0x1E8113). The number of entries is therefore one greater than that index.

| Language | Code table RVA | Last index | Entries | First and last code | Substitute outside range |
|---|---|---|---|---|---|
| Japanese | 0xA7A220 | 0x1CCA | 7,371 | 0x8140..0xFC4B | 0x8196 |
| Traditional Chinese | 0xB9A430 | 0x1E96 | 7,831 | 0xA140..0xFA56 | 0xA1AF |
| Simplified Chinese | 0xB956F0 | 0x269D | 9,886 | 0x8144..0xFD88 | 0xA3AA |

The range check substitutes a code before searching (0x1E8081..0x1E80B9). A missing code inside the range takes a different path. The failed search returns the word at font object +0x1A for Japanese and Traditional Chinese, 100000 for Simplified Chinese, or the word at +0x18 for English (0x1E8115..0x1E8149).

The message-window draw and the text formatting calls (Text_SPrintf and its relatives) sit on top of these tables; see [16-ui-and-menus.md](16-ui-and-menus.md) for the windows.

## What a text mod has to cover

A mod that only rewrites table 5 rows (names) misses most of the text. These come from other places:

- subtitles, read by 0x26BDB0;
- music labels and titles supplied through the separate buffers described above,
- move-list layout and selection by 0x311700, even when description text comes from table 5;
- the other six tables;
- the per-scenario 5502+s packs.

## Language index

The language index lives at app object 0xEFCE90 +0x24 (read through 0x2E0CA0). App_Boot (0x2DF2BE) copies it from the config object +0x64. The config code (0x27AB60) sets it from Steam's game language through the table at 0x27ADD0: japanese 0, english 1, tchinese 2, schinese 3. Without Steam it falls back to the registry value `Language` under `Software\KoeiTecmo\WARRIORS OROCHI 3 Ultimate\Graphic Setting` (values of 4 or more become 1); the built-in default is 1. So every "language 1" layout in [16-ui-and-menus.md](16-ui-and-menus.md) is the English one, and English text skips the glow pass.

## Story text packs (5502 + s)

For scenario numbers 0..399, each language index contains 208 five-item packs at 5502 + s, 176 two-byte placeholders (CRLF after archive-tool decompression, see [the chunk-size caveat](02-archives-and-files.md)) and 16 absent entries. Check the index and pack header before reading an item.

In Japanese the item 1 byte length matches the message count in item 0 in all 208 packs. In each of English, Traditional Chinese and Simplified Chinese, 28 packs have extra flag bytes. Scenario 30 has 45 messages and 59 flag bytes in these languages. Use the item 0 count for messages and preserve the extra bytes.

| Item | Content | Readers |
|---|---|---|
| 0 | battle info message list | ShortEvOp0F_Message 0x19F8F0, InfoHistory_FormatEntry 0x235E50, LineId_GetText 0x26BFDD (all capped by the list count) |
| 1 | byte flags (can outnumber messages) | as item 0 |
| 2 | dialogue lines (300) | the same battle readers; StageRec_TextAt 0x2E8510 in Musou Battlefields |
| 3 | 300 x u32 | none found yet |
| 4 | 300 voice ids | StageRec_ValueAt 0x2E8550 in Musou Battlefields |

In battle, Battle_SetupScenarioMap (0x223CCF..0x223F7A) binds items 0-3 to the scenario object [0xBC80B0] +0x38 / +0x50 / +0xD8 / +0xF8. The battle voice table at [0xBC4D28] + 0x9CB30 comes from offset +0x60 within item 3 of the separate scenario pack 5101 + s. The caller passes the item pointer at 0x223B5A. The copy at 0x2389F7..0x238A13 targets [0xBC4D28] + 0x98510 + 0x45C0 (offset 0x9CAD0) and copies all 0x510 bytes from the start of the item. The voice table begins 0x60 bytes into that copy.

Musou Battlefields editing binds all five items per scenario (CustomizeRes_PollLoads 0x2E8250, 0x68-byte records at [0xBC80D8]), and its line IDs are **100000 + scenario × 410 + line**. At 0x2624A7..0x2624D5 and 0x26285F..0x262891 the engine subtracts 100000 and divides by 410. The quotient selects the scenario record in 0x2E8550. The remainder selects an entry in item 4 after a separate count check. For example, ID 100823 selects scenario 2, line 3. The stride of 410 does not imply 410 lines in a stock pack.

## Unproven

- **Use of story text item 3.** No reader was identified in the examined paths. The battle copy ([0xBC80B0] +0xF8) is written at 0x223F7A. Reported live watches saw no read during the observed runs. In the editor cache ([0xBC80D8] + s × 0x68 + 0x40), 0x2E8340 writes the pointer and 0x2E7E80 clears it. Other paths remain possible.
