# WO3U decode reference

This is a reference to how the Warriors Orochi 3 Ultimate PC engine works, written for modders. It draws on disassembly of the PC executable, archive inspection and runtime observations. Each page describes one system: what the engine does, the functions and data layouts involved, the file formats it reads, the limits that crash or corrupt the game when content goes past them, and what is still unknown.

The reference build is the Steam PC version captured on 11 December 2026. Check addresses against your own build. The on-disk WO3U.exe checked here is 13,242,592 bytes (SHA-256 `dd496c63f1998db16987b61390c064cb876431350b760ee3781c72079ef6a281`). Its PE header specifies AMD64, preferred base 0x140000000 and SizeOfImage 0xFDF000. The hash identifies the disk file only. For stock archive counts use the original LINKIDX files. The [archive chapter](02-archives-and-files.md) details 457 differences between the captured English runtime index and a fresh merge of those files. A code trace describes what a path does when reached. It does not establish that stock content reaches that path. Where a page uses data from another Koei Tecmo game, such as Samurai Warriors 4, it says so next to the claim.

## How to read the addresses

Addresses are RVAs: offsets from the start of the loaded exe. Add the module base the game was loaded at to get a live address. Look up RVAs in a memory dump of the running game, or an unpacked image. The `.text` section on disk is encrypted by the SteamStub copy protection and only decrypted at start-up (see [03-copy-protection.md](03-copy-protection.md)). A memory image taken with no mods loaded (11 Dec 2026) matches the modded reference image used for these pages everywhere in `.text` except the two fix.dll divisor patches at 0x29B300 and 0x2D981A, so addresses read from either image agree. Comparing the virtual section [0x1000, 0x7813D8) gives ten differing bytes, at 0x29B303..0x29B307 and 0x2D981D..0x2D9821. The two earlier addresses mark the starts of the DIVSS instructions.

Function names are descriptive labels given during the read. The game ships without symbols, so the names are not Koei Tecmo's. Structure offsets are written as `+0x..` from the start of the object being described.

Items marked **Unproven** are readings that a full trace has not settled yet. Each one says what would settle it.

## Pages

| Page | What it covers |
|---|---|
| [01-engine-and-threads.md](01-engine-and-threads.md) | Exe layout, boot order, main loop and frame timing, threads, heaps and arenas, C runtime behaviour |
| [02-archives-and-files.md](02-archives-and-files.md) | LINKFILE / LINKIDX archives, file ids, compressed entries, file threads and caches, loaders that trust sizes |
| [03-copy-protection.md](03-copy-protection.md) | The SteamStub section, what runs before game code, what makes the game close itself |
| [04-online.md](04-online.md) | Steam glue, the ktol online library, TUS storage, UGC, leaderboards |
| [05-rendering-and-shaders.md](05-rendering-and-shaders.md) | Direct3D 11 device, render command buffer, draw lists and culling, shaders, post effects, shadows, sky and grass, resolution |
| [06-textures-g1t.md](06-textures-g1t.md) | The G1T texture container, formats, mips, texture binding |
| [07-models-g1m.md](07-models-g1m.md) | G1M chunks, skeletons, geometry, skinning, LOD, model pools |
| [08-cloth-physics.md](08-cloth-physics.md) | NUNO1-5, NUNV, NUNS, HAIR and SOFT chunks, the cloth solvers |
| [09-animation.md](09-animation.md) | Motion files, pose queues, sampling, blends, foot IK, per-frame pose memory |
| [10-effects-g1fx.md](10-effects-g1fx.md) | G1FX packs, emitters, operators, curves, shapes, trails, the effect manager |
| [11-sound.md](11-sound.md) | KTSL2, KWB2 banks, voices, streams (Ogg, KOVS, RIFF, KTAC), codecs, mixer |
| [12-units-and-ai.md](12-units-and-ai.md) | Actor slots and pools, unit types and officer sections, squads and tactics, unit AI, spatial grid, spawning, mounts |
| [13-battle-and-hits.md](13-battle-and-hits.md) | Hit detection, damage, bullets, reactions, musou, EXP and drops, battle camera |
| [14-stages-and-collision.md](14-stages-and-collision.md) | Stage files, map header, collision and physics queries, terrain, grass, area hazards, minimap |
| [15-scripts-and-events.md](15-scripts-and-events.md) | Battle trigger scripts, scenario packs, event scenes and movies, story flow |
| [16-ui-and-menus.md](16-ui-and-menus.md) | 2D UI framework, front-end flow, HUD, menus, list caps, input |
| [17-save-data.md](17-save-data.md) | SAVEDATA.BIN layout, serializer, commit and rollback, suspend data, old-format import |
| [18-game-data-tables.md](18-game-data-tables.md) | The game-data pack, unit table, character and weapon tables, tactics, growth, recipes, bonds |
| [19-text-and-fonts.md](19-text-and-fonts.md) | XL text tables in the language archive, text readers and their row caps, font glyph lookup |
| [LIMITS.md](LIMITS.md) | Hard limits from the chapters in one table, with addresses |

## Rules that save the most crashes

These come up again and again across the pages. The page for each gives the address and the detail.

- Stock caps are fixed in code. A battle holds 180 units (0xB4). The unit table has 0x89E rows. There are 150 officer sections numbered 0 through 0x95, and many menus and lists stop at 145 (0x91). Content past these is skipped at best and overwrites memory at worst.
- Many loaders copy as many bytes as a file says, into fixed buffers. Keep counts inside the limits in [LIMITS.md](LIMITS.md) even where the stock files never get close.
- A skeleton has at most 192 joints (the largest stock skeleton has 174). A skinned draw uses at most 32 bones. A G1M vertex attribute list has at most 32 elements.
- G1FX emission shapes 13 to 15 sample a mesh through a pointer that stock data always leaves at zero. Do not write those shape kinds.
- MS-ADPCM audio must have at most 2 channels and at most 512 samples per block. Common encoder defaults (1,012 to 2,036) crash the decoder.
- The Ogg Vorbis decoder is Tremor with CVE-2018-5146 unpatched. Only feed it files from a standard encoder. A looping KOVS stream may log at most 5 seek regions at its loop start; stock tracks use 3 at most.
- Never run online features with modified data. The online layers send ids without checking them.
- Nothing may be patched or breakpointed inside the SteamStub section, and no debugger may be attached at start-up. Code patches have to wait until `.text` is decrypted.

## Porting characters

Character porting has its own guide: [CHARACTER_PORTING.md](../../CHARACTER_PORTING.md).
