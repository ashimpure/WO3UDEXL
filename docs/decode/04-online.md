# Online layers

This file describes the online code in WO3U: the Steam glue, Koei Tecmo's online library (ktol) with its Steam back end, the TUS storage built on Steam leaderboards and user-generated content (UGC), the leaderboards themselves, and the peer-to-peer packet code. Reference version: WO3U PC (Steam, 11 December 2026 capture).

Everything here was decoded by reading code only. None of it was run. Do not exercise these paths with modified data. An online feature uploads what is in your save and game data to other players and to Steam, and the packet code trusts what other players send. A modded game should stay offline, or block the online menus while modded content is present.

Addresses are RVAs (offsets from the start of the loaded exe). "Game data" means the block pointed to by the 64-bit global at 0xBC4D48 that holds the unpacked tables and the save state.

## Layers

| Layer | Global | What it is |
|---|---|---|
| Steam glue | Steam context at 0xBAFF18 | Direct Steamworks calls: callbacks, stats, achievements, overlay |
| ktol core | pointer at 0xBC1318 to a heap context (0x58 bytes) | Koei Tecmo online library: allocators, module list, error state |
| ktol Steam back end | pointer at 0xBC1358 to a heap context | Leaderboards (CLeaderboards) and Remote Storage / UGC (CRemoteStorage) |
| TUS manager | CTusManager at 0xBD4970 | Title user storage: customize slots, ranking lists, shared Gauntlet records |
| Net system | object at 0xBED930 | Lobbies, peers and game packets for online Duel and Gauntlet |

The platform storage calls between the game and ktol live at 0x6B7000..0x6B9xxx and return 0x8021xxxx codes: 0x80215401 not ready, 0x80215407 file not found (treated as empty), 0x80214409 no data.

## Steam glue

The main loop calls `SteamAPI_RunCallbacks` once per tick (wrapper at 0x6B8AC0, indirect call at 0x6B8AC6 through steam_api64.dll import slot 0x7827B0). The game asks the Steam context for the local SteamID when it needs one: Online_EnsureSteamId (0x27D0E0) checks the 64-bit id it holds by its fields (universe in the top byte 1-4; account type 1 needs instance 1, type 7 instance 0, type 3 a non-zero account) and fetches a fresh one when the stored id is invalid.

For stats and achievements, a static object registers four callbacks, ids 0x44D (UserStatsReceived), 0x44E (UserStatsStored), 0x44F (UserAchievementStored) and 0x14B (GameOverlayActivated), and unregisters them at exit. The stats interface is fetched as `STEAMUSERSTATS_INTERFACE_VERSION012` (0x2847E0). The 0x2B achievement conditions are a table at 0xADDD20 of {check function, event bit}, walked by the main loop; the checks themselves sit at 0x4EC950..0x4ED5CE and read save flags only. Their loops are fixed: officer records 0..0x90 and Gauntlet members up to 0x95. Characters added past those ids are never counted.

The Options and briefing menus can open a Steam overlay web page (0x3225B0, through ISteamFriends).

## ktol core

The core context (0xBC1318) holds three heap alloc / free pointer pairs, a list of modules (0x48-byte nodes: id, three callbacks, a tick) and an error code at +0x38 with a detail at +0x3C. A new error overwrites the old one only while the detail is 0. Context +0x50 is set to 6 by KtolCore_Init (0x6B72AF) and to 5 by the setter 0x6B71D0, which the net start code (0x2FC400, call at 0x2FC5D5) and the Duel online frame (CDuelOnlineFrame vf13 0x3B60A0) call. The context pointer is read only inside 0x6B6D00..0x6B7400, and its getter's only caller (0x6B7390) discards the result.

| Function | RVA |
|---|---|
| KtolCore_Init | 0x6B71E0 |
| KtolCore_Term | 0x6B7100 |
| KtolCore_Alloc | 0x6B6E70 |
| KtolCore_Free | 0x6B6E40 |
| Register / Unregister module | 0x6B6EA0 / 0x6B7050 |
| KtolCore_SetLastError | 0x6B7030 |

