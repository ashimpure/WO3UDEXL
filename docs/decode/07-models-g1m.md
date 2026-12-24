# Models (G1M): loading, skeleton, geometry, skinning and limits

This file covers how the engine reads a G1M model, where each part ends up in memory, how skinned meshes get their bone matrices, and every known limit that crashes or corrupts a model. Reference version: WO3U PC (Steam, 11 December 2026 capture). Addresses are RVAs (offsets from the start of the loaded exe), read from the unpacked image.

Porting steps (skeleton layout, costume slots, splitting pieces, cloth shaders) are in [CHARACTER_PORTING.md](../../CHARACTER_PORTING.md). This file describes the engine side those steps depend on.

## How a model gets loaded

Character and unit models go through the unit model manager (`CUnitModelDataSetMgr`, vf1 at 0xAEEA0). Model ids 0-313 and 395-2569 load into the manager's own slot array (0x90 bytes per slot). Ids 314-394 and 2570 (0xA0A) up go to a separate list of 50 slots at manager +0x28 that uses a small shared allocator (vf1 compares at 0xAEEC9 and 0xAEED9: id >= 0x13A and (id - 0x18B) > 0x87E unsigned). When either list is full the code writes through a NULL slot (0xAEF25 for the extra list, 0xAEF6C for the main list) and the game crashes. Both paths call Model_LoadG1M (0xAE790), which calls G1M_ParseChunks (0x4F6A30) under the loader lock. Weapon models use the same loader through `CWeaponModelDataSetMgr` (set up at 0xAF080) with smaller pools.

A second route loads model groups. Hub_LoadModelGroup (0x57190) keeps a reference-counted cache of 10 groups at hub +0x6D040. Each slot is 0x120 bytes: refs at +0, group id at +4 (above 9 means free), up to 32 model pointers from +8, the count at +0x108 and a fail flag at +0x118. A miss loads archive entry 8190 + group as a pack (count, size table, aligned items) and parses each item with G1M_ParseChunks. A parse failure releases the models parsed so far and marks the slot -1.

### The parse arena

G1M_ParseChunks sizes one heap arena from the G1MF chunk's summary totals (G1MF_ComputeArenaSize, 0x4FC9F0). The chunk readers then write into that arena from both ends: a heap cursor that grows up and a tail cursor that grows down. Nothing checks that the two cursors stay apart. If the G1MF totals undercount what the other chunks hold, the readers run past the arena. For example, the NUNO3 reader takes 8 more bytes per group when the group's header field [7] is 0, and the G1MF total has to include them. Any tool that edits a G1M has to recompute G1MF.

For unit models the arena lives in a per-slot CPU heap of 0x19000 bytes. Submeshes, materials, palettes and the skeleton all come out of it. More pieces or more joints use more of it. How close stock costumes come to the edge is not measured.

### Version gate

The loader accepts G1M version values 0x30303333 to 0x30303338 only. The cloth and soft-body chunk readers have their own sub-version checks (see [08-cloth-physics.md](08-cloth-physics.md)).

## Chunks and where they go

G1M_ParseChunks dispatches each chunk to a reader. The reader stores its result on the model object:

| Chunk | Reader (RVA) | Model field | Notes |
|---|---|---|---|
| G1MF | 0x4FC9F0 | (arena size) | Summary totals that size the parse arena |
| G1MS | 0x4FA7A0 | skeleton table | Joints, bone-id table, joint groups, bind pose |
| G1MG | 0x4F8EC0 | +0x40, +0x48, +0x50, +0x58, +0x68, +0x70, +0x78, +0x80, +0x88 | Geometry sub-sections, see below |
| COLL | 0x4F85B0 | +0x90 | Collision shapes; used by NUNO4 cloth |
| NUNO1 | 0x4F82D0 | +0xA0 | Sheet cloth |
| NUNO2 | 0x4FA120 | +0x98 | Bone-chain cloth |
| NUNV | 0x4FBEF0 | +0xB0 | Sheet cloth |
| NUNS | 0x4FA970 | +0xD0 | Sheet cloth with angle limits |
| HAIR | 0x4F95F0 | +0xD8 | Hair strands |
| SOFT | 0x4FAE90 | +0xE8 | Soft body |
| NUNO3 | 0x4F7E80 | +0xF0 | Cloth, shares a solver with NUNO5 |
| NUNO4 | 0x4F9C50 | +0xF8 | Elastic rod / cloth |
| NUNO5 | 0x4F7580 | +0x108 | Cloth, shares a solver with NUNO3 |

