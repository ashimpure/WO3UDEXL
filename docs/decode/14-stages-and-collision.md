# Stages and collision

This file covers stage (map) files and how the engine loads them, the map header with its regions and area grid, collision (the stage collision grid, the physics shapes, BVH meshes and queries), terrain and the height map, grass, sky and environment, area hazards, the minimap, and object and gimmick placement. Checked in WO3U PC (Steam, current build). Every address is an RVA (offset from the start of the loaded exe), read from the unpacked image. "m" is the map id; archive ids are LINKIDX ids. Global names (battle data, game data, AI manager) are the same as in file 12.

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

Each per-map file is "base + m" in archive 002 unless noted.

| Base | First id | Format | Loader | Contents |
|---|---|---|---|---|
| 0x2B75 | 11125 | big pack (archive 000) | StageTex_Init 0x4CE760 | stage streaming data and texture pack |
| 0x2E74 | 11892 | GTSO | 0x4CDEB0 | tile grid |
| 0x2EBE | 11966 | raw W x H bytes | 0x4CDEB0 | one attribute byte per GTSO cell |
| 0x2F08 | 12040 | 6 x 0x440 | 0x4CDEB0 | six lighting presets |
| 0x2F53 | 12115 | BO2O | Stage_LoadBO2O 0x4C4460 | placed objects |
| 0x2F9D | 12189 | header + 4-byte rows | Stage_LoadFileTable 0x4AEEC0 | small id table (id, type, x, y) and gimmick links |
| 0x2FE7 | 12263 | GT1G | 0x4D7010 | stage textures |
| 0x3031 | 12337 | pack: KFTK, 3 x GT1G, 3 x _S2G | 0x4D7010 | terrain and its shaders |
| 0x307B | 12411 | params + G1T | 0x4D7010 when the GTSO flag is set | grass field |
| 0x30C5 | 12485 | MDLK0600 + G1M | Stage_LoadModels 0x4D2C80 | stage model groups |
| 0x3112 | 12562 | COLK | see Collision | collision hulls |
| 0x315F | 12639 | 0x50-byte records | MapAnimXforms_Load 0x4D7F30 | map animation transforms |
| 0x31AA | 12714 | AXEF stubs | 0x4D2400 | effect slots |
| 0x31F4 | 12788 | _COK | Stage_LoadCOK 0x4D8520 | area volumes |
| 0x323E | 12862 | G1M + texture pack | Stage_LoadSkyPack 0x4B8470 | sky dome / far backdrop, m < 0x30 only |
| 0x3273 | 12915 | XLS, 6 sheets | Minimap_LoadTable 0x155110 | minimap layout table |
| 0x32B9 / 0x32FF | 12985 / 13055 | texture packs | Minimap_Load 0x154CD0 | two minimap images |
| 0x38B6 | 14518 | XLS rows of 0x11 | ScnPoints_Load 0x1AA560 | map event points |

Common files: 12114 (78-entry table, also the stage common shader file), 11276 (common texture pack), 12912 (opened before every map header).

Id ranges: the file loaders accept m below 0x46 (stock), 0x46..0x59 (DLC block) and 0x5A..0x5F (extra block), each with its own base, and reject 0x60 and up. Map ids 90..95 use their own bases. The map header loader has no such guard. An id of 0x60 or more reads an unrelated file. Minimap_Load maps ids up to 0x62, the stage effect pack loader refuses ids above 0x62, and the sky pack exists only for m < 0x30. A new map id therefore needs every per-map loader served, or reuse of the DLC block 0x46..0x59, whose files are empty in stock archives.

## Map header and regions

MapHeader_Load 0x2269D0 reads file 0x1710 + m (m 50..55: 0x170E + m; 60..69: 0x170A + m; 90..95: 0x16F4 + m; DLC: 0x53D3 + m), a pack of five parts of 640, 3072, 81920, 60 and 24 bytes.

