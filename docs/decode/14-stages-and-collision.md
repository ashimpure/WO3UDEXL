# Stages and collision

This file covers stage (map) files and how the engine loads them, the map header with its regions and area grid, collision (the stage collision grid, the physics shapes, BVH meshes and queries), terrain and the height map, grass, sky and environment, area hazards, the minimap, and object and gimmick placement. Reference version: WO3U PC (Steam, 11 December 2026 capture). Every address is an RVA (offset from the start of the loaded exe), read from the unpacked image. "m" is the map id; archive ids are LINKIDX ids. Global names (battle data, game data, AI manager) are the same as in file 12.

| Global | RVA | What it is |
|---|---|---|
| stage | 0xBC82B0 | stage system: placement lists, light and wind blocks |
| stage models | 0xBC82B8 | stage texture heap and model slots |
| ground map | 0xBC82C0 | GTSO tile grid and nav cell bytes |
| ship table | 0xBC82A8 | 16-slot ship / moving-floor table |
| gimmick manager | 0xBC8280 | stage gimmicks |
| object grid | 0xBEE1C0 | spatial hash of map objects (layer mask, query stamp at +4) |
| stage collision grid | 0xBC9C70 | ray and water queries |
| area level grid | 0xBC2CE0 | per-cell danger level |

## How it works

Battle set-up loads the scenario and the map header, builds the regions and the 128 x 128 area grid in the battle data, then Stage_Load 0x4C5D10 loads the per-map files (tile grid, terrain, models, collision, objects, textures, sky, grass) and Stage_BuildObjects 0x4C9700 places gimmicks and map objects. The world is a square from 0 to 128,000 units on x and z. Every grid in this file divides that square: the area grid into 1000-unit cells, the nav maps into 250-unit cells, the stage collision hash into 2000-unit cells, the water grid into 4000-unit cells.

## Stage files

The table lists the ordinary file bases. Use the remapping below for additional maps. Most files are in archive 002. The 68 populated GTSO offsets in the range 0..73 are 0..47, 50..55 and 60..73. The last six offsets serve map IDs 90..95.

For the same offsets, the G1T range at 11125 is split between archives 000 (18 entries) and 001 (50 entries). StageTex_Init selects the bases at 0x4CE897 and 0x4CE8A3. The lighting files at 12040 have two sets for offsets 1, 11, 17, 29, 31, 41, 47 and 61. The other 60 have one set. Each set is itself an offset table of six items.

For the map event points at 14518, the 56 populated little-endian XL files each have 50 rows of 17 bytes starting at +0x1F. Offsets 48 and 49 contain byte-swapped LX tables with the same dimensions. They fall outside the ordinary load ranges at 0x1AA5DA..0x1AA634.

| Base | First id | Format | Loader | Contents |
|---|---|---|---|---|
| 0x2B75 | 11125 | G1T (archives 000 and 001) | StageTex_Init 0x4CE760 | stage streaming data and texture pack |
| 0x2E74 | 11892 | GTSO | 0x4CDEB0 | tile grid |
| 0x2EBE | 11966 | raw W x H bytes | 0x4CDEB0 | one attribute byte per GTSO cell |
| 0x2F08 | 12040 | nested pack | 0x4CDEB0 | one or two sets of six 0x440-byte lighting presets |
| 0x2F53 | 12115 | BO2O | Stage_LoadBO2O 0x4C4460 | placed objects |
| 0x2F9D | 12189 | header + 4-byte rows | Stage_LoadFileTable 0x4AEEC0 | small id table (id, type, x, y) and gimmick links |
| 0x2FE7 | 12263 | GT1G | 0x4D7010 | stage textures |
| 0x3031 | 12337 | pack: KFTK, 3 x GT1G, 3 x _S2G | 0x4D7010 | terrain and its shaders |
| 0x307B | 12411 | params + G1T | 0x4D7010 when the GTSO flag is set | grass field |
| 0x30C5 | 12485 | five-item size table, then MDLK0600 and model data | Stage_LoadModels 0x4D2C80 | stage model groups |
| 0x3112 | 12562 | COLK | Stage_Load 0x4C5D10 (see Collision) | collision hulls |
| 0x315F | 12639 | AXEF (0x50-byte records) | MapAnimXforms_Load 0x4D7F30 | map animation |
| 0x31AA | 12714 | per-object lightmap pack | 0x4D2400 | object lightmaps |
| 0x31F4 | 12788 | _COK | Stage_LoadCOK 0x4D8520 | occluder quads for unit visibility (0x9D080) |
| 0x323E | 12862 | G1M + texture pack | Stage_LoadSkyPack 0x4B8470 | sky dome / far backdrop; the pack index comes from BO2O header +0x10 (below 0x30) |
| 0x3273 | 12915 | XLS, 6 sheets | Minimap_LoadTable 0x155110 | minimap layout table |
| 0x32B9 / 0x32FF | 12985 / 13055 | texture packs | Minimap_Load 0x154CD0 | two minimap images |
| 0x38B6 | 14518 | XLS rows of 0x11 | ScnPoints_Load 0x1AA560 | map event points |

Common files: 12114 (78-entry table, also the stage common shader file), 11276 (common texture pack), 12912 (opened before every map header).

Id ranges: the file loaders accept m below 0x46 (stock), 0x46..0x59 (DLC block) and 0x5A..0x5F (extra block), each with its own base, and reject 0x60 and up. Map ids 90..95 use their own bases; for COLK and GTSO those bases make maps 90..95 read the files of maps 68..73 (0x30FC + m = 0x3112 + m - 0x16). The map header loader (MapHeader_Load 0x2269D0) has no such guard. An id of 0x60 or more reads an unrelated file (0x1710 + m). Minimap_Load maps ids up to 0x62, the stage effect pack loader refuses ids above 0x62, and the sky pack index (from BO2O header +0x10) must be below 0x30.

Every battle path takes the map id from party config +0x30. Its writers are Scenario_MapId 0x400500 (Free, Story and Gauntlet set-up), fixed values (0x5A at 0x39AEC0, 0x5A + n at 0x3B7520 / 0x3B9470, 0x25 at 0x4166C0) and the online set-up 0x42ADB0. Scenario_MapId bounds only the stage id (below 0x19A; DLC banks 100..299 and 400..409) and returns column 0 of the scenario sheet as an s16 with no range check, so any scenario row can name a map id up to 0x7FFF. Only the map header loader accepts such an id. The GTSO loader 0x4CDEB0, Stage_Load 0x4C5D10 and the other per-map loaders refuse m of 0x60 or more before they build a file id, and Stage_Load's caller 0x4CEA30 ignores the failure, so the battle goes on without stage objects (Stage_BuildObjects 0x4C9700 is skipped). Serving files at base + m does not help, because the loaders never compute that id. A new map id therefore needs the per-map loaders patched, or reuse of the DLC block 0x46..0x59, whose files are empty in stock archives.

The GTSO loader 0x4CDEB0 takes the grid width W (u32 at file +8) and height H (+0xC) with no cap and no file-size check: 8-byte cell records start at +0xD0, and the second section starts at +0xD0 + W x H x 8 (a 64-bit product). Cells are 500 units. The readers (0x28C190, 0x4D17F0, 0x4D18E0) compute the cell as pos x 0.002 clamped to 0..255 and use W as the row stride, so 256 x 256 (the 128,000-unit world) is the effective maximum. A file shorter than 0xD0 + W x H x 8 is read past its end. Across all 68 GTSO files both dimensions are multiples of eight from 64 through 256. Each paired attribute file has exactly W × H bytes.