The COLL reader returns 0 on a short read, so a truncated COLL chunk is accepted and leaves +0x90 NULL.

## G1MS: the skeleton chunk

The G1MS reader (0x4FA7A0) reads the chunk into a memory header:

| Memory offset | File offset (chunk body) | Meaning |
|---|---|---|
| (stream) | +0 | u32 offset to the joint data |
| +0 | +4 | u32 flags |
| +4 | +8 | u16 joint count (jc) |
| +6 | +0xA | u16 bone-id table length (ji) |
| +8 | +0xC | u16 joint-group (layer) count (nl) |
| +0xA | (computed) | main joint count, see below |
| +0xC | after the header | ji shorts of bone-id table, then nl shorts of layer list |

After the reader fills the header it overwrites +0xA with the main joint count:

- first = ((flags >> 1) & 0x7FFF) + 1
- main = jc - the sum of (layer[i] + 1) for i from first to nl - 1

With flags 0 or 1 (every stock skeleton surveyed), first is 1, so main = layer[0] + 1: the joints of the main skeleton without any physics chains. The bind pose array in the file is jc records of 0x30 bytes (position, rotation, scale, 16 bytes each), one per joint including chain joints.

The layer list is the joint-group list: layer 0 is the main skeleton's joint count minus 1, then one entry per physics chain (chain length minus 1). An empty list makes the character invisible or freezes the game at battle start.

The bone-id table maps a global bone id to a local joint index. A lookup checks id < ji, reads the short at table +2 x id, and skips the bone when the result is -1. Code that needs a bone the model lacks gets index -1; Skeleton_BuildBindMatrix (0x4F5270) then reads bones[-1] and walks a garbage parent. Every cloth solver looks bones up through the same path (slot 4 of the skeleton object, 0x4F4ED0), and none of them checks the result. Every bone id that a cloth chunk, a motion or an effect names has to exist in the model's bone-id table.

The G1MS reader keeps the chunks it has seen in an 8-entry list on the stack and does not bound it. A model with 9 or more G1MS chunks overwrites the stack and the game fast-fails when the reader returns.

Stock data: a walk of the four numbered archive indexes found 31,908 G1M containers across 1,975 file IDs, including 28,995 embedded models in 92 entries of archive 002. Each container had one G1MS chunk, version 0032. Counting each occurrence, 31,174 had flags 0 and 734 had flags 1. In every case the sum of layer lengths plus one per layer matched jc. Across this sample, the largest jc is 174, in entries 8104 and 24177 (all main joints, one layer). The next largest are 172 (entry 8044), 166 (22310) and 160 (8045). The largest observed skeleton stays 18 joints under the pose scratch of 192 bone records ([09-animation.md](09-animation.md)). Entry 8044 has 114 main joints and 58 chain joints in nine additional layers. The 174-joint models have only one layer. The largest bone-id table is 302 entries (entry 10130, 2 joints).

## G1MG: geometry

G1M_ParseGeometrySections (0x4F8EC0) reads count sub-sections. Each starts with an 8-byte header; the reader takes the type from its first u16, subtracts 1, refuses anything above 8 and jumps through the 9-entry table at 0x4F95C8. Each case returns a bool, and false fails the load.

| Type | What the reader does | Stored at |
|---|---|---|
| 1 | count, then count x 0x40-byte records (0x4F8F82) | model +0x70 |
| 2 | count, then a 0x10 header and 12-byte entries per item; kept as 0xC8-byte records (0x4F8FF3) | model +0x80 |
| 3 | 0x4FA370, 0x20-byte records | model +0x78 |
| 4 | G1MG_ReadVertexBuffers (0x4FC320) | model +0x50 |
| 5 | attribute lists: 4-byte buffer indices plus 8-byte elements (0x4F912D) | model +0x58, input layouts |
| 6 | the bone-palette table; each palette starts with a u32 entry count (0x4F9265) | model +0x68 |
| 7 | (0x4F9332) | model +0x48 |
| 8 | the submesh table, 0x24-byte headers plus data; submesh +8 is the palette index (0x4F947C) | model +0x88 |
| 9 | G1MG_ReadMeshGroups (0x4FB6D0), the LOD container | model +0x40 |