## ktol Steam back end and leaderboards

The Steam back end keeps its own context (0xBC1358). Its known board names are `DUEL_SURVIVAL_RANKING`, `UNLIMITED_INVASION` and a `STORAGE_DAT` board.

| Function | RVA | Job |
|---|---|---|
| KtolSteam_GetCtx | 0x6B86A0 | Returns the context |
| KtolSteam_Cleanup | 0x6B86B0 | Tear-down |
| KtolSteam_OpenRanking | 0x6B88E0 | Opens the ranking boards (count fixed at 3) |
| Leaderboard find / find-or-create | 0x6B9E90 / 0x6B9F70 | |
| OnFindLeaderboard | 0x6BA250 | Steam result handler |
| OnScoresDownloaded | 0x6BA150 | Copies at most the allocated entry count |
| UploadScore | 0x6BA610 | |
| Entry buffer allocation | 0x6BA080 | |
| Remote Storage attach handler | 0x6B9690 | UGC file shared and attached to a board |

Each leaderboard entry carries a SteamID, a score and up to 64 detail ints (a 0x100-byte buffer). Entries carry no names at this level.

## TUS storage

"TUS" (title user storage) in this game is built from Steam pieces: a leaderboard entry (score + up to 64 detail ints) with a save blob attached as UGC.

CTusManager is built at start-up (0x27C800):

