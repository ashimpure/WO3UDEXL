# Archives and file loading

This file covers how WO3U stores its data files (the LINKFILE / LINKIDX archive pairs), how the engine finds a file by id, the compressed entry format, the threads and caches behind file reads, the known id ranges, and the loaders that trust the sizes and counts inside a file. Reference version: WO3U PC (Steam, 11 December 2026 capture).

Addresses are RVAs (offsets from the start of the loaded exe). They were read from a memory image of the running game, because the code section is encrypted on disk (03-copy-protection.md).

## One flat id space

The game sees every data file as one number from 0 to 36,199 (0x8D68 ids). The archive a file sits in decides nothing at load time. The engine merges all archive indexes into one table at boot, and every loader asks for a file by id alone.

No id at or above 36,200 can be served without changing code. The merged index is a fixed array of 0x8D68 entries at 0xE28CC8, File_LoadIndex reads only records 0-0x8D67, and the only code that indexes the array is File_LoadIndex (writes), File_LoadById (0x2DDCD0) and the weapon-pack loader (0x5B410). A larger id space needs a relocated, larger table and patches to all three.

Each index occupies 1,158,400 bytes. The four numbered indexes have 8,623, 50, 2,806 and 1,586 nonempty records respectively. Each language adds 2,022. With one language mounted the checked indexes give 15,087 distinct populated IDs, counting placeholders. No populated IDs overlap between the numbered archives or between a numbered archive and a language archive.

The archives sit in the data folder as pairs:

| File | Content |
|---|---|
| `LINKFILE_000.BIN` .. `LINKFILE_003.BIN` | File data |
| `LINKIDX_000.BIN` .. `LINKIDX_003.BIN` | One index per LINKFILE |
| `LINKFILE_JPN.BIN`, `LINKFILE_ENG.BIN`, `LINKFILE_CHT.BIN`, `LINKFILE_CHS.BIN` with `LINKIDX_JPN.BIN`, `LINKIDX_ENG.BIN`, `LINKIDX_CHT.BIN`, `LINKIDX_CHS.BIN` | Text and other per-language files |

Paths are built as `<data dir>/<name>` (format `"%s/%s"`).

## Mount and override order

File_MountAll (0x2DDF30) runs at boot. It clears the merged index, opens reader slots 0-7 on LINKFILE_000-003 and the four language archives, then calls File_LoadIndex (0x2DD9C0) for slots 0..3 in order at 0x2DE0D1 and for slot 4 + language at 0x2DE0F0. Only after these calls does it start FileReader, FileWriter and BackRead at 0x2DE148, 0x2DE1AE and 0x2DE36C respectively (requested stack 0x8000 bytes each). The language comes from scene manager +0x24: 0 Japanese, 1 English, 2 Traditional Chinese, 3 Simplified Chinese.

The merge loop at 0x2DDBB0..0x2DDC04 was run in isolation on the original indexes. An independent merge matched all five fields of every entry for all four language choices (144,800 entries including empty slots).

The English table at 0xE28CC8 in the 11 December reference image differs from that reconstruction at 457 ids. It has eight additional populated ids and different offsets for 449 existing entries. Of those 449, 13 also differ in unpacked size. A changed offset alone says nothing about the payload. The stock counts here come from the original indexes.

Each LINKIDX file is 0x8D68 records of 0x20 bytes, one per id:

| Offset | Type | Field |
|---|---|---|
| +0x00 | u64 | Offset in the matching LINKFILE |
| +0x08 | u64 | Unpacked size (0 = this archive has no such file). File_LoadById allocates and reads this many bytes |
| +0x10 | u32 | Stored size on disk (padded chunk header plus padded chunks). No reader found |
| +0x18 | u64 | Non-zero = compressed |

At 0x2DDBB0..0x2DDC04 the loader tests the full 64-bit unpacked size but stores only its low 32 bits. The stored-size field also contributes only its low 32 bits. File_LoadIndex skips records whose unpacked size is 0 and overwrites the merged entry for every other id. So a later index overrides an earlier one id by id: 000, then 001, 002, 003, then the language archive. A mod that ships its own data in a later slot (or in 003 or the language pair) replaces single file ids and leaves every other id alone.

A scan of all eight stock indexes agrees with the code. Of the 18,248 compressed entries, 18,238 have +0x08 equal to the chunk header's total uncompressed size and +0x10 equal to the stored extent. The largest valid chunk count is 498 in archive 002, ID 11483. The valid headers use chunk sizes of 64, 96, 128, 256, 512 and 1024 KiB. The other 10 (000: 5903, 6355, 6649, 6650, 6657-6660; 002: 12088, 12865) are flagged compressed but carry no valid chunk header. All 2,905 plain entries have +0x08 equal to +0x10.