Helpers: G1MG_ReadMeshGroups (0x4FB6D0), G1MG_ReadVertexBuffers (0x4FC320), G1M_ComputeMeshPaletteOffsets (0x4FC690) and InputLayout_FindOrCreate (0x540A80).

### Attributes (sub-section 0x10005)

Each attribute list gives an element count n, then n elements of 8 bytes. The parser copies n x 8 bytes into a 256-byte stack buffer before InputLayout_FindOrCreate refuses n > 32 (code at 0x4F91E7 to 0x4F9219). So n above 32 overruns the stack first. Keep every attribute list at 32 elements or fewer.

Two tighter limits sit downstream. The vertex declaration builder at 0xE5FC0 handles at most 16 attributes. Shader_CommitStreamLayout (0x50C640) and ShaderSet_SetStreamSelectors (0x51EC00) copy stream pairs into fixed stack arrays without a bound, so a mesh may use at most 8 vertex streams.

### Vertex buffers and mesh groups

G1MG_ReadVertexBuffers does not bound the shared-buffer index a mesh names. A bad index writes a reference count at a wild address and writes past an offset table on the stack. G1MG_ReadMeshGroups does not bound the skeleton index of a mesh group; a group id of 2 or more overwrites the holder object and the arena.

### Submeshes, mesh groups and LOD levels

Model +0x40 holds the LOD container, read by G1M_ComputeMeshPaletteOffsets and DynMesh_AllocVerts:

| Object | Offset | Field |
|---|---|---|
| Container | +4 | LOD set count |
| Container | +8 | Linked (shadow) set count |
| Container | +0x10 / +0x18 | LOD set array / linked set array |
| LOD set | +0 | Skeleton header pointer (its u16 at +4 is jc) |
| LOD set | +0x10 | Low nibble: skinning mode; bit 31 from file +4 |
| LOD set | +0x14 / +0x18 | Group counts for the two render buckets (lists A and B) |
| LOD set | +0x1C | Palette total (see Per-frame matrix space) |
| LOD set | +0x20 / +0x24 | Lowest palette joint / span |
| LOD set | +0x28 / +0x2C | Lowest high-bit (0x80000000) entry / span. +0x20 to +0x2C are filled only for versions 0x30303431 and below |
| LOD set | +0x30 | Group array |
| Group | +0 | Shader name hash |
| Group | +4 | Shader index (resolved by 0x501110) |
| Group | +6 | Type (type 3 is skipped) |
| Group | +9 | Link |
| Group | +0xA | Part id, tested by the part hide mask (0x57BA40) |
| Group | +0xC | Palette offset |
| Group | +0xC | Matrix offset |
| Group | +0x10 / +0x14 | Submesh count / submesh index list |

