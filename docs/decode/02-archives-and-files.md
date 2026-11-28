# Archives and file loading

This file covers how WO3U stores its data files (the LINKFILE / LINKIDX archive pairs), how the engine finds a file by id, the compressed entry format, the threads and caches behind file reads, the known id ranges, and the loaders that trust the sizes and counts inside a file. Checked in WO3U PC (Steam, current build).

Addresses are RVAs (offsets from the start of the loaded exe). They were read from a memory image of the running game, because the code section is encrypted on disk (03-copy-protection.md).

## One flat id space

The game sees every data file as one number from 0 to 36,199 (0x8D68 ids). The archive a file sits in decides nothing at load time. The engine merges all archive indexes into one table at boot, and every loader asks for a file by id alone.

The archives sit in the data folder as pairs:

| File | Content |
|---|---|
| `LINKFILE_000.BIN` .. `LINKFILE_003.BIN` | File data |
| `LINKIDX_000.BIN` .. `LINKIDX_003.BIN` | One index per LINKFILE |
| The four language archives and `LINKIDX_JPN.BIN`, `LINKIDX_ENG.BIN`, `LINKIDX_CHT.BIN`, `LINKIDX_CHS.BIN` | Text and other per-language files |

Paths are built as `<data dir>/<name>` (format `"%s/%s"`).

## Mount and override order

File_MountAll (0x2DDF30) runs at boot. It clears the merged index, opens reader slots 0-7 on LINKFILE_000-003 and the four language archives, starts the FileReader and FileWriter threads (0x8000-byte stack each), and then loads indexes with File_LoadIndex (0x2DD9C0) for slots 0, 1, 2, 3 and then 4 + language. The language comes from scene manager +0x24: 0 Japanese, 1 English, 2 Traditional Chinese, 3 Simplified Chinese.

Each LINKIDX file is 0x8D68 records of 0x20 bytes, one per id:

| Offset | Type | Field |
|---|---|---|
| +0x00 | u64 | Offset in the matching LINKFILE |
| +0x08 | u64 | Unpacked size (0 = this archive has no such file) |
| +0x10 | u32 | Stored (compressed) size |
| +0x18 | u64 | Non-zero = compressed |

File_LoadIndex skips records whose size is 0 and overwrites the merged entry for every other id. So a later index overrides an earlier one id by id: 000, then 001, 002, 003, then the language archive. A mod that ships its own data in a later slot (or in 003 or the language pair) replaces single file ids and leaves every other id alone.

File_LoadIndex always reads the full 0x8D68 x 0x20 bytes. An index file must stay full length, even when most of its records are empty.

## Reader slots and the merged index

File_GetReader (0x2DDC20) returns a static object at 0xE282C0:

| Offset | Content |
|---|---|
| +0x000 | 8 CFileReader slots of 0x140 bytes (one per open archive, constructor 0x2DCC50) |
| +0xA08 | Merged index: 0x8D68 entries of 0x18 bytes |

Merged index entry:

| Offset | Type | Field |
|---|---|---|
| +0x00 | u32 | Unpacked size (from LINKIDX +0x08) |
| +0x04 | u32 | Stored size (from LINKIDX +0x10) |
| +0x08 | u64 | Offset inside the archive |
| +0x10 | u8 | Compressed flag |
| +0x11 | u8 | Archive slot (0-7) |

## Loading a file by id

File_LoadById (0x2DDCD0) takes (reader, id, destination, skip, max length). It refuses:

- ids at or above 0x8D68;
- any id while the refusal flag at 0xBCAE09 is set (the background job table clears it when a job is added);
- any id while the application is closing (scene manager +0x21).

A size of 0 means the file is missing. Otherwise it reads size - skip bytes, capped by max length, into the destination, or into a new main-heap block when the destination is null (that block is freed again on a read error). Plain entries are read in 1 MB pieces through the slot's reader (vtable +0x18). Compressed entries go through a temporary CFileReader, the static decompression context (getter 0x2DD360, context at 0xE27A20 with a 0x800-byte header buffer) and File_ReadCompressed (0x2DD440).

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