File_LoadIndex allocates a buffer the size of the actual LINKIDX file and then walks 0x8D68 records without checking that size. A short index file is read past its heap block, so garbage records get merged, and a bad offset among them then hangs the plain reader. Extra records past 0x8D68 in a longer file are ignored. An index file must stay full length, even when most of its records are empty.

## Reader slots and the merged index

File_GetReader (0x2DDC20) returns a static object at 0xE282C0:

| Offset | Content |
|---|---|
| +0x000 | 8 CFileReader slots of 0x140 bytes (one per open archive, constructor 0x2DCC50) |
| +0xA08 | Merged index: 0x8D68 entries of 0x18 bytes |

Merged index entry:

| Offset | Type | Field |
|---|---|---|
| +0x00 | u32 | Unpacked size (index +0x08) |
| +0x04 | u32 | Stored size (index +0x10). No reader found |
| +0x08 | u64 | Offset inside the archive |
| +0x10 | u8 | Compressed flag |
| +0x11 | u8 | Archive slot (0-7) |

## Loading a file by id

File_LoadById (0x2DDCD0) takes (reader, id, destination, skip, max length). It refuses:

- ids at or above 0x8D68 (the test is signed, `jge` at 0x2DDD11, so a negative id is not refused and reads before the table);
- any id while the refusal flag at 0xBCAE09 is set (the background job table clears it when a job is added);
- any id while the application is closing (scene manager +0x21).

A zero unpacked size means the file is missing. The unsigned comparison at 0x2DDD52 accepts a skip only when it is strictly smaller than the file size. A skip equal to or larger than the size restarts at offset zero. The length cap at 0x2DDD60 applies only when nonzero. With no destination the loader requests the resulting length from the main heap with alignment 0x10 and frees that allocation if the read fails.

For plain entries the loader uses the selected reader's vtable slot +0x18 at 0x2DDEF9. Each call requests at most 1 MiB. In 60 isolated tests with a recording reader, the offsets, destination pointers and request lengths matched these rules, including at the exact file boundary.

Compressed entries use the static decompression context (getter 0x2DD360, context at 0xE27A20 with a 0x800-byte header buffer). The loader initializes a temporary reader on the stack. The reader passed to File_ReadCompressed (0x2DD440) in R8 at 0x2DDE38 is the mounted slot, computed as reader base + slot × 0x140. The plain-file tests do not establish partial decompression support.

The plain reader's read method (0x2DCF60) retries forever on a missing or short entry, so a bad offset or size in an index hangs the game.

## Compressed entry format

A compressed entry is the chunked zlib container used across Koei Tecmo games of this period. The engine reads the header as one 0x800-byte block:

| Offset | Type | Field |
|---|---|---|
| +0x0 | u32 | Chunk size (uncompressed bytes per chunk) |
| +0x4 | u32 | Chunk count |
| +0x8 | u32 | Total uncompressed size |
| +0xC | u32 x count | Stored size of each chunk |

The header is padded to 0x80 bytes ((count + 3) x 4, rounded up), and each chunk's data is padded to 0x80 too.

At 0x2DD7C0..0x2DD7F1 the engine compares the stored length with the expected output length. The final chunk uses the remaining byte count, or a full chunk for an exact multiple. A smaller stored length selects inflation (u32 compressed length followed by a zlib stream). An equal or greater length selects a raw copy of the expected number of bytes.

The distinction matters for placeholders. In each language archive 30 compressed records have a stored chunk longer than the expected output. For example, entry 5830 contains a 14-byte chunk with a 10-byte zlib stream encoding two bytes. A tool that always inflates this stream returns CRLF, whereas the engine branch above copies the first two bytes of the length word.

File_ReadCompressed is a two-stage pipeline. It posts the read of block n (1 MB of chunks, or 512 KB when the file is 1 MB or smaller) to the read job at context +0x200 and wakes it (Job_Signal, 0x4E3280). While that read runs, the calling thread inflates block n - 1 itself, then waits for both jobs (Job_Wait, 0x4E32C0). Context byte +0x218 aborts the loop. The double buffer comes from the GPU-side allocator (engine globals +0x20, vtable +0x38) when present, else from the main heap with 0x80 alignment.