G1M_ComputeMeshPaletteOffsets runs at load. For each LOD level and each group it walks the group's submeshes, reads each submesh's bone palette (submesh +8 points into the palette table at model +0x68; the palette's first u32 is its entry count) and adds the palette sizes up into the group's matrix offset at group +0xC, with the running total at +0x1C. A second loop handles the linked shadow levels (container +0x18, count +8). Each shadow group copies +0xC from the main level's group whose number is in the shadow group's byte +9. That byte is the high byte of the LOD record field: a shadow level stores index << 8.

Two crashes come out of this:

- An empty group (0 submesh indices) crashes ShaderLib_ResolveModelShaders (0x501110), which walks the same lists; the fault shows at 0x501150, reading 0x40.
- Dropping a main group without renumbering the shadow links makes the last shadow link read past the group list. The fault shows at 0x4FC920, reading -1.

G1M_ComputeMeshPaletteOffsets does not bound the submesh index, the palette index or byte +9. Its loop is gated on a sub-version below 0x30303432.

One more LOD rule: if the LOD entry does not match the final number of joints the model uses, the model sinks into the floor.

## Vertex and index pools

Unit and weapon models upload their GPU buffers through a callback object, `CActCreateModelDataCallBack` (vtable at RVA 0xAB7F68, 0x38 bytes). Each slot of the unit model manager gets fixed pools from 0xAE8E0. The slot count follows a kind passed in r8d: 16 for kind 0, 8 for kind 1, 20 for kinds 2 and 3, 16 otherwise; UnitTexSet_Init (0xCF380) gets the same kind. 0x4C9D0 picks the kind: 1 when a system-config flag is set (SysCfg_Get() +0x18 -> +0xC bit 4), else 2 in Duel (Mode byte +7 bit 0), else 3 in Gauntlet (Mode bit 32), else 0. Kind 1 also lowers the model heap from 0x9600000 to 0x5000000 bytes (0x4CA3D..0x4CA47).

| Pool | Unit model slot | Weapon slot |
|---|---|---|
| Vertex pool 0 | 0x100000 bytes (1 MiB) | 0x64000 bytes |
| Vertex pool 1 | 0x10 bytes | |
| Index pool | 0x20000 bytes (128 KiB) | 0x10000 bytes |
| CPU heap (parse arena) | 0x19000 bytes | |

Callback layout:

| Offset | Field |
|---|---|
| +8 | vertex pool 0 |
| +0x10 | vertex pool 1 |
| +0x18 | index pool |
| +0x20 / +0x24 | vertex 0 cursor / capacity (bytes) |
| +0x28 / +0x2C | vertex 1 cursor / capacity (bytes) |
| +0x30 / +0x34 | index cursor (indices) / capacity (bytes) |

When a slot is taken, the manager points the callback at that slot's pools, zeroes the cursors and sets the capacities. The vertex append (vf1, 0xAE520) and index append (vf2, 0xAE610) place each buffer at the cursor and never compare against the capacity.

- A vertex buffer that runs past 1 MiB gets a box outside the pool. Direct3D drops it, so that piece goes missing without an error.
- Further past the end, the next map returns NULL and the copy into it crashes (memcpy at 0x74551E, writing address 0).
- The index pool behaves the same past 0x20000 bytes (unit) or 0x10000 bytes (weapon).

The pool size in bytes sets the limit. With 68-byte vertices, 14,979 vertices fill 1 MiB, which is where a test model stopped loading (14,979 vertices and 1,048,916 bytes loaded with its last 340 bytes lost; 15,064 vertices crashed). Indices are 16-bit, so one vertex buffer can address at most 65,535 vertices.

The base class `ktgl::ICreateModelDataCallBack` (vf1 0x4FC1B0, vf2 0x4F9AE0) creates one GPU buffer per model buffer with no size limit. Only the pooled subclass has the fixed budget.

## Model pool and resource tables

Besides the vertex pools, the engine caps how many models and related resources it holds at once. When a table is full the request is dropped or the unit waits:

| Table | Capacity | Behaviour when full |
|---|---|---|
| Unit model manager slots | 16; 20 in Duel and Gauntlet; 8 in camp frames | write through a NULL slot, crash (0xAEF6C) |
| Extra model list (ids 314-394, 2570 up) | 50 | write through a NULL slot, crash (0xAEF25) |
| Model group cache | 10 groups x 32 models | |
| Model references | 192 | dropped |
| Weapon models (resource table) | 96 | dropped |
| Distinct weapon models / texture sets per hub | 128 each | load returns 0 |
| Unit texture sets | 256 | dropped |
| Weapon texture sets | 96 | dropped |
| Spawn model and texture caches | 122 entries each | unit waits to spawn |

Spawn_ResourcesReady (0x5BAC0) decides whether a unit can spawn this frame. It needs the model already in the 122-entry cache at world +0x6C8A0 (ids below 0xA0A) or a free 0x90 slot, the texture set in the cache at +0x6CC70 (ids below 0x1808) or a free 0x70 slot in both texture pools, room in the motion slot tables, and room for weapon slots. When any of these is full the unit waits instead of spawning.

Model_CacheBonePoints (0xB4460) reads a bone count byte per piece id from hub +0x49B54 and fills a 16-slot array on the model (+0x2D0 / +0x3D0). A piece or weapon row with a count above 16 writes past the model on the heap.

### Officer resource sets

Every officer on the field gets its model, costume, motion pack and weapon through an entry in the world's resource-set ring (see [02-archives-and-files.md](02-archives-and-files.md)): entry i at S + 0x5491C + i x 0x1D0, count S + 0x54904, where S = [world] + 0x10 and world = [0xBC2BA8], or [0xBC2BA0] when that is 0.

0x9E950 picks the request builder by its 7th argument (0x9EA15): above 4 it calls PlayableModelReq_Add 0x4F830, 4 or below 0x50130. Both AI callers pass -1: the preload 0x1C9BC0 (officer-slot loop, call at 0x1CA050 with the type from unit record +0x30, r8 = record +0x18 and a costume of 0xB or below in r9) and unit-record creation 0x1D9600 (call at 0x1D98DA; -1 except Gauntlet slot 2). So every AI officer requests its set through 0x4F830.

0x4F830 fills a 0x1D0-byte request, whose fields the entry keeps:

| Offset | Field | Value for an AI officer |
|---|---|---|
| +0x1B0 | model | unit row +0xA (0x4F967) |
| +0x1B4 | costume | row +0x2C through 0x1A5C0 (below 0x19), at 0x4FA27 |
| +0x1B8 | weapon row the set loader preloads | row +0x2A, clamped (0x4FA5A..0x4FA8E), then replaced from a per-model table (+0x244 + model x 4) when the model is 0x95 or below (0x4FAEE..0x4FB33). Player slots take the slot's equipped weapon instead (0x4F9CA) |
| +0x1BC | moveset | row +0xC (0x4F97D) |
| +0x1C0 | weapon row | 0x1A440: row +0x2A, up to 0x578 (0x4FC09 / 0x4FDD4) |
| +0x1C4 | voice set | row +8 |

In Gauntlet (mode bit 32) only types 0x7C2..0x7CD are filtered (0x4F878). Flag bit 9 is cleared for NPC sets (0x4FB3E) and set for players (0x4FA00 / 0x4FD0F). The Duel test is at 0x4FDF0. The key (0x4FF0F..0x4FF87) is the bit-9 flag + model x 2 + costume x 0x1E4 + weapon x 0x3128 + moveset x 0x10D03E8. The insert (0x4FF8D..0x50108) looks for the key at S + 0x54920 + i x 0x1D0 and makes a new entry when none matches, then adds (type, word) to the entry's unit list (+0x10, count +0x1A0, at most 0x32). Officers with equal keys share one entry. In stock data every entry has +0x1B8 == +0x1C0.

The per-set loader 0x51B00 works from the entry fields only: model and costume from +0x1B0 / +0x1B4 (0x55A60 / 0x55DC0), the motion pack from +0x1BC through 0x54DC0(set, m, 0), which fills motion slot m + 0xFF, and the weapon through 0x5B410(S, +0x1B8, -1). Player sets call 0x5B410(S, +0x1B8, +0x1B0). Entry +0 holds the flags: bit 0 ready, bits 3 / 4 / 5 model / motion / weapon loaded (0x39 when all are in).

Entry +0xC is a streaming priority. 0x59D50 rewrites it for every entry on each pass: outside Duel it is the value 0x59610 computes from the units in the entry's list; 6 is set only on the Duel path. The scheduler 0x588B0 loads entries with (flags & 3) == 0 and a priority above 4 or a distance under its threshold, and its second loop evicts a loaded entry with a priority below 5 that is farther than a second threshold. A non-Duel AI entry at 3 is normal. In stock battles a distant AI officer swaps between its own model and the stand-in a few times per battle as its entry is evicted and reloaded, and its weapon models leave the loaded list while the stand-in is up.

CreateUnitActor 0x39D60 builds a stand-in on every branch when the set is not loaded (0x39F47 false; actor +0x32C bit 8): players at 0x39F97, kinds below 5 at 0x3A00B, AI officers through 0x38C50 at 0x3A018 and 0x3CA50 at 0x3A020. With the set loaded, the AI officer branch (0x3A018..0x3A323) takes the model from row +0xA and the costume from 0x1A5C0 (0x39270 at 0x3A284), the moveset from row +0xC (0x39310 at 0x3A29F, which adds 0xFF at 0x3933C to reach the same motion slot; the player path passes 1 and skips the add), and the weapon from 0x1A350 (row +0x2A, clamped to 0x578) followed by 0x39460 at 0x3A30F. Stats come from 0x38C50 (row +0x1A / +0x1E / +0x20 / +0x22) and from the spawn's stat routine 0x1CEA00 (row +0x16 / +0xE / +0x12, called at 0x1D186E). An AI officer's weapon is its unit row's +0x2A, and the set loader preloads the row in +0x1B8: if the two differ, the weapon's models are never requested.

### Weapon parts

0x39460(weapon actor, row, type) builds one part per entry of the row's part list (S + 0x15DA4 + row x 0xE: 7 s16, -1 ends). A part holds +0x10 the model entry, +0x40 the resource, +0x48 the part id, +0x108 the owning unit, +0x114 the row, +0x120 the type and +0x124 the slot. +0x40 comes only from the set's loaded-model list [S + 0x678] (count S + 0x670, 0x396E4..0x39733), keyed by the model id 0x8C6B0(S + 0x4A524, part, type). 0x8C6B0 uses a per-type table only for a type below 0xFF that is below 0x88 or in 0xE6..0xEE; for anything else, -1 included, it is the direct index S + 0x4A524 + part x 4 (0x8C713..0x8C722). 0x8C350 (called at 0x39733) binds the part.

The weapon preload 0x5B410(S, row, type) reads the same part list (0x5B43D), loads the pack that 0x5C110(row) names, and registers pack entry 2n as the model of part n and entry 2n + 1 as its textures (the pair loop that ends at 0x5B932, through 0x57540). Loaded weapon models are refcounted in S + 0x6BCD0 (model, ref) and their second ids in S + 0x6C0D0, so a model two officers share is loaded once. Stock examples: row 430 lists parts 0x220 and 0x221 (models 407 and 408), row 462 lists 0x247 (model 446), and row 0 lists part 0 (model 0).

Weapon trails attach through 0x1B310, which hangs the effect node on model entry + 0x1D0 and sets entry +0x57C |= 0x10000. The trail path in 0x3EC70 (call at 0x3F312) checks only part +0x10 != 0, while the other effect-attach sites test the entry, +0x57C bit 0, +0x1E8 and +0x57C bit 1. A part whose model was never loaded keeps an unbound instance (+8, +0x10 and +0x18 all 0; entry +0x1E8 = 0), and the trail's first evaluation faults in the bone-matrix lookup 0xE8510 at 0xE8539 (`[rax+0x40]` with rax = 0). The bone number makes no difference, because the model data is read before the bone. Stock never builds a part without its model.

## Skinning

### Bone matrices

A bone id becomes a matrix through two steps: the model's bone-id table maps it to an index, and the index picks a 0x40-byte world matrix (0x4F4E90 calls 0xE8510). A bone the model lacks maps to slot -1, which is the matrix base minus 0x40. That is by design and only gives a garbage position.

Model_DecomposeBoneMatrices (0x4F2840) turns each bone's world matrix into scale, a rotation quaternion and a translation. Model_ComposeBoneMatrices (0x4F2250) rebuilds the matrices from those values. Model_ApplyBoneOverrides (0x4F3480) walks the skeleton's bone groups and applies per-bone overrides to groups whose type is not 3. All three read the model's bone tables through model +0x40 -> +0x10, +0x68 and +0x88. When a palette entry has bit 31 set it names a bone of the parent model, and these builders read the parent without a NULL check. A model with parent-bone palette entries, drawn without a parent, crashes. Stock data never does this.

### Palettes per draw

The engine draws one palette per submesh, and a model may have many palettes (one stock costume model has 15). The limit is per draw, set by the shader:

- Every skinning vertex shader declares `float4 mL2W[96]` in its first constant buffer: 32 bone matrices of 3 rows. The blend index is the palette slot x 3.
- Shader_SetJointCount (0x50C310) clamps the joint count to the shader record's maxJoints at +0x1500 when skinning is on (flag bit 4 at +0x14C0) and no variant search runs (bit 5 clear). Every stock character shader has maxJoints 32.
- A palette of 33 to 40 bones reads the constants after the matrices (`bSkin`, `bMatIdx`, `mW2S`). A palette of 41 or more reads past the buffer, which returns zero. Both stretch the piece.

So each submesh palette must stay at 32 bones or fewer. A larger piece has to be split into submeshes of up to 32 bones, each with its own palette and its own copies of the vertices it uses.

Under that sits a hard engine ceiling. ModelMesh_BindJointPalette (0x500410 and 0x500670) takes the palette count from the file and never checks it against the 0x6000-byte constant block (512 matrices); Shader_SetMatrix3x4Slot (0xE5E00) writes the slot without a bound. A palette above 512 entries writes past that block.

### Weights

ConstSet_SetSkinWeightCount (0x50CF40) indexes 8-row tables by the submesh's weight count (submesh +0x10). A vertex may carry at most 7 weights; a higher count reads past the tables and sets the wrong shader flags.

### Bone-chain cloth palettes

NUNO2 submeshes draw with the ordinary skinned vertex shader. Their palette entries follow a different convention from rigid pieces. A rigid entry is joint world x inverse bind. A NUNO2 entry k is simulated joint world x M_k, where M_k = inverse(joint bind) x parent bind. NUNO2 vertices are stored in the chain head's frame, and entry 0 (the chain parent) has M = identity.

### Per-frame matrix space

Each posed model takes jc x 0x40 bytes of bone matrices plus, per LOD set, (LOD set +0x1C) x 0x30 bytes of skinning matrices, from one of three per-frame pose buffers (DynMesh_AllocVerts, 0xE6F00). LOD set +0x1C is the sum of the entry counts of every distinct palette the set's groups use, written by G1M_ComputeMeshPaletteOffsets (0x4FC851; linked sets copy it at 0x4FC8EC). The 0x30 doubles to 0x60 when the set's mode nibble (+0x10) is 1 and the model record's byte +0x61 is 1. The buffers are 4 MiB each in the main mode. When a buffer is full the function returns NULL and its callers copy into it anyway. See [09-animation.md](09-animation.md) for the buffer layout.

## LOD

Model_LodKey (0xB48B0) builds a key from min(model +0x578, 0x3FF) shifted left 2, ORed with bit 1 of the LOD byte +0x51D, then walks up the parent chain. ModelList_AddModel (0xB1620) adds a model to the frame's list with its LOD byte +0x51D when the model is loaded (+0x1E0), not culled (+0x58A) and has a mesh (+0x280). Scene_PostLayoutTick (0x99AF0) resets every model's LOD to 0xFF (+0x58C). A crowd LOD pass (0x9AAB0) picks a tier from the number of live models; three byte counters of drawn models wrap past 255 and then pick the wrong tier.

The NUNS cloth solver reads a per-LOD skip mask (+0x14) so it only writes the bones of the active LOD.

## Shaders and materials tied to the model

- A submesh names its shader by string. An unregistered name leaves the shader index at -1. Six callers ignore the failure, and the draw then reads a histogram at index -1 and calls through a table entry at -1. Ported models must use shader names the game registers.
- The shader registry handle keeps the global index in one byte, so the registry holds at most 255 entries (164 in stock).
- A primitive's shader-slot index (+4, s16) plus its base (+0x12) must stay in 0..511. A 512-entry histogram and a 514-entry shader table are indexed without a bound.
- A material parameter array is matched to the shader's parameters by name and written with the material's own count. If it is longer than the count the shader declares, the write runs into the next parameter and finally past the heap block.
- DrawSortList_Flush (0xDE980) writes 0x48-byte records and (mesh, record) pairs to the scene lists with no room check. Many more submeshes on screen than stock can overrun those lists.

## Hard limits

| Limit | Value | Where (RVA) | Past it |
|---|---|---|---|
| G1M version | 0x30303333 to 0x30303338 | 0x4F6A30 | model refused |
| G1MF totals | must cover every chunk | 0x4FC9F0 | arena overrun |
| G1MS chunks per model | 8 | 0x4FA7A0 | stack overwrite, fast-fail |
| Attribute elements per list | 32 | 0x4F91E7 | stack overrun |
| Vertex declaration attributes | 16 | 0xE5FC0 | overrun |
| Vertex streams per mesh | 8 | 0x50C640, 0x51EC00 | stack overrun |
| Weights per vertex | 7 | 0x50CF40 | table over-read, wrong shader |
| Bones per submesh palette | 32 | 0x50C310 | stretched mesh |
| Palette entries (engine) | 512 | 0x500410, 0xE5E00 | write past constant block |
| Vertex pool, unit model | 0x100000 bytes | 0xAE520 | pieces dropped, then crash at 0x74551E |
| Index pool, unit model | 0x20000 bytes | 0xAE610 | overflow |
| Vertex / index pool, weapon | 0x64000 / 0x10000 bytes | 0xAE520, 0xAE610 | overflow |
| Vertices per vertex buffer | 65,535 | 16-bit indices | wrong triangles |
| CPU heap per unit model slot | 0x19000 bytes | 0xAE8E0 | not measured |
| Mesh group | not empty | 0x501110 | crash at 0x501150 |
| Shadow LOD links | renumbered with main groups | 0x4FC690 | crash at 0x4FC920 |
| Mesh-group skeleton index | 0 or 1 | 0x4FB6D0 | heap overwrite |
| Unit model manager slots | 16 / 20 / 8 by kind | 0xAEF6C | NULL write, crash |
| Extra model list (ids 314-394, 2570 up) | 50 | 0xAEF25 | NULL write, crash |
| Bone points per piece | 16 | 0xB4460 | heap overwrite |
| Weapon part model | must be loaded before the part is built | 0x39460; trail attach 0x3F312 | trail faults at 0xE8539 |
| Shader registry | 255 | | handle wraps |
| Shader slot index + base | 0..511 | | heap write, wild call |

## Unknown / unproven

- **Settled:** G1MG type 5 holds the input-layout lists. From the parser (0x4F8EC0) and the mesh draw (0x4FF900):
  - Type 7 (model +0x48) is the index buffers: a count, then per buffer an 8-byte header (12 bytes when the G1M version is above "0040") with count and format, created through factory vf+0x10, data padded to 4, kept as 16-byte records.
  - Type 2 (model +0x80) is the materials: 0xC8-byte records with a u16 texture count, two more u16 fields and up to 16 texture entries of 12 bytes. The draw picks one by mesh +0x18; the bind (0xE5FC0) resets the 16 texture slots and skips the work when the material matches the cached one.
  - Type 1 (model +0x70) is per-mesh render-state records of 0x40 bytes (file: magic, size = 16 + 0x40 x count, count, a dword that is 0x100 in every model, then the records). The draw 0x4FF900 picks a record by submesh +0xC and calls 0x50B7A0 (which can re-select the shader permutation) and 0x50B8A0: +0x00 vec4 x scene colour to constant slot 0 (mask bit 0), +0x10 vec4 x scene colour to slot 1 (bit 4; its w is the mask word read as a float), +0x1C the mask, +0x20 to slot 2 (bit 8), +0x30 to slot 3 (bit 12); bits 1 / 5 pick (1, 0) or (0, 1) for slot 4, bits 8-11 go to slot 6 as an integer, and a clear bit gives the default from 0x783E50 / 0x783E60. Stock (395 costume models, 3,538 records) uses masks 0x111 (3,099), 0x133 (424), 0x1111 (8), 0x11 (3), 0x1133 (3) and 0x33 (1). Still open: the shader constant names.
- **Settled:** CPU heap use per costume. Each model slot's +0x30 is an embedded heap (vtable 0x78C938) of 0x19000 bytes with cap 0x18FF0 and a 0x20-byte block header (init 0xAE8E0 -> 0x568E60). +0x58 is the payload in use, headers not counted (alloc 0x568810 / 0x568460, free 0x568BC0). +0x50 is the high-water mark of +0x58: raised after each alloc (0x5689D0, 0x5687B6), set by vf14 0x568AF0, zeroed only at init, and never reset by acquire 0xAEEA0 or release 0xAEFF0, so it is the peak of every model that has used the slot. Measured live in the Gallery, stock officers use 0x5460 to 0xA2C0 bytes (+0x58). Real use against the cap is +0x58 plus 0x20 per live block.
- **Settled:** the model +0x40 layout. Container +0 is the LOD set count, used as the loop bound by the cloth bone binding (0x57DD1A / 0x57DD5F, 0x57DE23 / 0x57DE5A). LOD set +8 points to the 0x30-byte per-bone records read by the pose code (Skeleton_ApplyChainRotation at 0x4F5270, read at 0x4F52E0, about 20 functions in 0x4ED9C0-0x502790) and the cloth (0x588BB0, 0x58A4D0, 0x5DA8A0). LOD set +0x20..+0x2C (written by 0x4FC690) and group +8 (written by 0x4FB6D0) have no reader in a pointer-chain scan that finds every known reader of the neighbouring group fields, so ports can carry the stock values.
- **Settled:** the 8-slot model manager mode is used by the camp frames (0x416A9C, 0x42DC45, 0x456877).
- **Settled:** model +0x57C bit 28 flips an attached model. FUN 0xB19F0 reads it at 0xB1A35; when set, it queues a kind-9 override on bone 0, a rotation of Euler (pi, 0, 0) built at 0xAE1780 through 0xE86D0, which turns the attachment's root bone 180 degrees about X. Model_AttachToParent sets the bit only for parent model ids 0x41..0x7A, 0x81 and 0x83, so a port that uses its own model id loses the flip.