Each chunk's data is a u32 compressed length followed by a raw zlib stream. A chunk whose stored size is below the chunk size is inflated; a chunk whose stored size equals the chunk size is copied raw. The last chunk uses the remainder.

File_ReadCompressed is a two-stage pipeline. It posts the read of block n (1 MB of chunks, or 512 KB when the file is 1 MB or smaller) to the read job at context +0x200 and wakes it (Job_Signal, 0x4E3280). While that read runs, the calling thread inflates block n - 1 itself, then waits for both jobs (Job_Wait, 0x4E32C0). Context byte +0x218 aborts the loop. The double buffer comes from the GPU-side allocator (engine globals +0x20, vtable +0x38) when present, else from the main heap with 0x80 alignment.

Inflate runs through ktgl_CZlibDecompressor (0x55C5A0) over a memory stream and calls zlib 1.2.3 (version string checked): inflateInit_ 0x73FD10, inflate 0x73E740 with Z_FINISH, inflateEnd 0x73FCB0. Its allocator (0x55C810) hands out pieces of one scratch buffer of max(chunk size x 1.2 + 0x2800, chunk size x 2) bytes; its free routine is a shared `ret` stub (0x501540), so nothing is returned until the whole buffer goes. File_ReadCompressed does not check the inflate result, so a failed chunk is left unwritten.

## Offset-table packs

Many files are packs of items addressed through a table at the start. OffTable_Bind (0x2DE510) binds a view {data, header words, stride, owned flag +0x10, big-endian flag +0x11} in one of six modes:

| Mode | Header words | Stride | Content |
|---|---|---|---|
| 0, 3 | 1 | 2 | Count, then (offset, size) pairs |
| 1, 4 | 1 | 1 | Count, then offsets only |
| 2, 5 | 0 | 2 | (offset, size) pairs, no count |

Modes 3-5 read the table byte-swapped (big-endian). Item k's offset is data[header + stride x k]; its size, when present, is the next word. OffTable_LoadById (0x2DE5A0) loads a file by id, binds it and marks it owned. OffList_Bind (0x2E72E0) turns a u32 count + offsets block into a heap array of pointers.

The main game-data pack is file 32 in archive 000. GameData_LoadEntry32 (0x247000) unpacks its 22 items into the game-data block at 0xBC4D48; table-format items go through a separate reader (0x2703D0) first.

## File system threads and caches

Two layers handle reads.

The archive layer runs on the FileReader and FileWriter threads described above. ResStore_Insert (0x2DD150) is the file writer (mode 6, seek, write, size check).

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
| 43 | | Boot offset table, loaded by the start-up station |
| 3132 + weapon row | 000 | Weapon cards, 256x256 DXT1 |
| 6036, 6048 | | Front-end art (G1T) |
| 6041, 6043 | | Front-end backgrounds (MP4 in an SV1G wrapper) |
| 6051-6053 | | Character select art, portraits, Gauntlet art |
| 6075-6368 | 000 | Combat voice banks (KWB2) |
| 7708 (0x1E1C) + character | | Story event motions, characters 0-86 only |
| 10059 | | Musou cameras (G1A) |
| 10100 | | Costume table |
| 10102 | | Motion-pack table |
| 10106, 10107, 10108 | | Weapon parts, weapon type to bone map, part records |
| 12411 | | Grass field |
| 14099 | | Story intermission table (0x777 rows assumed) |
| 14283 | | Duel character records |
| 14284, 14291, 14285 | | Gauntlet stage rows (160), second table (200), quest table (100) |
| 14293, 14296, 14297 | | Gauntlet behaviour trees, unit type table (128 rows), 5 override rows |
| 14518 (0x38B6) + map | | Stage point files (50 rows at most) |
| 14718-14749 | 003 | Spoken lines (KOVS) |
| 21729-21748 (0x54E1-0x54F4) | | DLC battlefield icons |