Inflate runs through ktgl_CZlibDecompressor (0x55C5A0) over a memory stream and calls zlib 1.2.3 (version string checked): inflateInit_ 0x73FD10, inflate 0x73E740 with Z_FINISH, inflateEnd 0x73FCB0. Its allocator (0x55C810) hands out pieces of one scratch buffer of max(chunk size x 1.2 + 0x2800, chunk size x 2) bytes; its free routine is a shared `ret` stub (0x501540), so nothing is returned until the whole buffer goes. File_ReadCompressed discards the inflate result and silently skips a chunk whose memory stream fails to open. It returns 1 after the loop, and 0 only when its buffers cannot be allocated or a read fails. File_LoadById then returns the destination as a success. A chunk that fails to inflate is left holding whatever was in the buffer (a fresh main-heap block is not zeroed), and no caller can see the failure from the return value. Whether individual loaders validate the contents they get was not surveyed.

## Offset-table packs

Many files are packs of items addressed through a table at the start. OffTable_Bind (0x2DE510) binds a view {data, header words, stride, owned flag +0x10, big-endian flag +0x11} in one of six modes:

| Mode | Header words | Stride | Content |
|---|---|---|---|
| 0, 3 | 1 | 2 | Count, then (offset, size) pairs |
| 1, 4 | 1 | 1 | Count, then offsets only |
| 2, 5 | 0 | 2 | (offset, size) pairs, no count |

Modes 3..5 read big-endian table words. OffTable_Bind writes the data pointer at +0, header word count at +8, stride at +0xC and endian flag at +0x11. It leaves the ownership byte at +0x10 unchanged. OffTable_LoadById (0x2DE5A0) sets that byte after a successful load at 0x2DE602.

For item k, 0x2DE660 adds the offset in word `header + stride × k` to the data pointer. The size accessor at 0x2DE610 reads the following word. Use it only with offset/size pairs. Isolated tests checked 72 offsets and 48 sizes across the six modes, then all 47 pairs in file 32, file 14293 and its nested tree table. Motion packs use a different [size-list layout](09-animation.md).

OffList_Bind (0x2E72E0) takes a count followed by offsets. It stores the data pointer at +0, count at +8 and a separately allocated array of eight-byte pointers at +0x10. Passing null clears the count and releases the pointer array. The old data address remains at +0, so use the count to distinguish an empty list.

The main game-data pack is file 32 in archive 000. GameData_LoadEntry32 (0x247000) unpacks its 22 items into the game-data block pointed to by 0xBC4D48; table-format items go through a separate reader (0x2703D0) first.

## File system threads and caches

Two layers handle reads.

The archive layer runs on the FileReader, FileWriter and BackRead threads described above. ResStore_Insert (0x2DD150) is the file writer (mode 6, seek, write, size check).

File_LoadById itself is synchronous: it reads in 1 MB pieces through the archive reader's vtable +0x18. BackRead runs the 8-slot job queue at 0xC07040 (0x20 bytes per slot; state 1 queued, 2 running, 3 done; kick 0x2DC260, cancel 0x2DC1B0, service 0x2DCA00). The sort at 0x2DC3B0 puts running jobs before queued jobs and leaves completed jobs after empty slots. See the job table in chapter 01 for callback timing. Unit models, weapon packs and event-scene motion files load on it:

- The hub world (getter 0x4C6A0) queues back-read job 0x585E0. Through 0x5A240 it drains two request rings, 150 x 0x1D0 at hub +0x5491C (cursors +0x548C0 / +0x548C4) and 50 x 0x1C0 at hub +0x658FC (cursors +0x548D0 / +0x548D4), through 0x5A600 / 0x5A8C0. The model loader 0x54DC0 and the weapon-pack loader 0x5B410 call File_LoadById from there.
- Job 0x59590 drains 3 event-scene requests (hub +0x6BBAC, 0x60 bytes each) through 0x5C9D0, which handles motion file 0x1E1C + k, companion 0x2649 + k and optional companion 0x26A0 + k (15-scripts-and-events.md).
- The motion pack selector at 0x5C8F0 reads signed 16-bit values from file 10102, beginning at hub +0x4EBF6 after the first flag word. Its result is a relative motion id. The loader at 0x55290 uses 122 slots at hub +0x6C4CC and adds 0x1A7F at 0x55364. See chapter 09 for the separate mode and section ranges.

The ktgl path-based file system below is not on this path: FileSys_Read (0x55E3F0) has a single direct reference, a tail jump at 0x55C539 inside ktgl.