## Map header and regions

MapHeader_Load 0x2269D0 reads file 0x1710 + m (m 50..55: 0x170E + m; 60..69: 0x170A + m; 90..95: 0x16F4 + m; DLC: 0x53D3 + m), a pack of five parts of 640, 3072, 81920, 60 and 24 bytes.

| Part | Reader | Contents |
|---|---|---|
| 0 | Region_LoadFromHeader 0x227AD0 | 128 regions x 5 bytes: kind, centre cell x, centre cell z, +0xA4C byte, "mounts allowed" byte |
| 1 | 0x226C90 | region link table (3072 bytes, into region +0x10..+0x27) |
| 2 | MapGrid_LoadCells 0x2295C0 | 128 x 128 cells x 5 bytes, z outer / x inner (81920 bytes) |
| 3 | BaseRecords_LoadFromHeader 0x229140 | 20 complete three-byte records in this part. The loop covers 24 bases and reads the final four records from the start of part 4 |
| 4 | 0x236930 | rest of the layout |

Regions: 128 records of 0xA60 at battle data +0x9E020 (0x80 = none).

Region kind (+0x48) has only three writers: the record init 0x227380 (0x227390), Region_LoadFromHeader (entry 0x227AD0, load of byte 0 of each five-byte part-0 row at 0x227B25, store at 0x227B2D) and 0x1C7B60 (0x1C7BE0, kind 4 for two area groups from table 0xAC0510). Kind 5 is a ship (ferry) lane and comes only from map-header data: map 15, Dongkou (scenarios 3, 52, 322; header 5919) has 12 lane regions (38, 40, ... 61, each linked to one land region) and maps 56 / 62 (shared header 5960; map 62 = scenarios 105, 106, 115, 345) have 3 (37, 96, 107). The lanes match the ship routes: map 15's 12 routes (12204 item 1) sit at the 12 lane x values (20500..71500), map 62's routes 3-5 (12251) at its 3 lanes, and every kind-5 cell has GTSO attribute bit 3 (162 / 162 on map 15, 182 / 182 on map 62). Region_BuildCellLists 0x2207F0 ORs mode bit 15 straight into mode +0 (0x220AD4, not through the request word) when a map has any kind-5 region: its loop at 0x220A58 walks the 128 regions, skips kinds 8 and up and tests the kind dword +0x9E068 for 5 (map 15, entry 5919: 52 regions of kind 0, 12 of kind 5, 64 of kind 8). It has two callers, the stage load 0x224800 (from 0x1BDFD0 with argument 0 and 0x2D3060 with 1) and 0x456530 from CWBCastleFrame vf12 (camp only); 0x1BDFD0 also makes the mode bit 14 request, and both run at the scenario pick, before Begin Battle (live, 0x1BBF5D ran 30 s before Begin Battle). The ship table [0xBC82A8] is read by 0x134550 (ship index at a point, needing mode bit 15 and attribute bit 3, else 999), 0x134620 (ship position and the region under it) and 0x1C7C70, which places an officer in a lane, storing the ship index at AI record +0x88 and the position relative to the ship at +0x50; placement 0x1C8200 accepts a lane cell only when a ship is on it, and 0x1C806F runs only while an AI officer is aboard. With mode bit 14 set (maps 13 / 15), AI officers in a lane are put back on the nearest dock cell (0x1262A0 jumps at 0x126433 to 0x1C7EA0, which calls 0x1C7C70 at 0x1C81C5, writing officer +0x20, unit record +0, AI slot +0 and AI record +0; gated on region +0xFC kind 5, not paused (mode & 0x5800000), CActData +0x1D & 0x3F == 0x3F, 0x1291C0 / 0x1276D0 / 0x111940, roster +0xC == 0 and 0x235AC0), and squads get a move goal to the nearest bank region with +0xA51 (0x12F040 -> 0x1C8490). Map 13 (Fan Castle) has no lanes, so bit 14 does nothing there. No AI goal targets a lane: 0x1262A0 only takes officers off (inside 0x1C7EA0, 0x1C806F calls 0x1BBC30 and 0x1C81C5 calls 0x1C7C70) or re-places them (0x1C8200 through 0x126498). Officers board in two ways: scripted, where op 720 (0x18CA10) warps slots onto a lane and op 570 sails the ship (scenario 3 triggers 51 / 72 / 122 / 127 / 138 / 146), or routed, chasing player 1 when player 1 stands on a docked deck. Lane links come from the area-event table (archive 45, loaded by 0x197410; map 15's row at offset 81444 holds 125 records of 0x2B): records 18 + 8j / 22 + 8j set the lane-to-near-dock link to 0 and 19 + 8j / 23 + 8j set it to 2, and byte 0 is the gimmick event k that drives the ships (12204: ship j uses events 16 + 8j..23 + 8j); 0x1C7520 flags a change between 0 and non-zero and 0x1971F0 calls 0x117280, which resets the path cache. The path search 0x1B4330 (run by 0x1B3A80) relaxes a link (to, a, b) only if b is not 0 and (a is not 0, or b is 1, or the neighbour's kind is 3), so 0 = blocked and 2 = passable. In scenario 3, trigger 1's records 18 + 8j close every near-dock link at battle start, and they reopen only through 23 + 8j (trigger 73 for lane 42, trigger 52 / record 103 for lane 46, trigger 123 for lane 51); lane 48 to the far dock 47 stays open all battle. A unit cannot walk onto a lane cell (water attribute bytes 1 / 2 = 7) unless a ship covers it (0x134550 not 999); which movement caller refuses the step is not fully read. The move back to the dock needs, after the kind-5 check at 0x1263C9: flags & 0x5800000 == 0, unit +0x1D & 0x3F == 0x3F, the current action row's byte +2 bit 0 (0x1291C0; only actions 52 / 53 / 54 have it, in packs 6928 / 6942 / 7084, probably falling into water), record +0xF8 bit 0 and roster +0xC == 0 (0x1276D0), and group +0x90 bit 12 or 0x235AC0 (0x111940). So only a unit knocked into a lane is moved back; units that op 720 warps onto a deck stay there by design, and the re-place branch 0x1C8200 needs unit +0x32C bit 13. Live in scenario 3, the load raised area events 1-15 (odd), 16 + 8j, 18 + 8j and 25 + 8j for all 12 ships, then 112, 114, 87, 101 and 103 (0x197680; the gimmick list 0x4AF080 matches), and trigger 51 ran op 720 (slot 15 to x 41, z 73: lane 46, ship 10) and op 570 with event 101, after which 0x1263C9 saw about 50 unit records in region 46 (1,577 passes) and one in 48. 0x126498, 0x1C806F, 0x1C7C70 and 0x12F1DD did not run, so the move back to the dock is not yet seen, which is expected, since none of those units was knocked into the water.

| Offset | Meaning |
|---|---|
| +0x00 | centre point (cell x 1000 + 500) |
| +0x10 | 8 links x 3 bytes: neighbour region, link byte A, link byte B (0 / 1 closed, 2 open) |
| +0x30 / +0x3C | cell list pointer and count; u16 entries x \| z << 7 |
| +0x48 | kind (8 = unused; 3 / 4 and 5 handled specially by the AI) |
| +0x4C, +0x24C, +0x54C | u16[128] route tables by target region (0xFFFF = no route) |
| +0xA50 | state 0 / 1 / 2, set by trigger action 1080 |
| +0xA51 | mounts allowed |