| Part | Reader | Contents |
|---|---|---|
| 0 | Region_LoadFromHeader 0x227AD0 | 128 regions x 5 bytes: kind, centre cell x, centre cell z, +0xA4C byte, "mounts allowed" byte |
| 1 | MapGrid_LoadCells 0x2295C0 | 128 x 128 cells x 5 bytes, z outer / x inner |
| 2 | BaseRecords_LoadFromHeader 0x229140 | 24 bases x 3 bytes (base +8 is the base's region) |
| 3+ | 0x236930 | rest of the layout |

Regions: 128 records of 0xA60 at battle data +0x9E020 (0x80 = none).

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

Header 'COLK0000', u32 count at +8, u32 header size at +0xC, then count u32 offsets from +0x10, measured from the file start (an empty entry has offset = next). Each entry: u32 vertex count, index count, plane count, unknown count, then offsets to a bbox (two float4), vertices (float4, w = 1), u16 indices and planes (float4 nx, ny, nz, d). A box hull has 8 vertices, 14 indices and 10 planes.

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

The height map is an _MHK file (magic "_MHK", version "0100"). Heightfield_Load 0x661B00 requires file size == (w + 1) x (h + 1) x 4 + 0x20, computed as a 32-bit product, so dimensions near 0xFFFF can pass the check and read past the samples. Heightfield_HeightAt 0x663080 gives the ground height to object placement, AI and point effects; PhysGrid_SurfaceAt 0x6638A0 backs the general ground probe. Cell lookups clamp to the grid and gather a 4 x 4 neighbourhood.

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

Wind: wind gimmicks register in a 10-slot table at world +0x68 (all share id 0, so a second is skipped and stopping one frees all). Wind_Push 0x3DF00 pushes units, and the camera reads it too. Stage_IsWindStage 0xD0A0 is true for maps 0x32..0x37, where units drift with the wind.

## Area hazards and the danger level

AreaHazard_Tick 0x1C8AD0 drains life from units inside hazard areas. It scans units and keeps three per-side lists of 180 entries (filled at 0x1C8CFB, 0x1C8D10, 0x1C8D22). Units past 180 per side in an area get no drain. A region whose +0xA50 state is 2 changes how it handles that region.

Damage from map hazards uses a stage hazard table of 32 entries at world +0x10 object +0x4FBF8 (type 0xC doubles the damage).

The area level grid (0xC500 bytes at RVA 0xBC2CE0) holds a value and a level byte 1..100 per 1000-unit cell of a 128 x 128 grid. KOs raise it (AreaGrid_Raise 0x1A4880), AreaGrid_Update 0x1A4070 diffuses it one 8 x 8 tile per frame and raises every cell about every 20 seconds, and AreaGrid_LevelAt 0x1A4750 feeds AI levels and drop rolls. It starts at level 1 outside Gauntlet.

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

Stage model groups (MDLK) are limited to 5: the model-group loader at 0x4D2FC0 writes 5-slot arrays at stage models +0xA0 and +0x78.

Map event points (file 0x38B6 + m, read for m below 0x30 or 0x3C..0x43): rows of 0x11 bytes, +0x02 / +0x04 x / z in units of 100, eight link bytes, +0x0F timer seconds, +0x10 point kind (0xFF skipped). The heap block holds at most 50 rows.

Scenario area table: ScnAreaTable_Load 0x197410 reads 125 rows of 0x2B bytes from archive id 45 (or 21519 + s for scenarios 70..89) and fills the rest with 0xFF.

## Hard limits

| Limit | Value | Where | Past it |
|---|---|---|---|
| Map size | 0..128,000 on x and z | every grid | outside the map, queries fail |
| Map ids | < 0x60 (stock / DLC / extra blocks) | per-map loaders | rejected; header loader reads a wrong file |
| Minimap / stage effect pack ids | <= 0x62 | 0x154CD0 and the stage pack loader | no minimap / effects |
| Sky pack ids | < 0x30 | 0x4B8470 | no sky pack |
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
| Object placements | x, z >= 500, inside the grid; index < 2400 | 0x4C7250 | out-of-bounds nav write |
| Object radius | <= 128,000 (objects), 256,000 (model objects) | 0x4C1830 / 0x4C0D70 | grid head corrupted |
| Minimap tiles / markers | <= 20 / <= 16 | 0x155110 | stack and heap overflow |
| Event points | <= 50 rows | 0x1AA560 | heap write |
| Area hazard lists | 180 per side, 3 sides | 0x1C8AD0 | no life drain past 180 |
| Gimmicks | 356 / 256 keys / 80 gates / 64 ladders / 8 sequences / 16 ships | gimmick manager | dropped |
| Shadow cascades | <= 4 | 0x56CD60 | object tail overwritten |
| Wind gimmicks | 10 | world +0x68 | dropped |

## Settled since first publication

- COLK has no entry cap. Stage_Load 0x4C5D10 loads file 0x3112 + m (DLC block 0x5301, extra block 0x30FC) and takes the entry count from header +8 unchecked; the reader 0x4D31B0 takes signed 16-bit indices. Header: magic, count, header size, offset table from +0x10. The 1280-entry cap at 0x4D2FC0 belongs to MDLK model groups. The largest stock file has 400 entries.
- Scenario column 0 (map id) is an unchecked signed 16-bit value, so a scenario row can name any map id. Ids of 0x60 and up are then refused by the GTSO loader 0x4CDEB0, Stage_Load and the other per-map loaders, and their caller 0x4CEA30 ignores the failure. A new map id therefore needs code that serves it.
- The GTSO loader does not cap the grid size, but every reader clamps cell coordinates to 0..255, so 256 x 256 cells is the effective limit. A cell is 500 units.
- Cloth wind comes only from the per-unit gust at 0x2D8940. The stage wind objects are not read by the cloth code.

## Unknown / unproven

- **Unproven:** the meaning of region bytes +0xA4C and the area grid bytes +1 and +4..+6.
- **Unproven:** the column meanings of the minimap table sheets.
- **Unproven:** the meaning of the area level grid inputs at 0xBC2CD0 +0x3514 / +0x351C and of the two option values that scale AreaGrid_Raise.