The ktgl file system sits under it. Its object lives at engine globals +0x108 (0xBBF7E0 + 0x108), and its worker thread is started by 0x561290. Its configuration (0xAE1870, flags 0x220007) allows 64 open files and 64 requests; a 65th open returns an error and does not crash. It copies paths of up to 0x400 characters, checks request priority against 7 (eight priority queues), and keeps a disk read cache of 0x868-byte records over 32 KiB slots with LRU eviction. FileSys_Read is 0x55E3F0 and FileSys_Write 0x55F0E0. The only raw write primitive is FileHandle_Write (0x566140); save files do not use it.

Known problems in this layer, all stock:

- On a disk I/O error the cache service (0x5646F0) leaves a record in state 3 or 4. A later eviction of the same path (0x564290) then waits forever.
- The path walkers copy only half of a multi-unit character, so non-ASCII install paths come out garbled. Root paths longer than 1023 characters are copied without a check.
- A read offset past the end of a file gives a negative length.

## Known file ids

| Id | Archive | Content |
|---|---|---|
| 0-31 | 000 | Index tables for the spoken-line audio |
| 32 | 000 | Main game-data pack (22 items: units, characters, weapons, bonds, items, Duel cards and more) |
| 43 | Language archives only | Battle notice templates (see below) |
| 3132 + weapon row | 000 | Weapon cards, 256x256 DXT1 |
| 6036, 6048 | Language archives | Front-end art (G1T) |
| 6041, 6043 | 000 | Front-end backgrounds (MP4 in an SV1G wrapper) |
| 6051-6053 | 6051 in language archives, 6052 and 6053 in 000 | Character select art, portraits, Gauntlet art |
| 6075-6368 | 000 | Sparse range with 210 populated IDs. 209 have a KWB2 signature within the first 60 decoded bytes. ID 6355 has an invalid chunk header |
| 7708 (0x1E1C) + part ID | 000 | Event motion carts for parts 0..86. Parts 51 and 52 are two-byte CRLF placeholders in all three event ranges. File 7795 is a G1M |
| 10059 | 000 | 13-item pack including G1T in item 2 and G1A signatures in items 4, 6 and 12 |
| 10100 | 000 | Costume table |
| 10102 | 000 | Motion-pack table |
| 10106, 10107, 10108 | 000 | Weapon parts, weapon type to bone map, part records |
| 12411 | 002 | Grass field |
| 14099 | 002 | Story intermission table. XL version 0x14, 12 columns, 0x777 rows of 0x30 bytes starting at +0x20 |
| 14283 | 002 | Gauntlet tactics (256 × 0xA6) and slot abilities (128 × 0x22). See chapter 18. |
| 14284, 14291, 14285 | 002 | Gauntlet stage rows (160), second table (200), quest table (100 rows, all used) |
| 14293, 14296, 14297 | 002 | AI behaviour trees (23 trees), unit type table (128 rows), 5 override rows |
| 14518 (0x38B6) + map | 002 | Stage points. Across map offsets 0..67 there are 56 XL and two LX tables of 50 rows each. See chapter 14 for the load ranges. |
| 14718-14749 | 003 | Spoken lines (KOVS) |
| 21729-21748 (0x54E1-0x54F4) | absent | No populated record in the eight checked indexes. Icon contents unverified |

File 43 has no entry in archive 000; each language archive has its own copy (ENG 0x98C bytes, plain). It is a mode-0 offset table with 2 items. Item 0 has a u32 count followed by that many string offsets. ENG, CHS and CHT have 49 rows each. JPN has 51. Item 1 has the same number of flag bytes as the corresponding item 0 count. In ENG these are the battle notices ("%s has defeated %s!", unit wiped out, morale, high alert, treasure, the Gauntlet Dragon Portal, miasma and escape point notices), with two-digit codes on nonempty rows. English row 46 is empty and rows 47 and 48 contain the dummy label. Other languages differ. The start-up station (0x2E1F30) allocates the message object at global 0xBC80B0, and Boot_LoadFile43 binds the pack at +0x00, the string list at +0x18 (count +0x20) and the flag bytes at +0x30. The string getter 0x2E85A0 (called from 0x189FE0, 0x18A2C0, 0x18A500, 0x18C150 and 0x235E50) returns notices 0-48 from the file, 49-68 from strings built into the exe (table 0xA7EE20, pointer array at 0xA7EBA0), and an empty string above 68. The built-in ID check at 0x2E85D0 precedes the file count check at 0x2E85E1, so even Japanese rows 49 and 50 are shadowed. The pointer array starts at 0xA7EBA0, indexed by 20 × language + id − 49. The caller at 0x18C150 loads the flag array pointer at 0x18C301. Every language has exactly 20 flag bytes set to 1 and all other flags zero.