Region_BuildRoutes 0x1B1BC0 rebuilds the all-pairs route tables at every battle load, one region at a time (Dijkstra-style, closest unsettled region first). Region_Route 0x227DC0 and Region_NextHop 0x11B3A0 read them.

Area grid: battle data +0xF1020, 128 x 128 cells of 8 bytes, cell index x x 128 + z. Byte +0 is the region (Area_FromPos 0x2299D0 maps a point to it), +2 / +3 are reset to 0x80, +4..+6 come from the file, +7 is the base byte (0x18 = none). Region_BuildCellLists 0x2207F0 builds the per-region cell lists from a pool of 19,660 u16 entries at battle data +0x162534 with no capacity check. A full 128 x 128 map with every cell in a region needs 32,768 entries and overwrites the area-group lists and the per-unit-type list at battle data +0x16BF50.

The battle data block puts these back to back: regions +0x9E020, grid +0xF1020, 24 u16 at +0x111020, 24 base records of 0x160 at +0x111050, 80 x 0x30 at +0x113150, 5 area groups of 0x20 at +0x114050.

## Collision

Stage collision has two layers: a stage collision hash that answers "what is near this point", and a shape library that tests rays and shapes against each other.

### Stage collision hash and unit movement

The stage collision grid hashes 2000-unit cells into 0x2000 buckets on up to 7 layers; a layer bit mask selects which layers a query walks, and a query stamp skips buckets already visited. CollGrid_QueryLayers 0x4AF910 and SpatialHash_QueryPoint 0x4BFF30 walk it. Ray, segment and box tests, body sweeps, slides and contacts sit next to them (0x4B0000..0x4C0000).

Unit_SweepMove 0x1F590 moves a unit against map collision. With a radius it runs one test; otherwise it cuts the move into steps of at most 100 units (at most 20 steps), each tested with radius max(step + 5, body radius). Moves that start or end at an invalid point, or have NaN length, are refused. Mounted and carried units refuse a move that drops more than 150 units below the ground probe or water height. Unit_StepCollide 0x29610 is the per-unit vfunc slot 11 that sweeps from the previous position and saves the last safe point at +0x260. MapColl_GroundSweep 0x1F230 tests against the ground map with a sphere or, for non-round bodies, a box / capsule.

Nav_TestPoint 0x1CF550 validates a point on a 100-unit cell bitmap (0xA0 bytes per row, 1280 cells, two planes), optionally with a downward ray from y = 20,000 through the object grid; result kind 0 is ground, 2 is water.

Unit_FallRecover 0x1BE40 runs only on map 0x5B. A unit below 4,260 units, or more than 1,000 below a water surface, takes a kind-5 hit for 33.3 % of max life. It is then put back on its last safe point or the nearest valid area cell.

### COLK file

Stage_Load 0x4C5D10 loads the COLK file itself: file id 0x3112 + m for m below 0x46, 0x5301 + m for 0x46..0x59, 0x30FC + m for 0x5A..0x5F, nothing for m of 0x60 or more. It allocates a heap block of the file size, copies the whole file to stage models (0xBC82B8) +0xB8 and stores the u32 at file +8 as the entry count at +0xC0, with no cap. An empty file goes to 0x4D2F00, which clears both; 0x4D2F00 and 0x4C6000 free the block. The only reader is map-object init 0x4D31B0: it takes the entry index from the s16 at object template +0x1D6, uses it only when 0 <= index < count, reads the entry offset from file +0x10 + index x 4 and keeps the entry pointer at object +0x170. The usable entries are therefore 0..32767. The largest stock count is 400 (map 62).