| Offset / address | Content |
|---|---|
| +0x08, +0x0C | Two dwords, 0 |
| +0x10 | Five 0x28-byte request slots (first byte 0xFF = empty) |
| 0xBD4ABC | Three 0x6168-byte slot objects |
| +0x12588 (0xBE6EF8) | 300 records of 0x40: the browse list of downloaded Musou Battlefield slots |
| +0x17088 | Browse list count and ranking state |
| 0xBEBA3C | 100 records of 0x34 (a ranking list, shown by the Duel online screen) |
| 0xBECE9C | 100 records of 0x18 (rows around the player's own entry) |

The local file is `STORAGE.DAT`, 0x12438 bytes = the three 0x6168-byte slots. TusStorage_LoadLocal (0x27E400) reads it and converts the stored names between UTF-16 and UTF-8 for the chosen slot. TusStorage_Sync (0x27EFB0) is the online side of the same data, and it only downloads: it walks the board (0x6B8040), reads entry details (0x6B7CE0) and downloads other players' STORAGE.DAT files (0x6B7C00, 0x12438 bytes into 0xE14AB0). It never calls the upload routine 0x6B8180, whose only callers are TusMgr_Update (0x27E136, 0x27E235) and the slot routine at 0x27FAC0, which uploads STORAGE.DAT to leaderboard 2. Downloads also come from 0x27F880 and TusMgr_EnumStep.

Case 4 of TusStorage_Sync adds one browse record per downloaded slot whose language byte (+0x6155) matches the game, at CTusManager +0x12588 + n x 0x40 (n = global 0xC074F0):

| Offset | Field |
|---|---|
| +0x00 | Slot header (u16) |
| +0x02, +0x03 | Bytes |
| +0x08 | Date (mktime of the slot's date fields) |
| +0x10 | Uploader SteamID |
| +0x18 | Uploader name (0x21 bytes) |
| +0x3C | Board entry index |

Case 5 stores the count at +0x17088 and sorts the list (comparator 0x27C7D0). The Customize online window code reads it (0x374860, 0x375230). This is a stock bug, reachable online only. The n < 300 test runs before case 4, and case 4 then adds up to 3 records with no test, so n can reach 302 and records 300-301 overwrite +0x17088 onward (the count and the ranking state). TusMgr_Update (0x27DEB0) drives the request ring and returns 0 busy, 1 done or 2 error; on an empty ring it returns 1, so a wait for a request that was never queued ends at once and reports success.

The ranking readers are four-state machines. TusMgr_EnumStep (0x27FCA0) fills up to 100 rows of {two values, 8-byte id, 0x21-byte name}; TusMgr_EnumNearStep (0x2802A0) asks for a window of rows centred on the player's own entry. The Duel online screen shows the 100-row list: CDuelOnlineFrame vf1 (0x3B60F0) calls 0x3B7690, the only other reader of the row count (+0x18510), which adds rows +0x170C0 + i x 0x34 (i clamped to 0-99) to the list window at frame +0x35300.

Case 7 of TusMgr_Update reads `UNLIMITED_INVASION` data into a 0x944-byte static buffer at 0xE27020, with the size taken from the queued request (+0x28); the download loop 0x6B84E0 writes up to that size. The buffer ends 0xBC bytes before the decompression context at 0xE27A20. The only kind-7 queuer is 0x42B0A0. It serializes the share record into a 0x1400-byte archive (0x42B430) and passes the returned size. GauntletShareRec_Serialize (0x2676D0) has only fixed-count loops and always writes exactly 0x944 bytes (a u32, 5 rival records of 80 bytes, the 1950-byte Gauntlet block, 2 bytes and 4 dwords), so every record the game builds fits. GauntletRival_LoadRecord (0x1AF400) also uses a 0x944-byte archive.

## The upload gate

Every send to Steam's online storage and boards (leaderboard score upload, leaderboard UGC attach, Remote Storage file share and the TUS slot uploads) runs through the ktol code at 0x6B6E20..0x6BA800, and only from the task step of TusMgr_Update (0x27DEB0). That step tests the byte at 0xBED96C (at 0x27DF3A), and only a successful KtolSteam_OpenRanking (0x6B88E0) sets it to 1. When Steam has no logged-on user, OpenRanking takes its own "not logged on" branch at the conditional jump at 0x6B8919, the byte stays 0 and no upload request runs. This is the stock Steam-offline path; a modded game that forces that branch stays offline while the rest of the Steam glue works.

Achievements do not pass this gate. SetAchievement and StoreStats (calls at 0x28100E and 0x281029, inlined at 0x2E134C and 0x2E1362) go straight to the Steam client, which stores them while offline and syncs them later.

**Unproven:** that no peer-to-peer send bypasses the gate. The trace of the upload path found no peer-to-peer transport in this build, while the net system below builds packet classes. Following Net_SendSync 0x2F7AF0 to the Steam networking call it ends in (if any) would settle it.

## Net system and packets

The net system object (0xBED930) is shut down at exit by 0x2FC6B0, which does work only when the byte at 0xBC2D8D is set. The flag at 0xBED97C marks online play. Net_SendSync (0x2F7AF0) returns at once when it is clear, so offline its callers (life changes, battle set-up, the net code) pay nothing.

Some Gauntlet code runs on both sides of this flag. GauntletShare_InitRolls 0x1ADFE0 has one caller, case 1 of the visitor state machine 0x1AD940, which calls it offline when 0xBED97C is 0 and online after 0x2FA4C0(1). Its party scan at 0x1AE240 makes it exit, with no visitor share roll, when a party member's section is above 0x95 (see the party shorts in [17-save-data.md](17-save-data.md)). A mod that changes this function changes the online path too, unless its change first tests 0xBED97C.

Online, Net_SendSync builds a CPacketArchive and serialises one packet class by kind:

| Kind | Packet |
|---|---|
| 0 | CPacketActSync |
| 2 | CPacketArmyPos |
| 5 | CPacketLoseBoss |
| 6 | CPacketActDamage |
| 0x10 | CPacketArmyAlgoPos |
| 0x13 | CPacketKeySync |
| 0x19 | Gauntlet / Duel set (CPacketUnlMiasmaArmy, CPacketUnlConstSync, CPacketStart, CPacketDuelPlayerInfo) |

Kinds 3, 4, 7-10, 0x11, 0x12 and 0x14-0x17 go through helpers. The packet factory table is CPacketHandler (global 0xBED930) +0x08, 0x80 slots, filled by NetPacketHandler_Init (0x2FD150); type 0x33 has no factory. Packet field layouts were not decoded.

## What gets uploaded

| Data | Builder | RVA | Filtering |
|---|---|---|---|
| Customize (Musou Battlefield) slots, 3 x 0x6168 | Slot upload | 0x27FAC0 | Uploaded whole; only the text is filtered |
| Gauntlet share records | GauntletShareRec_Serialize | 0x2676D0 | Writes the party's character ids into the rival records at game data +0x37A5DC / +0x37B9DC, then uploads |
| Customize first upload | Customize online window, state 7 | 0x375230 | Raises upload counters and saves as part of the upload |
| Leaderboard scores | UploadScore | 0x6BA610 | Score and detail ints |

Gauntlet sharing is gated by bit 4 of the network setting at game data +0x5136C, which is off by default. With it off, the rival pick always takes a random team and never touches the share records.

In a modded game, any id a mod adds (new character slots, new unit types, new weapon rows) that ends up in a customize slot or a Gauntlet party is uploaded as-is. Nothing in these builders checks ids against the stock ranges. Other players' games would receive ids they do not have.

## What the game trusts from other players

All of these are stock and online only:

| Handler | RVA | Problem |
|---|---|---|
| CPacket4Byte_Apply, kind 0xA | 0x2F0200 | A peer byte indexes a 144 x 0xB0 table without a check and writes +0x90 |
| DuelKeySync_Serialize | 0x2F27C0 | Count up to 127 against room for 60 |
| CPacketDuelDLCCardData, vtable slot 2 | 0x2F6420 | An unbounded peer card index writes 0x3E bytes at card table (game data +0x34A8D0) + index x 0x3E, which reaches anywhere in game data |
| CPacketDuelDLCCardData, vtable slot 3 | 0x2F6580 | A negative size passes the stream check and becomes a huge copy |
| Pong handler | 0x2FD490 | Stores a sample before its count < 10 test and never resets the count: writes past its 0xB0-byte object |
| Peer input readers | | Peer count up to 127 against 60 / 83 entries |
| GauntletRival_LoadRecord | 0x1AF400 | Uses the uploader name as a format string: a `%` in a name crashes |
| Duel ranking list line | 0x3B1D80 | Leaderboard name printed without a bound into a 128-byte stack buffer |
| Downloaded battlefield | | A 0x6168 slot is written raw into game data +0x15A788; unit ids and slot codes inside are trusted |

## Unknown / unproven

- **Settled:** ktol context +0x50 is write-only. It is set to 6 by KtolCore_Init (0x6B72AF) and to 5 by the setter 0x6B71D0 (from net start 0x2FC5D5 and CDuelOnlineFrame vf13 0x3B60A0). The context lives on the heap (pointer 0xBC1318), is never copied into another structure, and none of the 26 references to 0xBC1318 (all inside 0x6B6DD4..0x6B7341) reads +0x50.
- **Settled:** packet serialisation. Serialise is vtable +0x18 (slot 3), working on an archive with the buffer at +8, mode at +0x10 (0 write), capacity +0x14 and cursor +0x18; the body starts at packet +0x10 and multi-byte fields are in network byte order. Layouts were read for types 1-4, 0x32-0x3B, 0x64-0x67 and 0x6E (the Duel key and view syncs, Dead, LoseBoss, ActSync, ActDamage, ArmyPos, ArmyAlgoPos, KeySync, UnlMiasmaArmy, UnlConstSync, Start, 4Byte, DuelPlayerInfo, DuelDLCCardData); type 0x33 has no class. DuelDLCCardData (0x67) serialises at 0x2F6580 and CPacket4Byte (0x6E) at 0x2F0200.
- **Settled:** the packet factory table is never looked up by type, so it needs no bound check. It sits at handler 0xBED930 +8 (0x400 bytes, 128 slots), filled by NetPacketHandler_Init 0x2FD150 and freed by 0x2FCBE0. None of the 16 references to 0xBED930 indexes it (the state machine 0x2FB810 uses the session globals 0xBED938 / 0xBED940), and the 18 factory functions have no callers, so received packets are built without it. Which path builds them (from the ReadP2PPacket wrapper of COnlineP2p) is still open.