Isolated execution of 0x2E85A0 for ids 0..71 in each language confirmed 288 lookups. A built-in id can resolve to an empty string even when it is in range. The last column refers to the executable's built-in entries only.

| Language | File 43 bytes | File rows | Empty built-in ids |
|---|---|---|---|
| JPN | 1,736 | 51 | 49, 63..68 |
| ENG | 2,444 | 49 | 49, 55, 60, 63..68 |
| CHT | 1,548 | 49 | 49, 55, 60, 63..68 |
| CHS | 1,552 | 49 | 49, 63..68 |

## Loaders that trust file contents

These loaders take sizes and counts from the file and check little or nothing. The stock files load through them without trouble; a hand-built or resized file can crash or hang the game.

| Loader | RVA | What it trusts | What happens |
|---|---|---|---|
| File_ReadCompressed | 0x2DD440 | Chunk size | 0 is invalid. Above the selected block size the quotient at 0x2DD4FE or 0x2DD51A is zero and cannot serve as the divisor at 0x2DD544 |
| File_ReadCompressed | 0x2DD440 | Chunk count | No cap against the 0x800-byte header; a count past what fits (509 chunks) reads past the header buffer |
| File_ReadCompressed | 0x2DD440 | Header total size | Written out regardless of the caller's buffer: heap overflow when it is larger than the index size |
| File_LoadById | 0x2DDCD0 | Index size | Ignores skip ≥ size and treats a zero length cap as unlimited; a compressed entry read short, or one whose header disagrees with its index size, overflows the heap |
| Zlib decompressor | 0x55C5A0 | Chunk u32 length | Larger than the scratch buffer leaves the input pointer NULL; the stream then reads from address 0 |
| Zlib scratch allocator | 0x55C810 | Stream length | A truncated stream (no end marker) can use up the scratch through the 32 KiB window; it then clears NULL before returning NULL |
| Plain reader | 0x2DCF60 | Index offset and size | Missing or short entry: retries forever (hang) |
| File_LoadIndex | 0x2DD9C0 | Index file length | Walks 0x8D68 records whatever the file size: a short file is read past its heap block |
| File_LoadById | 0x2DDCD0 | Id sign | Signed bound test: a negative id indexes before the merged table |
| Weapon-pack loader | 0x5B410 | Merged index sizes | Reads them with no bound; its id helper 0x5C110 returns -1 for an unknown row, which reaches File_LoadById as -1 |
| GameData_LoadEntry32 | 0x247000 | Row counts | Fixed loop counts: units 0x89E, characters 0x96, weapons 0x578, weapon types 0x78, mounts 0x10, skills 0x49, bonds 0x91 x 9, BGM 0x11D. Extra rows are ignored |
| Gauntlet_LoadTables | 0x266540 | Row counts | Fixed 160 / 200 / 100 rows, no stream length check: a short file is over-read |
| GauntletTactics_Load | 0x2643A0 | Part sizes of file 14283 | Uncapped copy into rooms of 0xA600 and 0x1100 bytes |
| BT_LoadTrees | 0x134830 | Tree file 14293 | 23 trees hard-coded; an unknown node category makes node creation return NULL and the loader writes to address 0xC; child and sibling bytes are unchecked |
| Intermission table | 0x3EB720 | File 14099 | Assumes 0x777 rows |
| G1T texture loader | 0x53FE80 | Per-texture extended header size | Copied to the stack without a check; keep it between 0xC and 0x14 |

For a repack, use at most 509 chunks. Match the header total to the unpacked index size. Use a positive chunk size no larger than 512 KiB for totals up to and including 1 MiB, or 1 MiB for larger totals. Store a chunk raw when its compressed representation including the length word would be at least as large as the expected output. Check the decoded bytes before use.

## Motion-pack table

- **Settled (corrected):** file 10102 is the motion-pack table after all: 255 rows x 7 shorts, loaded by 0x58390 into hub +0x4EBF4 and indexed by moveset section. Word 0 is a flag word; words 1-6 are motion pack ids (archive 6783 + id): the Gallery loads words 1-3 and battle loads words 4-6. The "file / G1T triples" reading was wrong. See 09-animation.md.