Header 'COLK0000', u32 count, u32 header size (the first entry's offset: 0x10 + 4 x count, rounded up to 16), then count u32 offsets from +0x10, relative to the file start (an empty entry has offset = next). Each entry: u32 vertex count, index count, plane count, unknown count, then offsets to a bbox (two float4), vertices (float4, w = 1), u16 indices and planes (float4 nx, ny, nz, d). A box hull has 8 vertices, 14 indices and 10 planes.

Entry fields, checked on all 9,161 stock entries:

| Offset | Field | Reader |
|---|---|---|
| +0x00 | vertex count | none found (matches the data) |
| +0x04 | index count | collision queries |
| +0x08 | plane count | none found (matches the data) |
| +0x0C | index count padded to 8 | none found |
| +0x10 | offset to the box (two float4) | none found |
| +0x14 | offset to the vertices (float4) | collision queries |
| +0x18 | offset to the u16 triangle strip | collision queries |
| +0x1C | offset to the planes, one (nx, ny, nz, d) per non-degenerate triangle | collision queries |

The strip skips triangles with two equal indices and flips winding on odd positions; all 172,413 stock planes match their triangles. The queries are 0x4B61C0 (down-ray, floors), 0x4B67D0 (ceilings), 0x4B7020, 0x4B7430 (wall sweep, faces with |ny| <= 0.002 only), 0x4B79E0 and 0x4B7E80. Maps 48, 49 and 56..59 have 1-byte entries, and maps 70..89 have none.

Objects link to it through the BO2O part record: +0x1D6 is both the COLK entry index and the index into the CO model list (archive 0x30C5 + m holds five model lists HI / MI / LO / CO / RI, loaded by 0x4D2C80 -> 0x4D2FC0 into stage models +0x78..+0x98). 0x4D31B0 sets object +0x170 = COLK entry and +0x168 = CO entry. Other part fields: +0x1D0 HI model, +0x1D8 object id, +0x1DC break flag, +0x1DE property row.

In movement (0x1FA20 -> 0x1EC10 -> 0x4BF210 / 0x4BF420 -> 0x4AFEE0), property row byte 4 (object +0x208) picks the shape: 0 none, 1 box (0x4B1ED0), 2 COLK mesh (0x4B7430, or 0x4B82A0 when +0x205 is set), 3 a mesh variant. Row byte 10 (object +0x20E) filters which movers collide, by the mover class from unit vf 0x338 (1 player on foot, 2 / 5 mount without / with a player, 4 non-player human with +0x148 bit 25, 6 / 7 siege weapon without / with a player): 0 all, 1 classes 1 / 5 / 7, 2 classes 2 / 5, 4 class 4, 6 classes 6 / 7 (0x4B024F..0x4B0304).

### Physics shapes

Shape type order: 0 box, 1 sphere, 2 cylinder, 3 capsule, 4 triangle, 5 convex hull, 6 BVH triangle mesh, 7 heightfield. Each shape method has an 8-entry table indexed by type (0xB8E2E0, 0xB8E360, 0xB8E3A0, 0xB8E3E0, 0xB8E420, 0xB8E460, 0xB8E4A0, 0xB8E4E0); the geometry sits at shape +0x70. Ray casts go through a 10-entry table at RVA 0xB8E510, one hit per cast. Pair queries go through 34-entry tables indexed by shape type: closest point 0xA3CBE0, contact 0xA3CDB0, penetration 0xA3CAD0, overlap 0xA3C9C0.

The narrow phase uses SAT (separating-axis tests: 15 axes box-box, 13 box-triangle, 11 triangle-triangle), GJK adaptors and MPR (Minkowski portal refinement) steps capped at 128 iterations. Everything is per pair and uses stack buffers; nothing scales with unit count. Contact limits:

| Buffer | Size | When full |
|---|---|---|
| shape-vs-mesh candidate list | 64 | the 65th overwrites the last |
| manifold | 4 points | fixed |
| mesh-vs-mesh triangles | 18 | fixed |
| heightfield candidate triangles | 18 (3 x 3 cells x 2) | clamped |

### BVH meshes

Every BVH walker copies a node's children into an 8-slot stack array using the child count at node +0x20, read from the collision file without a check. The walkers are PhysBvh_RayWalk 0x66A260 and the pair / distance walkers 0x689EC0, 0x688F50, 0x687520, 0x6878B0, 0x68A220, 0x68A340 and 0x68A460. A node with more than 8 children overwrites the stack cookie and the return address.

Contact feature keys (0x676AF0) pack a mesh vertex id into 14 bits and a triangle index into 21 bits. A mesh with 16,384 vertices or more gives colliding keys. Hull and mesh contact builders also trust vertex ids and octant bucket lists from the shape data.

### Object grid

Map objects go into the object grid at the smallest level that holds their bounding box. ObjGrid_InsertObject 0x4C1830 handles radii up to 128,000 units; a larger radius reaches level 6 and writes into the head of cell (0, 0). ObjGrid_InsertModelObject 0x4C0D70 handles up to 256,000; larger reaches level 7 and corrupts the second grid's head.

## Terrain and height map

Terrain is a KFTK resource inside the terrain pack (file 0x3031 + m), checked at 0x658870. Kftk_ReadEntryTable 0x65A2B0 divides by the header byte at terrain +0x8E, so 0 divides by zero at load. Kftk_ReadNodes 0x659DE0 does not check node sizes or child indices, and the quadtree walk trusts leaf indices. Kftk_ReadRecords18 0x65A1E0 copies material records (0x18 bytes, +0xB8) raw; the loader checks only the shader nibble at +0x8F.

The material layer count (material +4) is not bounded anywhere on the load path. Its first reader, BlendTerrainOld_BindMaterial 0x4DD750, writes into a 3-entry slot table: layers 3 and 4 overwrite shader fields at +0x1E8 / +0x1F0 / +0x1F8 and layer 5 writes outside the object. The draw side binds at most 3 extra layer textures.

Terrain_LodScale 0x659B90 returns terrain +0x80 / (tan(fov / 2) x 2 x height). Its three callers pass height 10,000 (11,000 on map 0x14).

The height map is an _MHK file (magic "_MHK", version "0100"). Heightfield_Load 0x661B00 requires file size == (w + 1) x (h + 1) x 4 + 0x20, computed as a 32-bit product, so dimensions near 0xFFFF can pass the check and read past the samples. Heightfield_HeightAt 0x663080 gives the ground height to object placement, AI and point effects; PhysGrid_SurfaceAt 0x6638A0 backs the general ground probe. Cell lookups clamp to the grid and gather a 4 x 4 neighbourhood. The stage's ground is this height map, not a triangle mesh: 0x4D7010 loads pack entry 0x3031 + m (0x301B + m and 0x5379 + m for the other map ranges) into holder [0xBC82C8] +0x60 through 0x658870 / 0x658940 (KFTK), and KFTK header int 7 goes to +0xD8 through the function pointer 0xBC1100 (0x4DE990 -> 0x661B00). Each of the (W + 1)(H + 1) u32 samples gives height = (v >> 8) x (max - min) x 2^-24 + min (0x664A90), and its low byte picks the cell's diagonal; each 500-unit cell is two planar triangles, interpolated by 0x6638A0 -> 0x6613E0 / 0x664C80 / 0x6635B0. Ground_Height 0x1FF70 takes the higher of the height map (x and z in 0..128000, 0xAE0878) and map-object tops (0x4AF280, gated by 0x4D0800). Live, a unit at (10332, 20014) stood at y 3450.0, as the map gives.

Other height sources: Terrain_SampleHeightAt 0x4D7AF0 (camera code), Map_GroundHeightAt 0x133C00 (AI), Stage_WaterHeightAt 0x4CF610, and WaterGrid_Lookup 0x4C1A20 (32 x 32 cells of 4000 units, polygons per cell).

## Grass

The grass field comes from file 12411 (0x307B + m), built by Field12411_Build 0x4D0280. The kind count at file +0x44 indexes a 256-byte stack array without a check. Grid bytes at or above the kind count read uninitialised ids.

- GrassField_AddKind 0x5796F0 holds 32 kinds. When full it returns 0, which is also kind 31's id, so a 33rd kind merges into kind 31 and id-0 cells are never drawn.
- GrassPatch_GenerateCpu 0x578250 and GrassPatch_GenerateGpu 0x578AD0 index a 32-entry stack seed array and a patch int[32] by item count per kind. More than 32 items per kind overruns the stack; more than 75 overflows the 0x130-byte patch object.
- GrassField_Update 0x579C70 uses the cell type byte as 31 - type without a check; a type above 31 gives a wild pointer.

Grass sway reads the shared wind constant block (g_vWindCurrentDir).

## Sky and environment

The sky renderer (0x5702E0..0x573E20) draws an atmosphere plane, two cloud planes, a star field and cloud particles; all its allocations are checked and its counts fixed. The sky dome mesh loader checks read lengths. ShadowCascade_SetView 0x56CD60 has no cascade count bound; more than 4 cascades overwrite the object's tail fields.

Stage lights: StageLight_Create 0x4CE2A0 allocates a 0x11D0-byte block with two light records of 0x8A0. StageLight_SetFromRecord 0x4CD4A0 writes a record into the per-view light block. StageLight_Init 0x4CD980 creates five wind objects in a 1 MB arena: two gust generators, one wave and two per-view sway objects. The draw step pushes them into the grass and tree shader wind constants each frame. Some event scenes have hard-coded lighting (Env_ApplyToRenderer 0x4CB080); new event ids get the default.

Cloth takes its wind from the gameplay wind object at world +0x60. The five StageLight wind objects drive only the grass and tree sway. Each frame 0x9BC60 (from the world update 0x997C0) copies that object's vector (+0x10) to world +0x18 object +0x141CE0 while it is active (0x8C7D0, byte +0x34, LCG gusts) and calls ClothSet_SetWind 0x57C520 for every unit's cloth set (unit +0x248); 0xC12B0 does the same at set-up. Only 0x8C740 sets the object, called only from 0x2D8940 (from 0x2D6C50 <- 0x2B7850, one request type of the 0x2B8CD0 queue): the direction comes from a unit's facing (+0x1084) and the strength from a per-character byte (unit data +0x4FE3D, values 0..2). Stage wind gimmicks do not call 0x8C740.

Wind: wind gimmicks register in a 10-slot table at world +0x68 (all share id 0, so a second is skipped and stopping one frees all). Wind_Push 0x3DF00 pushes units, and the camera reads it too. Each slot is 0x20 bytes and byte +0x16 is the in-use flag: Wind_Push skips free slots (cmp at 0x3DF70), CGimmickWind vf27 claims a slot by writing 0x101 to word +0x15 (0x4A9654) and 0x3DE70 clears all ten. Stage_IsWindStage 0xD0A0 is true for maps 0x32..0x37, where units drift with the wind.

## Area hazards and the danger level

AreaHazard_Tick 0x1C8AD0 drains life from units inside hazard areas. It builds three unit lists, one per side, each a {pointer, capacity, count, owned} record at rsp+0xA0 + side x 0x18. Each list's buffer is 0x168 bytes (180 two-byte entries): a slice of the frame scratch at battle data +0x161018 + side x 0x168 (0x1C8B25, 0x1C8D31), or a heap block of 0x168 bytes when there is no scratch (0x1C8CFB, 0x1C8D10). The capacity 0xB4 is set at 0x1C8D22. The fill loop walks unit ids below 0xB4 (bound at 0x1C8DC0) and pushes only while count differs from capacity (0x1C8D9A), so it never overflows; the consumer 0x1C8DF7..0x1C9035 walks each side's count. The scratch block is 0x1000 bytes and other code shares it. Units past the first 180 of a side get no hazard pass. A unit cap raised to N needs 2 x N bytes per side list, more than the shared scratch holds for N = 1000 (6,000 bytes). A region whose +0xA50 state is 2 changes how it handles that region.

Damage from map hazards uses a stage hazard table of 32 entries at world +0x10 object +0x4FBF8 (type 0xC doubles the damage).

The area level grid (0xC500 bytes at RVA 0xBC2CE0) holds a value and a level byte 1..100 per 1000-unit cell of a 128 x 128 grid. KOs raise it (AreaGrid_Raise 0x1A4880), AreaGrid_Update 0x1A4070 diffuses it one 8 x 8 tile per frame and raises every cell about every 20 seconds, and AreaGrid_LevelAt 0x1A4750 feeds AI levels and drop rolls. It starts at level 1 outside Gauntlet. The area grid object is a zeroed 0x3590-byte block at 0xBC2CD0 (allocated by 0x224070).

AreaGrid_Raise multiplies each KO raise by (1 + (b21 + 1) x 0.05) x (1 - (b20 + 1) x 0.025) (constants at 0xAB9D00 and 0xADF650). b20 and b21 are CharBonus_Value 0x265480 for bonus kinds 0x20 and 0x21 of the tactic in group[0] of the first unit group (Gauntlet block at game data +0x3692B8): (value - 1) x (tactic level + 1) / 10 for a matching (kind, value) pair at tactic +0x9A, else -1. Each point of kind 0x21 adds 5 % to every KO raise and each point of 0x20 removes 2.5 %. Outside Gauntlet (mode bit 32 clear) both are -1, so both factors are 1.

+0x351C is a 30-second Gauntlet surge timer, run by 0x1A86B0. When +0x3510 bit 9 is set and the timer is below 1, once a minute (mode +0x34 seconds) it rolls rand % 100 against the chance at +0x3520. A hit sets the timer to 1800 frames and plays message 0x38 / 4999 (kind 5); a miss adds 10 to the chance. The timer then counts down by the frame step, and while it runs AreaGrid_LevelAt 0x1A4750 reads 20 levels higher and 0x185E30 uses 2 instead of 7. While +0x3514 is above 0, AreaGrid_Update raises a cell by 500 instead of 100. +0x3514 is read at 0x1A4417 and 0x1DE56F, cleared at 0x1AC409 (point-event code 0x1AC2D0, with +0x3518) and restored from a suspend save at 0x3050BB; no code was found that sets it.

## Minimap

Minimap_Load 0x154CD0 returns at once for m above 0x62 and for 0x5A..0x5F. DLC maps use their own files when owned, else map 0's. It creates a 512 x 512 render target and a widget block of 5 x 0x50.

Minimap_LoadTable 0x155110 reads file 0x3273 + m, six XLS sheets with per-column type checks (4 = s32, 5 = u16, 7 = float):

| Sheet | Rows | Destination |
|---|---|---|
| 0 | 1 row of 16 cells | count A at +0x20, count B at +0x50, ten values and flags |
| 1 | A + 1 rows x 4 | +0x5C, stride 0x10 |
| 2, 3 | A + 1 rows x 8 u16 | +0x1AC and +0x2FC |
| 4 | B rows: s32 id + 4 values | +0x44C, stride 0x14 |
| 5 | up to 80 rows x 3 | +0x58C |

The counts are stored without a clamp. More than 20 tiles or more than 16 markers overflow the stack and the root heap in the drawing routines 0x16C770 / 0x16CC50; the layout also allows 20 stacked groups and 16 legend icons. The unit dots loop over 0xB4 slots and draw only slots below 0x90 and types below 0x89E.

## Placements and gimmicks

Stage_BuildObjects 0x4C9700 clears the object grid, spawns each gimmick placement (list stage +0x54868, count +0x54880, 0x90-byte records) through Gimmick_Spawn 0x4A5F40, and inserts each map object (list stage +0x54860, count +0x5487C, 800-byte records) into the object grid. Gimmick_Create 0x4A6640 picks the class from the template's s16 type at +0x36 (gates, siege gates, breakables, treasure, ladders, drawbridge, damage, bullet points, wind, land mines, fire columns, rotators, ships and others; types -1 and 0x1C..0x20 build nothing).

Stage_PlaceObjects 0x4C7250 refuses object indices from 0x960 (2400) up. In normal battles it snaps objects to the terrain and writes nav-cell bytes at ground map +0x20 at index w x (z / 500 - 1) + x / 500 - 1 without a bound, so a placement with x or z below 500, negative, or past the grid writes out of bounds.

Gimmick pools: 356 gimmicks, 256 placement keys, 80 gate slots, 64 ladders, 8 action sequences, 16 ships; at most 10 tower and 10 ladder gimmicks for the AI. A ship placement (type 0x22) needs at least 10 linked objects (stock uses 11), and a SenkaiBridge (type 0x2D) needs 5. Suspend saves keep a fixed number of slots per gimmick kind, so extra gimmicks of a kind are not saved. The break-debris system has 16 groups and 256 bodies of 0x2D0, with at most 32 fragments per broken object.

Stage model groups (MDLK) are limited to 5: the model-group loader at 0x4D2FC0 writes 5-slot arrays at stage models +0xA0 and +0x78. It also caps the model entries of all 5 groups together at 1280 (0x500), in a pool of 0x10-byte slots at stage models +0x68 built by 0x4D2AE0. A group that would reach 1280 gets 0 entries and the loader returns 0.

Movement walls: a 500-unit cell map in archive 11892 + m. The route network that troops follow is archive 5904 + m, queried by 0x117460.

The part kind sits at map object +0x20C. The map-object builder 0x4D31B0 copies the object's 16-byte property row to +0x204..+0x213, and the kind is byte 8 of that row (first set in 0x4D3600). One property table is shared by all maps and is byte-identical in all 70 stock BO2O files; only rows 52, 53, 54, 83, 85 and 100 (kind 4) and row 84 (kind 5) have a non-zero byte 8. Kind 0 parts never reach the check (0x4B14C0 needs +0x20C != 0). The hit check 0x201D0 (rcx = attacking unit) has a rule per kind:

| Kind | Who can break it | Code | Stock use |
|---|---|---|---|
| 1, 2 | any attacker | 0x201E0..0x201E6 | none |
| 3 | army mask test | 0x201EC..0x2021B | none |
| 4 | a player unit (attacker +0x148 & 3) | 0x2021C..0x2022E | every common breakable: 2,144 part instances (boxes and barricades of break types 5 and 7, keys 700-706 boxes that spawn an item, 195 drums, ladders, 126 treasures, map 46 poles and switches, map 40 keys 600-604) |
| 5 | a siege weapon (attacker +0x1D8 = 11..18 or 28..30) whose operator at +0x3A0 is a player | 0x20238..0x2026C | map 23 key 600, map 46 key 500 |
| 6 | never | | 14 instances on maps 3, 18, 38, 40 and 46 |
| 7 | unit type 0xC (ram) | | SiegeGate, map 7 keys 300 / 301 |
| 8 | unit type 0xB or 0x10 (catapults) | | SiegeGateL, map 14 key 400, map 35 key 400 |
| other | never | | |

Gates (998 placements) are kind 0 on every part, so attacks never reach them. The data holds no names; "box" and "barricade" are the visual reading. So in stock, anything breakable breaks to any player's hit, on foot or mounted, and never to an AI hit.

Unit +0x1D8 is the unit type. The spawns 0x39D60 / 0x3AF60 / 0x3B820 set it through 0x3C3B0 from unit-data field 3 (+0xA): 0x96 gives 9, 0x97 gives 8, 0x98 gives 10, anything else 6.

| Type | Unit |
|---|---|
| 1 | engineer / thrower |
| 4 | cavalry / Orochi soldier |
| 5 | phantom soldier |
| 6 | officers and soldiers |
| 8, 9, 10 | wolf, tiger, panda |
| 0xB | catapult (CActCatapult) |
| 0xC | ram (CActShousha) |
| 0xD | arbalest (CActRendo) |
| 0xE | ballista (CActDohou) |
| 0xF | juggernaut / pyrocannon (CActTigerTank) |
| 0x10 | catapult 2 (CActTousekisha) |
| 0x11 | siege tower (CActSeiran) |
| 0x12 | no writer found |
| 0x13 | horse |
| 0x14, 0x15 | elephant |
| 0x16 | falcon |
| 0x1C | cannon (CActOodutsu) |
| 0x1D | Yashio'ori |
| 0x1E | Killing Stone |

0x85F10 links an operator and a siege weapon ([human +0x398] = weapon, [weapon +0x3A0] = human); 0x3AE90 links a mount and its rider ([mount +0x3A0] = rider, [rider +0x390] = mount). The attacker passed to 0x201D0 is the unit that owns the active attack node (0xD2AF0, then 0xD4FF0), with no rider / mount swap, so a player's own swing passes kind 4. During a mounted attack the rider owns the swing: the node init 0xC12B0 sets node +0x280 = unit (0xC1718) and unit +0x10 = node (0xC17B4), no writer swaps rider and mount, and boarding 0xC2240 gives the mount its own node and attaches the rider model to a mount bone (0x1C180). CActUpdateActionAttack vf1 0x72C80 runs on the human, and its riding branch (flag bit 17) issues vf 0x260 on the rider (0x11C / 0x11E; musou through 0x7D480). Mount attacks are actions on the mount's own node (horse 0xE0 at 0x6E2D0 / 0x6EDC0, elephant 0x80 at 0x6E4C0 / 0x6EF00; pad bits copied rider to mount at 0x69E90). The only setter of +0x148 bits 0 / 1 is 0x39960 (0x399AA, from 0x39D60, 0x3AF60 and 0xACD00), no mount path sets them, and 0xD4FF0 rejects any node owner without them (0xD509F / 0xD50A8) before calling 0x201D0. So a mounted player's weapon hits break kind 4 parts, kind 5 never breaks for a mounted player (a mount is not a siege weapon), and a mount's own attacks break nothing. Statically, the elephant rider pose 0x1BE looked to have no weapon hit of its own (live results below correct this): attack records exist only for actions 0x80..0x17F (0xD960), 0xD2AF0 arms hits only in that range and clears +0x57C bit 6 for 0x1BE, the rider update 0x831E0 treats 0x1BE like horse idle (turning only), and elephant bullets carry owner 0xB4 + slot, so 0xA8850 passes attacker 0 and 0x201D0 rejects kinds 4..8. Bullets are not fully ruled out. A bullet's owner is at bullet +0x14C (writers 0xA99B0, 0xA2850, 0xA2140, and the reassignment at 0xA6818 in 0xA4E40; 0x23AC30 / 0x27D0E0 / 0x27F880 also write a +0x14C, not yet known to be bullets), and 0xA8850 uses the owner as attacker only when its id is below 0xB4 (0xA8C3D). Ruled out for the rider: 0x96C80 (owner 0xB4 + rand), the frame-event attack branch (0xD2CB8 passes only actions 0x80..0x17F, so 0xD6000 / 0xD73E0 / 0xD8360 / 0xDAAF0 / 0xA3020 / 0xD4FF0 never run for 0x1BE) and 0xA42C0 (only advances or deletes bullets). Paths with no action test, still open: the queued shots in 0x12420 (called at 0xD38B2; bits 2 / 6 / 12, bullets 0x140A / 0x140B / 0x163B; queuer not found), CReceivedAttack 0xC8640 (bullet 0x22D owned by a victim with status 0xD), the reflect at 0xA6814 (bullet data +0x64 bit 29 with skill 0x3F, or status 0x5B), 0x92EC0 -> vtable +0x240 = Unit_FireBullet 0x2AFE0, and the CActUpdateActionAttack vf1 0x72C80 chains (0x77420 excludes only 0x21-0x24 and 0x1BA-0x1BD; 0x7AF70; 0x736B0 -> 0x7EC50 -> 0x96E10, bullets 0x150E-0x1511; 0x76160 / 0x76FE0). Pose 0x1BE is the elephant ride pose: Unit_SetAction 0x2C3E0 stores any request for 0x25 (mounted) as 0x1BE when rider +0x390 is non-zero and the mount's kind +0x4EC is 9 or 13; on other mounts the pose stays 0x25. Mount creation 0x3C220 writes +0x4EC and the unit type (9 -> 0x14, 13 -> 0x15, 14 -> 0x16), and every 0x1BE writer makes the same kind test: mount-up 0x3AE90, rider reset 0x3C640, idle pick 0x3D9E0, 0x9E300 through 0x2CFA0, re-seat 0x9ED70 and battle start 0xAAC60; CActUpdateElephantAction vf1 0x6E4C0 and ElephantActionNormal vf1 0x706C0 request 0x1BE again when the elephant enters 0x1C7 / 0x1C8 and the rider's action-table dword has bit 17. A player's mount comes from 0xAAC60: kind 14 when player +0x4B4 bit 4 is set, otherwise the byte [[0xBC4D48] +0x124431 + p x 0x14]; a player spawns on the equipped mount item (index 3, item 31, gives 9; index 2, item 30, gives 13). AI units are mounted only at spawn: the getter 0x1D0FB0 (mount kind or -1) is called only by spawn 0x1D1290 and respawn 0x1D20B0, which pass kinds 0..9 / 13 / 14 to 0x3A5D0(kind, unit, 1) and so to mount-up 0x3AE90, for a squad leader whose area flag (BD +0x9EA71 + g x 0xA60) is set and whose unit kind's descriptor (0x243660; 37 rows of 0x180 at 0xC7A8B0, loaded by 0x243710 from LINKDATA entry 0x29) has +8 set, which is true only for unit kinds 1, 7 and 10. The unit kind is word 1 of the placement squad pair (0x1B8A20 -> 0x1D9600, record +0x2C at 0x1D991D), and every stock placement of the elephant officers 41 / 59 uses kind 0, 4, 8, 17 or 24, so no AI elephant rider exists in stock (officer f19 alone does not mount). No other non-zero writer of +0x390 / +0x3A0 mounts an AI unit after spawn (button mount 0x85940 / 0x882F0 is players only; the rest are player swap 0x35AB0, restore 0x2D25A0 / 0xAAC60, clone copies 0x17000 / 0x1F070 and the event cast 0x2CC750). Deep water: 0x814B0 is vtable slot +0x18 of four action vtables (HumanActionNormal 0xAB93E8, ActionNormal 0xAB9498, ElephantActionNormal 0xAB9880, HorseActionNormal 0xAB9930), so the swim actions are shared: 0x1C7 enters deep water from the ground (0x814B0 / 0x855A0), 0x1C8 from the air (0x85740), 0x1C9 is swim idle, 0x1CA..0x1CD swim moves (0x87A40) and 0x1CE returns to 0x1C9 with no input; 0x1AD replaces 0x1C7 / 0x1C8 when life is below 1. No input starts them (the input handler is Normal vf5 0x707B0). Unit +0x29C is the water level and +0x290 the ground, both written by 0x29DF0: the level is -10000 unless the stage flag +0x54878 bit 1 is set, the cell has layer-grid bit 3 (0x4D0800, entry 0x2EBE + m) and the ground is below the level, which comes from the layout's water boxes (GTSO header +0x26 = 1: box 0 at [stage +0x54870] +0x74; 2: the box holding the position, 0x4C1A20). 0x814B0 takes 0x1C7 when the water is at least 150.0 deep (0xADFE24), y is more than 150 below the surface, the vertical speed is 0 or less and 0x1D310 returns false; between 150 below and the surface the unit wades (vf+0x98, floor +0x224 = water - 150). Map 22 (scenario 46; pack 12359, GTSO 11914, layer 11988, layout 12137) has water at 3410 with 1,433 reachable open cells at least 150 deep, and many maps have deep open water; on maps 3, 5, 18, 28, 31, 40, 45, 68, 69 and 90-93 it is only in walled cells. Live on map 22 at the deep cell (25250, 28750), the water level read 3410 and the ground 2838.7, and player 1's mount went from action 5 to 455 (0x1C7), then cycled 457 / 458 / 462 with its y bottoming at 3260 (water - 150). That mount was not an elephant (player 1 stayed in 0x25 and 37 / 38 / 168-170), so a second take set player 1's equipped mount index [GD +0x424A3] from 1 to 3 in memory only (0x23E880 maps 3 to kind 9, CActElephant, vtable 0xAB88B0, the same kind officers 41 / 59 have through f19), with no save. With player 1 in 0x1BE on the elephant (section 173, mount +0x3A0 = player 1), all 46 hit records at the hit resolver (0xC86CD) had player 1 in 0x1BE as attacker and none the elephant, while all 32 bullets (Bullet_Create 0xA1510, bullet 171) belonged to the elephant (section 173, action 0x80) and player 1 created none (0x2E570 never ran). So the rider is the attacker of the mounted melee hits and the elephant fires the bullets; on foot, player 1's bullets (ids 80, 54, 121 and 0x140A, the queued-shot bit-2 bullet) came through the fire-by-id wrapper 0xA1510 (return 0xA1F9A). Still open: map-object decks over water and the order of the y and ground updates in one frame.

The table naming each stage's breakable objects is indexed by map, not scenario.

Map event points (file 0x38B6 + m, read for m below 0x30 or 0x3C..0x43): rows of 0x11 bytes, +0x02 / +0x04 x / z in units of 100, eight link bytes, +0x0F timer seconds, +0x10 point kind (0xFF skipped). The heap block holds at most 50 rows.

Scenario area table: ScnAreaTable_Load 0x197410 reads 125 rows of 0x2B bytes from archive id 45 (or 21519 + s for scenarios 70..89) and fills the rest with 0xFF.

## Rebuilding and new stages

Every stage file a map loads now has a parser and a rebuilder that recompute all counts, offsets and padding. Each round-trips byte for byte on all 76 stock maps (0..0x45 and 0x5A..0x5F; maps 48, 49 and 56-59 have no stage files). A second pass named most of what was raw:

- KFTK (terrain): header +0x3C / +0x40 are the vertex and index buffer byte sizes, not offsets, and the file is read strictly in sequence. The vertex declaration, draw groups, sub-batches and tree nodes (centre, half-size, group, level, child flag) are named; each node's five neighbour links are read and discarded.
- GTSO: cell bytes 0-2 and 5-7 and the trailer are never read. +0x26 is water (2 = height from the water grid), +0x30 the post-processing mode, +0x48 / +0x4A ambient stage effects and +0x10 a sky flag; +0x20 / +0x22 set flag bits nothing tests.
- BO2O section 4 holds the water surface objects (MDLK group RI).
- COLK: the unread count is the index count rounded up to 8, so a rebuilder derives it.
- The gimmick link records are an XL table of ship routes, read by the ship gimmick.
- Nav pack 5974 + m: items 0 / 1 are two 512 x 512 one-bit maps for AI path search, item 2 the starting side for 100 AI points, item 3 ten rectangles and items 4 / 5 nav planes.
- File 6601 + m belongs to the sound manager: ground and ambient sound grids, 256 point emitters and 306 line emitters.
- Minimap sheets 0-3 hold the zoom levels, scales and per-level image rectangles.

A third pass closed the rest that static reading can reach:

- KFTK draw group (0x6577E0 / 0x657D60): +0 first sub-batch, +4 count, +6 / +8 / +0xA cut points, +0xC material index, +0xE layer count, +0xF flags. Sub-batch: +0 shader id, +2 bit 6 primitive type, +0x10 / +0x14 index range.
- GTSO +0x40, when non-zero, makes 0x291050 pick three random living officers near the camera and spawn stage effect 0x670 at bone 0x71 (likely the head).
- Link-table byte 3 is unused (all 8 readers touch bytes 0-2 only); 6601 point-emitter bytes +5..+7 are padding and line-emitter +9 is unread.

Both were settled live on 29 Nov. The terrain binder is embedded at +0x15A0 of CShaderDecorator<CBlendMapTerrainShader_Old> (vtable 0xADC9B8); the slots that read the material records are +0x20, +0x30 and +0x38 (0x4DDEA0, 0x4DD750, 0x4DD630). Grass vectors 1 and 2 are read every frame by 0x50B8A0, vector 3 by 0xE77F0, and vector 4 is never read, so a stage can leave it at any value.

Corrections to the loader picture:

- The sky is chosen by BO2O header +0x10 (an index below 0x30), not by the map id, so a new map can use any stock sky.
- The map header part table is shifted by one: part 1 is the region links, part 2 the area grid and part 3 the bases. The base loop reads 72 bytes from a 60-byte part, so bases 20-23 come from part 4.
- The height map lives inside the terrain item. The nav pack is 5974 + m, read by 0x1514E0, 0x1521A0 and 0x10D4B0.
- A map with one lighting set reads the wrong table in modes 0x130-0x134 and 0x145-0x147, so a new map should ship two sets.

New map ids: about 20 loaders refuse 0x60 and up. The map header and background-image loaders have no guard and read unrelated files, and the effect mask and about 25 hard-coded map-id checks give a new id nothing or row 0 (the table at 0xA63860 is one row of UI rectangles and needs nothing). The select menus never filter on map id: scenario row column 0 goes straight to the battle, so any scenario row that names a new map id selects it, with no map image at id 99 and up and the Edit comment window closing early above 0x62. That is read from the code; one launch would confirm it. The cheapest route is the DLC block 0x46..0x59: its loader bases exist and its files are empty, and only the DLC ownership check 0x2739F0 / 0x273F90 gates it. Ids of 0x60 and up need one id-to-file table at the archive lookup plus redirects at each guard.

## Hard limits

| Limit | Value | Where | Past it |
|---|---|---|---|
| Map size | 0..128,000 on x and z | every grid | outside the map, queries fail |
| Map ids | < 0x60 (stock / DLC / extra blocks) | per-map loaders | rejected; header loader reads a wrong file |
| Minimap / stage effect pack ids | <= 0x62 | 0x154CD0 and the stage pack loader | no minimap / effects |
| Sky pack index (BO2O +0x10) | < 0x30 | 0x4B8470 | no sky pack |
| Regions | 128, 8 links each | battle data +0x9E020 | region byte must be < 0x80 |
| Bases | 24 | battle data +0x111050 | fixed |
| Region-cell memberships | 19,660 | battle data +0x162534 | overwrites area groups and the unit-type list |
| BVH node children | <= 8 | PhysBvh walkers 0x66A260 and others | stack overwrite |
| Collision mesh vertices | < 16,384 | feature keys 0x676AF0 | colliding contact keys |
| Terrain material layers | <= 3 | 0x4DD750 | shader fields and heap overwritten |
| Terrain header +0x8E | non-zero | 0x65A2B0 | divide by zero at load |
| _MHK dimensions | sane, (w+1)(h+1)x4+0x20 fits 32 bits | 0x661B00 | reads past samples |
| Grass kinds | <= 32 | 0x5796F0 | kinds merge, cells vanish |
| Grass items per kind | <= 32 | 0x578250 / 0x578AD0 | stack overrun |
| Grass cell type | <= 31 | 0x579C70 | wild pointer |
| Stage model groups | <= 5 | 0x4D2FC0 | slot arrays overwritten |
| Stage model (MDLK) entries | 1280 across all 5 groups | 0x4D2FC0 | the group gets 0 entries, load fails |
| COLK entries | no cap; usable 0..32767 (s16 index) | Stage_Load 0x4C5D10, 0x4D31B0 | entries past 32767 cannot be named |
| GTSO grid | 256 x 256 cells of 500 units | 0x4CDEB0 and readers | cells clamp to 0..255; a short file is read past its end |
| Object placements | x, z >= 500, inside the grid; index < 2400 | 0x4C7250 | out-of-bounds nav write |
| Object radius | <= 128,000 (objects), 256,000 (model objects) | 0x4C1830 / 0x4C0D70 | grid head corrupted |
| Minimap tiles / markers | <= 20 / <= 16 | 0x155110 | stack and heap overflow |
| Event points | <= 50 rows | 0x1AA560 | heap write |
| Area hazard lists | 180 per side, 3 sides, 0x168 bytes each | 0x1C8AD0 (cap 0x1C8D22) | no life drain past 180 |
| Gimmicks | 356 / 256 keys / 80 gates / 64 ladders / 8 sequences / 16 ships | gimmick manager | dropped |
| Shadow cascades | <= 4 | 0x56CD60 | object tail overwritten |
| Wind gimmicks | 10 | world +0x68 | dropped |

## Unknown / unproven

- **Settled:** region +0xA4C is a map-area id 0-4 (0xFF = none) used by script actions 330 / 340 / 350; the area owner sits at BD +0x114054 + area x 0x20. Area grid bytes: +0 / +1 region ids, +4 / +5 exit masks, +6 cell class.
- **Settled:** minimap file 0x3273 + m (global 0xBC9E40). Sheet 0 (one row): c0 tile count A, c1 minimap scale / 100, c2 info-map scale / 100, c3 / c4 minimap origin x / z, c7 / c8 info-map origin, c12 apply-scale flag, c13 the sheet 4 row count, c14 a second minimap layer with two render targets (0x1BCEF0, 0x16D0E0); c5, c6, c9, c10, c11 and c15 have no reader. Sheet 1 has A + 1 rows (row 0 the base image): c0-1 minimap tile position (0x16C770 / 0x16CE00), c2-3 info-map position (0x162EE0 / 0x163350). Sheets 2 / 3 are sprite rectangles for the minimap and the info map, read by 0x1FCEF0 (texture index, u, v, w, h, texture w, h; column 1 has no reader). Sheet 4 (16 object rows) is read by 0x155F00 / 0x1560E0 and sheet 5 (80 markers) by 0x155D70.
- **Settled:** area grid +0x3514 is never set in stock. It read 0 in every 0.1 s sample over three Gauntlet battles and has no static setter; the write-watch hits were the freed grid memory being reused by zlib (inflate_fast 0x740AE0) and pool memsets. The neighbouring +0x3510 is set by 0x224800 at Gauntlet battle setup (OR 0x3FF when the stage record carries the hub-entry flags): stage event trigger bits.
- **Settled:** the world +0x60 wind object is set by a player musou, not by the stage. The path is 0x8C740 <- 0x2D8940 <- 0x2D6C50 <- 0x2B7850 <- ring 0x2B8CD0 <- 0x2B7B00 (musou presentation manager 0xBC8080), and only request type 0 (Musou_Begin 0x7F160) reaches it. It needs a P1 / P2 unit (+0x148 bit 0 / 1), [0xBC80A8 +0x42F8 + char x 8] = 0, a character below 0x88 or in 0xE6..0xEE, and the per-character byte below. The vector is the facing minus 120 degrees, with y = 100. No stage or map test is on the path, and Stage_IsWindStage is not involved. Live: character 30 (byte value 1) doing a musou set the object to (-1500.0, 100, 2598.1), length 3000, with +0x34 = 1; it faded to 0 in about 1.5 s and +0x34 returned to 0. So the wind is per character, not every player musou: for character 230 (mapped by -0x5E into the 0x88 entry) the trace hit 0x2B7B00, 0x2D6C50 and 0x2D8940 but 0x8C740 was not called and the object did not change. 0x2D8940 exits for slots above 1 and request types 3..5, and writes the wind only when the character's byte [[world +0x10] +0x4FE3D + mapped x 0x50] is 0 (strength 500), 1 (3000) or 2 (strength 0, which zeroes the object); any other value jumps to 0x2D8B13. In Free Mode scenario 347 the byte is 1 for 14 characters (10, 20, 22, 27, 29, 30, 44, 47, 49, 50, 57, 58, 59, 62), 2 for 49, 3 for characters 11 and 36, and 0xFF for every index from 65 to 144, which includes the band 0x88..0x90 that characters 0xE6..0xEE map to; no character has 0. Character 230 holds 0xFF, which is why its musou wrote no wind. The 0xFF rows are loaded data: the table is 145 rows of 0x50 at +0x4FDF8 of the static object 0xC07650 (stored by the world constructor 0x981C0), the wind byte is row +0x45 (read at 0x2D8AB2), and the loader 0x580E0 (from 0x2E1F30) copies entry 10103 into it (archive 000, 11,600 bytes); only 0x4C85A otherwise zeroes it. In stock rows 0..64, +0x44 takes values 0, 1, 2 and 3 in 37, 5, 10 and 13 rows respectively. The wind byte at +0x45 takes values 1, 2 and 3 in 14, 49 and 2 rows. Both columns hold 0xFF throughout rows 65..144. A port that wants wind sets its row's +0x45 to 0 or 1.