## Loaders that trust file contents

These loaders take sizes and counts from the file and check little or nothing. The stock files load through them without trouble; a hand-built or resized file can crash or hang the game.

| Loader | RVA | What it trusts | What happens |
|---|---|---|---|
| File_ReadCompressed | 0x2DD440 | Chunk size | 0 or above 1 MB divides by zero |
| File_ReadCompressed | 0x2DD440 | Chunk count | No cap against the 0x800-byte header; a count past what fits (509 chunks) reads past the header buffer |
| File_ReadCompressed | 0x2DD440 | Header total size | Written out regardless of the caller's buffer: heap overflow when it is larger than the index size |
| File_LoadById | 0x2DDCD0 | Index size | Sizes the buffer from size - skip, capped by max length; a compressed entry read short, or one whose header disagrees with its index size, overflows the heap |
| Zlib decompressor | 0x55C5A0 | Chunk u32 length | Larger than the scratch buffer leaves the input pointer NULL; the stream then reads from address 0 |
| Zlib scratch allocator | 0x55C810 | Stream length | A truncated stream (no end marker) can use up the scratch through the 32 KiB window; it then clears NULL before returning NULL |
| Plain reader | 0x2DCF60 | Index offset and size | Missing or short entry: retries forever (hang) |
| File_LoadIndex | 0x2DD9C0 | Index file length | Always reads 0x8D68 x 0x20 bytes |
| GameData_LoadEntry32 | 0x247000 | Row counts | Fixed loop counts: units 0x89E, characters 0x96, weapons 0x578, weapon types 0x78, mounts 0x10, skills 0x49, bonds 0x91 x 9, BGM 0x11D. Extra rows are ignored |
| Gauntlet_LoadTables | 0x266540 | Row counts | Fixed 160 / 200 / 100 rows, no stream length check: a short file is over-read |
| DuelCharRecs_Load | 0x2643A0 | Part sizes of file 14283 | Uncapped copy into rooms of 0xA600 and 0x1100 bytes |
| BT_LoadTrees | 0x134830 | Tree file 14293 | 23 trees hard-coded; an unknown node category makes node creation return NULL and the loader writes to address 0xC; child and sibling bytes are unchecked |
| Intermission table | 0x3EB720 | File 14099 | Assumes 0x777 rows |
| G1T texture loader | 0x53FE80 | Per-texture extended header size | Copied to the stack without a check; keep it between 0xC and 0x14 |

A packer that writes the real compressed byte count for every chunk, complete zlib streams, a chunk size of 1 MB or less and a total size equal to the index size stays clear of every decompressor row above.

## Settled since first publication

- File 43 is the per-language battle notice text. Notice ids below 49 come from the file, 49 to 68 from strings in the exe, and ids above 68 are empty.
- LINKIDX +0x08 is the unpacked size and +0x10 the stored size; the table above was corrected to match.
- No caller checks the inflate result. A corrupt compressed entry is used as whatever the buffer holds.
- Ids above 36,199 cannot be served without code changes. The merged index is a fixed 0x8D68-entry array at 0xE28CC8 with three indexers: File_LoadIndex, File_LoadById and the weapon-pack loader 0x5B410.
- File_LoadById's id test is signed (jge at 0x2DDD11), so an id of -1 reads the record before the table.
- File_LoadIndex walks all 0x8D68 records even when the index file is shorter, reading past the end of the file buffer.

## Unknown / unproven

- **Unproven:** the exact file names of the four language LINKFILEs (only the index names were read from code). A directory listing of a stock install settles it.
- **Unproven:** how models and textures stream (the async path). They may use the background job table and the ktgl file system queue rather than File_LoadById directly; this was not traced end to end. Following one model load from the costume table to the G1M loader would settle it.
