# Cloth and soft-body physics: NUNO1-5, NUNV, NUNS

This file covers the cloth chunks inside a G1M model (NUNO1 to NUNO5, NUNV, NUNS, plus HAIR and SOFT), what the engine builds from each one, how the solvers step, and the limits that hang or crash them. Reference version: WO3U PC (Steam, 11 December 2026 capture). Addresses are RVAs (offsets from the start of the loaded exe), read from the unpacked image.

For what to do when porting a costume with cloth (cloth shader names, keeping Samurai Warriors 4 cloth as it is), see [CHARACTER_PORTING.md](../../CHARACTER_PORTING.md). The G1M loader and the parse arena that every chunk below writes into are in [07-models-g1m.md](07-models-g1m.md).

## How it fits together

1. At load, G1M_ParseChunks (0x4F6A30) hands each cloth chunk to its reader, which stores a group list on the model object.
2. When the model is set up for drawing, ClothSet_CreateFromModel (0x57AF40) walks those lists and builds one simulation object ("sim") per group. The sims sit in a container that the engine calls the cloth set.
3. Each frame the cloth set steps every sim, either on the cloth worker pool (ClothSet_StepAsync, 0x57CD90) or on the calling thread (the sync path, 0x57C840).
4. Each sim writes its result back into the model's pose as bone matrices, one 0x40-byte row per cloth bone. The skinned meshes then draw with those bones.

All chunk readers share one pattern: a u32 chunk size, a u32 group count (0 means the chunk is empty and the model field stays NULL or cleared), then per group a fixed header and arrays sized by counts in that header. Some arrays are placed from the tail cursor of the parse arena downward. Any short read jumps to the reader's failure exit.

### Chunk to sim map

| Chunk | Reader | Model field | Group size in memory | Sim | Sim creator / step |
|---|---|---|---|---|---|
| NUNO1 | 0x4F82D0 | +0xA0 | 0xA0 | sheet cloth, 0x440 bytes | 0x584E90 / 0x586E50 |
| NUNO2 | 0x4FA120 | +0x98 | 0x70 | bone chain | 0x589B70 / 0x58C300 |
| NUNO3 | 0x4F7E80 | +0xF0 | 0x118 | "Nuno35", 0x560 bytes | 0x5AA240 / 0x5BA680 |
| NUNO4 | 0x4F9C50 | +0xF8 | 0xA0 | elastic rod / cloth, 0x3D0 bytes | 0x5C50B0 / 0x5D07A0 |
| NUNO5 | 0x4F7580 | +0x108 | 0x30 per group, 0xB0 per entry | "Nuno35", 0x560 bytes | 0x5A99B0 / 0x5BA680 |
| NUNV | 0x4FBEF0 | +0xB0 | 0x98 | sheet cloth | 0x58E150 / 0x58F2C0 |
| NUNS | 0x4FA970 | +0xD0 | 0x100 | sheet cloth with angle limits | 0x598270 / 0x5993B0 |
| HAIR | 0x4F95F0 | +0xD8 | 0x68 | not traced | |
| SOFT | 0x4FAE90 | +0xE8 | 0x90 | not traced | |

NUNO3 and NUNO5 share one solver. NUNO4 also reads the model's COLL chunk (+0x90) for its collision groups.

In Samurai Warriors 4 data, NUNV sheets load and simulate in WO3U without conversion, since both games run the same cloth system.

## Chunk layouts

Field numbers in square brackets are u32 slots of the in-memory group record (slot n is at byte 4n). Version values are the chunk's own sub-version.

### NUNO1 (sheet cloth)

Header: 100 bytes up to version 0x30303234, 0x74 bytes after it (older versions get [0x17], [0x18..0x19] and [0x1A] cleared). Arrays:

| Count | Element size | Placed | Stored at |
|---|---|---|---|
| [3] | 0x10 | from the tail | [0x20] |
| [3] | 0x18 | heap | [0x22] |
| [4] | 0x30 | from the tail | [0x24] |
| [5] + [6] | 4 | heap | [0x26] |
| [7] | 4 | heap | [0x28] |

The sim keeps the record at sim +0x1A0, and its constructor (0x582350) converts the scalars:

| Record | Meaning | Converted to |
|---|---|---|
| +0x24 | gravity scale | x -980 cm/s2 along world down, sim +0xF0 |
| +0x28 | air drag across the sheet | (+0x28 - +0x2C) x 30, sim +0x184 |
| +0x2C | drag along the sheet | x 30, sim +0x188 |
| +0x30 / +0x34 / +0x38 | spring constant for link lists 1, 2 and 3 | x 4900 (70 squared) |
| +0x3C | stretch limit | (1 + s) x rest length, sim +0x208 |
| +0x40 | collision thickness | sim +0x18C |
| +0x44, u16 +0x48 | substep rate (their product) | sim +0x180 |
| +0x4B | flag for the extra link list | |
| +0x4C / +0x50 | warm-up pair | no reader found |
| +0x54 | wind strength | sim +0x214 |
| +0x58 | wind turbulence | x 0.01 noise, sim +0x218 |
| +0x5C | length projection | sim +0x20C |
| +0x60 | inherited frame motion | |

The force model (0x585490) adds gravity, the two drags, the frame's Euler, centrifugal and Coriolis terms, wind with noise and an optional callback force. When porting, source damping goes into +0x28 / +0x2C in 1/30 s units and a source spring constant (1/s2) into +0x30..+0x38 divided by 4900. NUNV's k1-k3 are 0..1 correction fractions per step, so they need a timestep conversion rather than a copy.

### NUNV (sheet cloth)

Header: 100 bytes for version 0x30303130, 0x74 bytes after (older: [0x1B] = 0). Arrays: [3] x 0x10 from the tail at [0x20], [3] x 0x18 at [0x22], [4] x 0x30 from the tail at [0x24], [5] x 4 at [0x26]. A count of 0 clears model +0xA0 instead of +0xB0.

The NUNV creator copies the record's bytes +0x14 to +0x73 into the sim's parameter block (sim +0x280 to +0x2DF). It takes the substep rate from record +0x4C, the warm-up duration from +0x50 and the warm-up step from +0x54. Record offset = sim offset - 0x26C. Fields named from the solver reads:

| Record | Meaning |
|---|---|
| +0x20 | damping, clamped 0..1, applied as (1 - d) (step 0x58F2C0) |
| +0x24 / +0x28 / +0x2C | stiffness to the parent (k1) and to the neighbours (k2, k3), clamped 0..1 (constraint 0x58CAA0) |
| +0x30 / +0x34 / +0x38 | angle limit 1: lower, upper, strength |
| +0x3C / +0x40 / +0x44 | angle limit 2: lower, upper, strength |
| +0x60 (byte) | constraint mode |
| +0x62 (byte) | constraint iterations |
| +0x64 | inherited frame motion: when 0 < f <= 1 the frame's velocity is scaled by (1 - f) |

When either limit strength is above 0, the solver projects each bone direction into the root frame (sim +0x240..+0x268). It passes each of the two atan2 angles to ClothAngle_Limit (0x58CA10), the same helper used by NUNS. The rest of the block (sim +0x280..+0x288, +0x2B4, +0x2C4..+0x2C8, +0x2D4..+0x2DC) has no NUNV reader; whether it is unused is not proven.

### NUNS (sheet cloth with angle limits)

Groups are zero-filled, then get a 0xC0-byte header. Arrays: [3] x 0x10 from the tail at [0x32], [3] x 0x20 at [0x34], [3] x 4 at [0x36], an optional [5] x 4 at [0x38], [6] x 0x30 at [0x3A], [7] x 0x10, and more (not fully read). A count of 0 clears model +0xA0 instead of +0xD0. The creator copies record +0x30 to +0x8F onward into the sim's parameters.

In memory (reader 0x4FA970, every read length-checked) a group is 0x100 bytes with the 0xC0-byte header at +8. Its counts are N (+0xC), R (+0x10), A (+0x14), B (+0x18), C (+0x1C), D in bytes (+0x20) and E (+0x24). The arrays are N x 0x10 from the tail (+0xC8), N x 0x20 (+0xD0), N x 4 (+0xD8), A x 4 (+0xE0), B x 0x30 (+0xE8), C x 0x10 (+0xF0), D raw bytes from the tail (+0xF8) and E x 8 ranges (+0x100). When E is 0 the reader stores one default range {0, R - 1} (0x4FAC67).

Parameters (creator 0x598270; the sim sits at the header record + 0x230): +0x30 gravity scale (x -980), +0x34 / +0x38 drag across and along the sheet (x 30, sim +0x184 / +0x188), +0x40 / +0x44 / +0x48 stiffness k1 / k2 / k3, +0x4C..+0x54 angle limit 1 and +0x58..+0x60 angle limit 2 (lower, upper, strength; 0x596CD0, then ClothAngle_Limit 0x58CA10), +0x64 collision thickness, +0x68 substeps, +0x6C / +0x70 warm-up, +0x74 wind strength (clamped 0..1), +0x78 turbulence (x 0.01), +0x7C constraint mode, +0x7E iterations and +0x80 inherited frame motion. The solver is the NUNV scheme with the block at a different offset.

### NUNO2 (bone chain)

Header: 0x40 bytes before version 0x30303234, 0x50 bytes before 0x30303238, else 0x5C (older versions clear [0x12..0x15] and copy [9..0xB] into [0x16..0x18]). Arrays: [4] x 0x20 bone records from the tail at [0x1A], [5] x 4 at [0x1C].

Fields the NUNO2 sim reads from the block:

| Offset | Meaning |
|---|---|
| +0 | joint (bone id) the chain hangs from |
| +4 | end-anchor bone id, -1 = free end |
| +8 | node count |
| +0x0C | collider count (list at +0x68) |
| +0x10 | gravity scale (x -980) |
| +0x14 | air drag, x 30 into sim +0x190 |
| +0x18 | collider contact stiffness, x 4900 / (node mass x rest length); a damping term sqrt(k / 4m) is derived from it. When above 0, the collider types in +0x37 are enabled |
| +0x1C..+0x24 | version-dependent, no reader found |
| +0x28 | stretch limit (sim +0x1DC) |
| +0x2C | collision thickness (sim +0x194) |
| +0x40 / +0x44 | wind strength / turbulence (sim +0x224 / +0x228, as NUNO1) |
| +0x30 | float, substep rate factor |
| +0x34 | byte, substep count; rate = byte +0x34 x float +0x30 |
| +0x35 | byte, extra link array when set and nodes > 1 |
| +0x37 | byte, enabled collider types |
| +0x38 | warm-up duration in seconds (sim +0x188; pre-roll loop in 0x58AD60) |
| +0x3C | warm-up step (sim +0x18C) |
| +0x60 | 0x20-byte bone records (values at +0x18 / +0x1C averaged at creation) |

The sim's size is nodes x 0xE0 + 0x230 bytes, plus 0x40 per extra node when +0x35 is set, 0x40 when +4 is not -1, and 0x20 per enabled collider type.

Block +4 pins the end of the chain. The creator (0x589B70) uses it only to add the 0x40 bytes. Each step (0x58C300) calls 0x58A6E0 when sim +0x1C0 is set and +4 differs from sim +0xC4. That routine looks the bone up through the bone-id table, multiplies its world matrix by the 0x40-byte offset matrix kept in the extra bytes (sim +0x1C0) and by sim +0x60, and applies the result to the last node (index node count - 1; nodes at sim +0x1A8, 0xE0 bytes each). With -1 the end hangs free.

### NUNO3

Before version 0x3030323A: a 0xD8-byte header ([9] and [0x38..0x39] cleared). From that version on: a 0x28-byte header plus a size-prefixed parameter block whose 0x10-byte rows are copied into [0xC..0x37], with the block pointer kept at [0x38]. The copy always takes 11 rows (0xB0 bytes), whatever size the block declares (0x4F8041..0x4F80B0). Node arrays follow.

Records are 0x118 bytes in memory (reader 0x4F7E80). Counts: N (+0xC), M (+0x10), K (+0x14), L (+0x1C), Q (+0x20), R (+0x24). Arrays: N x 0x10 from the tail (+0xE8), N x 0x18 (+0xF0), M x 0x30 from the tail (+0xF8), K x 4 (+0x100), L x 8 ranges (+0x108, default {0, N - 1}), Q x 0xC (+0x110) and R x 8 (+0x118, NULL when R is 0).

### NUNO4

Before version 0x30303331 the header is 0x14 bytes and [7..0xB] / [0x1C..0x1D] are cleared; from that version on it is 0x28 bytes. Before 0x3030323A a fixed 0x40-byte parameter block goes to [0xC..]; later versions use a size-prefixed block whose fields are copied into [0xC..0x1B], with the block pointer at [0x1C]. Node and chain arrays follow.

Records are 0xA0 bytes in memory (reader 0x4F9C50). Counts: N (+0xC), M (+0x10), A (+0x14), B (+0x18), C (+0x1C). Arrays: M x 4 chain starts (+0x78), M x 0x24 chain records (+0x80), N x 0x1C per-node records (+0x88), A x 4 COLL group ids (+0x90), B x 8 pins (+0x98) and C variable-length records (+0xA0: 0x10-byte heads from the tail, each with an 8-byte head, the total length as a u16 at +6 and the data pointer at +8).

At creation (Nuno4Sim_Build, 0x5C50B0) the record gives: [0] the root bone, [1] the node count (below 2 refuses the record), +0x30 to +0x67 the parameter block (or a longer block from +0x68, capped at 0x94 bytes), +0x70 the chain start table, +0x80 per-node chain links, +0x88 the COLL group list, +0x90 the pin bone indices. The sim keeps nodes at +0x2F8 (0xE0 bytes each, the same node size as NUNO2), chain starts at +0x300, links at +0x380, pins at +0x368, 0x58-byte constraint records at +0x370 and 0x38-byte records at +0x378.


Sim bytes +0x58, +0x59, +0x5A, +0x5B, +0x64 and +0x98 are turned into sim flag bits 13, 15, 16, 17 and 24 by Nuno4Sim_Build, and +0x99 is read every frame as flag bit 18 by the chain bend pass (0x5BED23). Sim +0x54 and +0x94 have no reader. The cloth ops never reach them: op 0xD / 0xE (emitted by 0xE6690, run by job 0xB2060 -> worker 0x56A3F0 -> interpreter 0x569D20 -> queue 0x56A590 -> consumer 0x569750 -> 0x57CD90) never load set +0x78, and op 0xF (0x57BD80) loads it at 0x57C050 only to reset the sim (0x5CE2C0). The sim pointer's other homes (converter 0x5CA351 / 0x5CA3F5, copies 0x5C54B4 / 0x5C54D7 / 0x5CF978 / 0x5CF99E, heap store 0x57B582, and object +0xA8 at 0x5D3D94, which needs 0x57AF40 argument 7 non-zero while every caller passes 0) show no read in a depth-10 field trace with all virtual calls followed. No stock or built model has a NUNO4 block, so this is static only.

The converter 0x5CA2E0 maps the record into the sim's parameters at +0x20 (with some fields reordered and turned into flags; gravity is p[0] x -480). No stock model or Samurai Warriors 4 costume uses NUNO4. Fields named from the solvers (0x5CA450 soft integration, 0x5CB880 joint chain, capsule collision 0x5BE8C0), as sim offsets:

| Sim | Meaning |
|---|---|
| +0x20..+0x2C | gravity vector |
| +0x34 | velocity kept per step |
| +0x38 | joint stiffness |
| +0x4C | collision grid cells (built by 0x5C8AB0) |
| +0x50 | follow / inertia |
| +0x5C / +0x60 | shape return |
| +0x68 / +0x6C / +0x70 | pin at the root / tip / along the curve |
| +0x74 | off-axis spring |
| +0x78 / +0x7C / +0x80 / +0x84 | turbulence drag, wind flutter, phase and speed (driver 0x5D07A0) |
| +0x88 | angle limit |
| +0x8C | twist |
| +0x90 | spring and torque cap |
| +0x9A | turbulence without wind |
| +0xA0 | substep cap |
| +0xA4 | force-field gain |

No reader was found for +0x30..+0x33, +0x3C..+0x48, +0x54, +0x58..+0x5B, +0x64, +0x94, +0x98 / +0x99, +0x9C or +0xA8..+0xB0.
### NUNO5

Each group reads a 0x24-byte header into record +8, with the entry count at record +0x10 and the entries (0xB0 bytes in memory) at +0x30. Per entry:

1. a 0x30-byte header (for versions below 0x30303333, flag bit 2 of [1] and field [10] are cleared);
2. an optional size-prefixed block when [0xB] is not 0 (first 4 bytes kept);
3. a size-prefixed parameter block (pointer at +0x38);
4. arrays sized by the header counts:

| Count | Element size | Stored at | Note |
|---|---|---|---|
| [0] | 0x2C | +0x40 | nodes |
| [0] | 0x20 | +0x48 | only if [1] bit 0 |
| [0] | 0x18 | +0x50 | only if [1] bit 1 |
| [2] | 4 | +0x58 | |
| [3] | 0xC | +0x60 | |
| [4] | 0x10 | +0x68 | |
| [5] | 0xC | +0x70 | |
| [6] | 8 | +0x78 | |
| [7] | variable, 0x10 each | +0x80 | 8-byte head + length-prefixed data, from the tail |
| [8] | 0x48 | +0x88 | versions below 0x30303333 store 0x24 bytes, rest zero |

### HAIR and SOFT

HAIR: entries of 0x68 bytes; header 0x30 / 0x34 / 0x4C bytes for versions 0x30303130 / 0x30303131 / 0x30303132. Older versions get defaults ([0xE] = 20, [0xF] = 2, [0x10] = [0x14] = -1.0). Arrays: [3] x 0x2C nodes at [0x16], [4] x 4 index list at [0x18], then [5] x 0xC positions at [0x1A].

SOFT: entries of 0x90 bytes; versions 0x30303130 to 0x30303135 accepted. Parameter sets of 0x60 bytes (count [0xD], forced to 1 except in version 0x30303135); nodes [3] x 0x68 bytes at [0x12] (version 0x30303130 stores 0x28 bytes per node and derives the rest).

G1M_ParseChunks parses both: HAIR in its case at 0x4F7310, which reads sub-sections of type 1 with 0x4F95F0 and skips the rest, and SOFT at 0x4F6FDB. The cloth factory (0x57AF40) builds sims from model +0xA0, +0xB0, +0x98, +0xD0, +0xF0, +0x108 and +0xF8, and never loads the HAIR (+0xD8) or SOFT (+0xE8) pointer, so neither gets a sim from it. In stock data 25 models carry HAIR (all with G1MF 0023) and none carries SOFT.

Across 31,908 model occurrences in the four numbered archives, 1,024 have NUNO version 0026. Those chunks have 901 distinct byte sequences. HAIR version 0011 occurs 28,996 times, always as the same empty 16-byte chunk. No stock model has a NUNS, NUNV or SOFT chunk. Inside the NUNO chunks the sub-sections are 0x30001 (NUNO1, 2,085 records including repeats or 2,044 across distinct chunks), 0x30002 (NUNO2, 1,739 including repeats or 1,614 across distinct chunks) and 0x30003 (NUNO3) with 0 records in every model; no 0x30004 (NUNO4) sub-section exists. The NUNS, NUNO3 and NUNO4 element meanings can therefore come only from the code or from Samurai Warriors 4 source data.

## The worker pool and the frame step

The scene's worker set-up (0xBADF0) creates the cloth worker pool: 4 threads at priority 3, each with a 64 KB scratch arena (the size constant is at 0xBB18A), and a ring of 749 jobs. A sender waits when the ring is full. Cloth jobs reach the pool as ops 0xD and 0xE inside the pose command queues (see [09-animation.md](09-animation.md)). The model's own pose writer (0xB4F20, the only caller of 0xE6870 and 0xE6690) writes them for the model's one cloth set (+0x248): per model record, op 0xF with an 8-byte payload when +0x57C bit 17 is set, then op 0xD + op 0xA or op 0xE with payloads. None of these writes checks capacity, so the cloth op count grows with model records (at most 0xD5 per queue), not separately with cloth units.

The cloth driver (0x57CD90) steps every sim whose guard bit for the current layer is clear (sim +0x14 >> layer & 1). Before a sheet sim steps, ClothSim_PreStepPose (0x57EE90) reads the parent joint matrix, stores it and its inverse, and works out the frame acceleration from how far the root moved. It returns whether the sim should step; 0 sends the sim to its reset path.

Each sheet step (NUNO1, NUNV, NUNS) runs under the sim's lock. The first step after a reset runs a shared prologue that sets an in-step flag (bit 8 of +0xC0) and resets the dirty state.

Collision: ClothCollide_AllShapes (0x5D98F0) tests nodes against the bound colliders, with ClothCollide_Capsule (0x580150) for capsules. The NUNO2 and sheet solvers use collider type 0 (sphere), 1 (capsule), 3 (half-space push) and 4 (keep inside a sphere). NUNO4 uses types 2 (box), 5 (capsule), 6 and 8 (flat cylinder) and ignores the others. Collider groups come from the cloth data through ClothSim_BindColliderGroups (0x57EAD0).

Wind: ClothSet_SetWind (0x57C520) writes a per-sim wind vector (sim +0x100), which is combined with a global wind before each step. Its input is the gameplay wind object at world +0x60 (see [14-stages-and-collision.md](14-stages-and-collision.md)). Cloth_PerlinNoise3 (0x5D6F60) adds turbulence for every cloth type, but only while wind is active: NUNO1 needs a wind length above a small threshold and a strength above 0, NUNO3/5 need their turbulence flag. With no wind there is no noise.

## Solver behaviour by type

### NUNO1

A sheet integrator (0x586E50). It computes forces (0x585490: gravity, damping, drag, frame velocity), predicts x* = x + h(v + h a), then projects every link to its exact rest length by solving a tridiagonal system, runs collisions, and sets v = (x* - x) x rate (rate at +0x180). Mode 2 takes this path; mode 1 goes to a second step function. Anchored nodes are skinned from their bones; stiffness can vary with depth along the sheet.

### NUNV

Substeps = floor(rate x dt + 0.5), rate at +0x180. Each substep is a Verlet update with damping clamp(+0x28C, 0, 1), then byte +0x2CE iterations of the length constraint (0x58CAA0) and the collision pass. The constraint pulls each node to its rest length toward its parent (stiffness k1 = +0x290, clamped 0..1) and toward its neighbours (k2 = +0x294, k3 = +0x298). When the record gives no rest length the measured length is used, clamped to a fixed range.

### NUNS

The same scheme as NUNV with its own parameter offsets (k1 +0x270, k2 +0x274, k3 +0x278, iterations byte +0x2AE), plus angle limits. When either limit strength is above 0 the constraint projects each bone direction into the root frame, takes two angles with atan2, limits each with ClothAngle_Limit (0x58CA10: wrap the difference into -pi..pi, clamp it, apply with a strength), and rebuilds the direction. NUNS runs at most one step per frame; leftover time is carried at +0x190 and is never trimmed.

### NUNO2

A force-based bone chain. The step (0x58C300) resets when bit 9 of +0xC0 is set, runs the reset in mode 0 when bit 0 is clear, and otherwise integrates (0x58B680). Forces (0x5DBE40) are bend and restoring forces from each node's frame and its parent, plus a twist term unless twist is turned off. Collisions (0x5DD4E0) push each node out of live colliders and turn the node frame toward the corrected tip. The reset repeats the warm-up step (+0x3C) until the warm-up duration (+0x38) has passed.

After the step the driver writes every node into the pose. The node's joint id is the u32 at node +0xDC (bit 31 picks the pose table), mapped through the pose's short table to a slot; a negative slot means the joint is absent and nothing is written. The 0x40-byte row at pose[0] + slot x 0x40 gets row 0 = node row 0 x the sim's parent world matrix, and rows 1 to 3 copied from the node.

### NUNO3 and NUNO5

One 0x560-byte object handles both. Update (0x5BA680) skips when dt <= 0 or the sim is disabled. It can double-buffer the pose (bit 10 of +0xC0). Mode +0xC8 picks the step: 0 a simple path, 1 a single step with pre-step, post-step, link solve and collision passes, anything else the substep path (0x5B4EA0). The substep path splits dt into floor(dt / max) + 1 equal steps (or fixed-size steps), capped by +0x2C4 when positive, and slerps the root pose across the substeps when the root moved. NUNO5 can copy node ranges from a sibling sim. The group builder (0x5A3FB0) writes +0x3EC (group count), +0x3F0 (group head index) and +0x3F4 (group +0x10) and fills +0x508[i] for every i except the head. The sibling index +0x3F8 is written only by the base constructor (0x59ADA8, zero), so the sibling reads (0x5B3CF0, 0x5B7B53, 0x5BA947) always take +0x508[0]. A scan of the whole cloth module (0x570000-0x5E0000) finds no other store to it of any width. The solver has links, bend triangles, tethers, edge loops, spline groups, volume groups and its own collider passes.

### NUNO4

Substeps n = dt / step + 0.5, capped by +0xA0 when positive. Each substep runs one of two integrators (0x5CB880 and an alternative) and a frame update. The integrator adds external acceleration, drag, damping and a wind term, then moves the node array. Chains can run in mode 1 (tip frame) or mode 2 (rigid bodies with orientation). Pins hold nodes to bones. A gravity acceleration scale of -480 is fixed in the code.

### Dormant chain solver

A chain solver with the same frame as the NUNV step (0x594090) exists, but no creator for it was found, so stock data never runs it.

## Scratch memory

Each worker thread has a bump arena reserved once per sim at creation (at least 0x10000 bytes, sized from the largest sim). Per step, NUNS and the dormant chain take nodes x 0x10 + live colliders x 0x1F0 + nodes x 0x30 (plus 0x10 each) without a size or NULL check. ClothSim_AttachRootsOfKind (0x57D830) can add collider bindings after creation and nothing re-reserves the arena. NUNO3/5 copy the collider count once and ignore colliders added later. A sheet with many attached colliders can overrun the arena.

## Hard limits and port rules

These apply to any cloth data you build or convert. The engine checks none of them unless noted.

### All types
- Every cloth bone id must exist in the target model's bone-id table. The async step (0x57CD90) indexes the bone table with NUNO2, NUNS and dormant-chain bone ids unbounded and writes a 0x40-byte row at a garbage index. Only the sync path checks.
- Parent chains must be acyclic. A cycle hangs the cloth worker.
- Collider-group indices must be valid for the cloth data's collider-group table.

### NUNO1
- Node indices < node count (stored as shorts, so node count < 32768). The constructor (0x582350) builds constraints from unchecked indices.
- The line-bend count must match the counting rule at 0x584D00, or the link list overruns into the quad list.

### NUNO2
- Node count >= 1. A count of 0 wraps count - 1 to about 4 billion loops that write past the arena.
- Warm-up step +0x3C > 0 whenever duration +0x38 > 0, or the reset loop never ends.

### NUNV
- Warm-up step (record +0x54) > 0 when warm-up duration (+0x50) > 0, or the warm-up never ends.
- Link indices and the bone-list index (record +0x10) < node count, or -1.

### NUNS
- Node ranges (first / last) and link indices inside the node array; parent links (record +8) acyclic.

### NUNO3 / NUNO5
- Bone-list index (NUNO3 def [4], NUNO5 group [1], def +0x10) < the model's palette count, and the entry not NULL.
- Every link entry has at least 1 node; a link chain with 0 nodes writes before its buffer.
- Avoid a node count of 3 mod 4 combined with alternating run flags; the run table comes out one entry short and its last entry overwrites positions[0].
- Link type byte 0..3. Link, triangle and bend node indices < node count. Neighbour records name a valid node or -1. Node chains end at -1 or loop back to the start.
- Copy records: source start + count and destination start + count fit the node counts. The sibling copy (0x5A0760) clamps by the wrong start and copies past the heap buffer otherwise.
- Palette bytes < the LOD's bone count; at most 4 influences per node.
- Keep warm-up time small: the warm-up step is fixed at 1/60 s but the duration is params +0x24 x 60, uncapped.

### NUNO4
- Node count >= 2 and chain count >= 1; chain starts ascending from 0 and below the node count.
- Each chain at least 2 nodes (at least 3 with tip nodes, or when +0x31 == 1); mode-1 chains at least 4 nodes, mode-2 chains at least 2 bodies.
- Node chain index < chain count; pin, target and attach node ids inside a chain; pin bones >= 0 and inside the palette.
- Bone-map palette index inside the palette; the bone writer (0x5BFDF0) writes palette[bone] unbounded.
- Link rest length (+0x44) not zero, or the cloth turns to NaN.
- COLL group indices valid and a COLL chunk present.
- Parameter block at most 0x94 bytes (the size is not checked).

### GPU cloth objects
When the cloth set is built with its GPU flag, Nuno35Gpu_BuildBuffers (0x5D2450) builds an adjacency buffer from link and triangle node indices without checking them against the node count.

## Unknown / unproven

- **Partly settled:** the stock HAIR chunks contain zero sub-sections. They occur in entry 6693 and in embedded models from archive 002, including stage groups in 12485 and backdrop data in 12862. A header alone does not establish that strands run. No runtime field reader was identified in the surveyed paths. The 'HAIR' constant appears once, in G1M_ParseChunks 0x4F6A30 (case 0x4F7310), and only sub-type 1 reaches the reader 0x4F95F0, which accepts versions 0010-0012 only (anything else returns -1 at 0x4F9779 and the whole model fails to load, 0x4F6CF7). The layout is a u32 count, then 0x68-byte entries (nodes of 0x2C bytes at +0x58, indices at +0x60, positions at +0x68). The field (G1M +0xD8) is written only at 0x4F96AE (NULL) and 0x4F9ABB, and none of the 152 [reg + 0xD8] reads in the image (82 functions) is on a G1M; 0x57AF40 and 0x4D2720 skip it. G1M pointers held in arrays (0x5736A, 0x2AFC3C) are covered only by that whole-image sweep.
- **Partly settled:** most NUNS, NUNO3 and NUNO4 fields are now named from their readers. The NUNO3 creator is 0x5AA240 (0x5A99B0 creates NUNO5), and the NUNO4 parameters start at +0x28.
- **Settled:** cloth ops go in a record of their own (at most 6 ops), so cloth cannot overflow a pose record. The real overflow risk is in body records from motion blends alone; see 09-animation.md.
- **Settled:** only the base constructor writes the NUNO5 sibling index (+0x3F8). Of the 36 writes in the image whose bytes cover +0x3F8, the only one in the cloth module is 0x59ADA8 (0, in the base constructor 0x59AC20); 0x5A3FB0's dword stores at +0x3EC..+0x3F4 do not reach it. Creation runs 0x57AF40 -> 0x5A3FB0 (NUNO5, at 0x57B4E4) or 0x5A3E10 (NUNO3) -> 0x5A4160 -> 0x5A99B0 / 0x5AA240; the head sim goes in set +0x70 and group members only in head +0x508[i] (0x5A40F3). A depth-10 field trace over those paths finds no other write, while the same trace does find the known reads 0x5B3CF0, 0x5B7B53 and 0x5BA947. Those reads redirect to +0x508[[+0x3F8]] only when sim +0x180 bit 15 is set.
- **Partly settled:** what the cloth loader accepts from other games. Global gates: G1M header versions 0033..0038 (0x4F6AB8), anything else is not loaded; G1MF 0020..0036 have fixed body sizes (0x4F8BA0) and any other version reads 0x198; unknown chunks are skipped by size (0x4F6FBA); only the low 16 bits of the sub-type pick the reader (0x4F71A2). Two hazards: an unknown sub-type's body is not skipped, so the rest of that chunk is misread (0x4F73AB), and apart from HAIR no reader rejects a newer version; it parses with its newest layout, so a future layout change is misread silently. Per chunk: NUNO1 0x4F82D0 (header 100 bytes up to 0024, 0x74 after), NUNO2 0x4FA120 (0x40 up to 0023, 0x50 up to 0027, 0x5C after), NUNO3 0x4F7E80 (0xD8 up to 0029), NUNO4 0x4F9C50 (0x14 up to 0030, fixed 0x40 block up to 0029), NUNO5 0x4F7580 (old layout up to 0032), NUNV1 0x4FBEF0 (0x74 after 0010), NUNS1 0x4FA970 (no version test), SOFT1 / 2 0x4FAE90 / 0x4FACE0 (0010..0015 sized, others defaults; no sim built), HAIR1 0x4F95F0 (0010..0012 only), COLL1 0x4F85B0 (0x70-byte records from 0013) and COLL2 0x4FA5C0. SW4 DX (2,759 G1Ms, G1M 0036 / 0037, G1MF 0023 / 0029) uses NUNO 0029 (13 NUNO1, 69 NUNO2 chunks), NUNV 0011 (286) and COLL 0013 (336), and no NUNO3 / 4 / 5, NUNS, SOFT or HAIR. The parse arena is sized by 0x4FC9F0 from the G1MF slots (slot k = the u32 at G1MF +0xC + 4k, read by 0x4F8BA0, which zeroes the 0x1C0-byte body first, so slots past an older version's size read 0): a 16-byte-aligned sum plus raw slot 0x2A. Per chunk, count slot (bytes per unit) then extra slots: COLL 0x15 (16), 0x16 (0x70); NUNO2 0x17 (0x70), 0x18 (4), 0x19 (32); NUNO1 0x1A (0xA0), 0x1B (4), 0x1C (40), 0x1D (48), 0x1E (4); NUNV 0x21 (0x98), 0x22 (4), 0x23 (40), 0x24 (48); NUNS 0x25 (0x100 + 8 x max(0x25, 0x2B)), 0x26 (4), 0x27 (52), 0x28 (48), 0x29 (16), 0x2A (1, raw), 0x2B (8); HAIR 0x583 when 0x2C is 0, else ((0x2C - 1) x 0x1A + 0x2D x 0xB + 0x2F x 3 + 0x2E) x 4 + 0x5F3; SOFT 0x30 (0x90), 0x31 (0x68), 0x32 (40), 0x33 (16), 0x34-0x37 (4), 0x38 (12), 0x40 (32), 0x48 (100), or 0x10 when 0x30 is 0; NUNO3 0x39 (0x118 + 8 x max(0x39, 0x3D)), 0x3A (4), 0x3B (40), 0x3C (48), 0x3D (8), 0x47 (12), 0x4E (8); NUNO4 0x42 (0xA0), 0x43 (28), 0x44 (40), 0x45 (4), 0x46 (8), 0x4F (16), 0x50 (1), 0x41 (1); NUNO5 0x51 (48) and 0x52-0x60. In every checked model of DW8, Spirit of Sanada, SW5 and OPPW4, each slot equals the sub-section record total. The last slot present per G1MF version is 0x2F (0023), 0x3D (0024), 0x48 (0029), 0x49 (0030), 0x4E (0031), 0x50 (0032), 0x5E (0033), 0x5F (0034), 0x62 (0035), 0x64 (0036) and 0x65 otherwise, so a chunk needs at least: SOFT 0024 (0029 for slots 0x40 / 0x48), NUNO3 / 4 0029 (0031 for 0x4E, 0032 for 0x4F / 0x50), NUNO5 0033 (0034 for 0x5F, 0035 for 0x60); an older G1MF leaves those arrays undersized. Recompute G1MF when importing foreign cloth. Slot 0x20 is the EXTR sub-1 count and 0x49 the EXTR sub-2 count (reader 0x4F8890; model +0xA8 / +0x100). By reader: NUNO1 0x4F82D0 uses 0x1A-0x1E, NUNV 0x4FBEF0 0x21-0x24, NUNS 0x4FA970 0x25-0x2B, HAIR 0x4F95F0 0x2C-0x2F, SOFT1 0x4FAE90 0x30-0x38 / 0x40 / 0x48, SOFT2 0x4FACE0 0x3E-0x3F, NUNO3 0x4F7E80 0x39-0x3D / 0x47 / 0x4C / 0x4E (0x4E = NUNO3 +0x24 count x 8, version 0030 and up), NUNO4 0x42-0x46 / 0x4D / 0x4F (the C count at +0x1C) / 0x50 (C bytes + 8 x C), and NUNO5 0x4F7580 0x51-0x62 (0x5D = p7 bytes + 8 x p7); 0x4C / 0x4D are the NUNO3 / NUNO4 parameter-block bytes. A NUNO4 chunk of version 0029 or older takes the 0x14-byte header and the fixed 0x40-byte block and uses none of 0x4D / 0x4F / 0x50, so a 0029 G1MF is enough for it. SOFT1 slots 0x35-0x37 are not tied to arrays: the reader 0x4FAE90 takes each count from the record (+0x18 -> array +0x60, +0x1C -> +0x68, +0x28 -> +0x78, count x 4 bytes each, in that order), no SOFT code reads a G1MF slot (the G1MF header is a stack buffer in 0x4F6A30 at rbp+0x50; 0x4F8BA0 reads only slots 0x63-0x65 and passes G1MF+0xC to the arena sizer 0x4FC9F0), and the sizer adds the three slots into one sum shifted left by 2 (0x4FCC6F / 0x4FCC79 / 0x4FCC83, 0x4FCC93). The order 0x35 = +0x18, 0x36 = +0x1C, 0x37 = +0x28 is an exporter convention only; a port needs s35 + s36 + s37 at least the sum of the three counts over all records. NUNO5 slot 0x57 is the total of the per-sim parameter blocks: 0x4F7580 reads a u32 L (0x4F77CA), stores L at arena+0 (0x4F7806), copies L - 4 bytes to arena+4 (0x4F77F0), stores the pointer at record +0x38 (0x4F7802) and advances the arena by exactly L (0x4F780E); 0x5A99B0 copies record +0x38 to sim +0x638, and 0x5B2980 copies min(L - 8, 0x134) bytes from block+8 over the defaults of 0x59AF30 (block+4, the version word, is not read there). L follows the version: 2 -> 0xCC, 5 -> 0x108, 6 -> 0x120, 7 -> 0x124, 8 -> 0x130. In all 133 SoP NUNO5 models (870 sims; 28 / 8 / 52 / 46 / 736 by version) the exporter writes 0xCC x sims to slot 0x57 (and sims to 0x56), so the earlier "per-sim amount" is L - 0xCC (0 / 60 / 84 / 88 / 100) and stock files under-size the arena. A port must set 0x57 to the sum of L; every SoP version fits the 0x134 limit. Slot 0x58 is the p3 total in all 133 models and weighs 0x18 bytes, while the reader takes p3 x 0xC, so that arena is over-sized. Versions '0032' and older (0x4F770B) clear flag bit 2 and p10; p12 comes from the optional p11 block (0x4F777B). A census of 807 NUNO5 models (SoP 133, NUNO 0033 / 0034, G1MF 0035-0037; DW Origins 122, NUNO 0035 / 0036, G1MF 0040 / 0041; Nioh 3 552 from 79 of 153 fdata files) settles slot 0x60 as the sum of p0 over the sims with header flag bit 2 (p1 & 4), the count of the p0 x 4 array that 0x4F7580 reads into +0x98 (0x4F7CB3): it holds in all 807, and exactly in all 8 bit-2 models. Slot 0x4A is not the p12 total: it is 0 in all 807, including 46 with p12 above 0 (totals 1088-2642); the p12 total sits at slot 0x6D (G1MF 0042) or 0x6B (G1MF 0041), past WO3U's table (which ends at 0x62, with optional 0x63-0x65). So WO3U has no slot that sizes the p12 x 8 bytes at +0xA8 (0x4F7DCD), and ports must keep p11 = p12 = 0, as every SoP model does. Slot 0x4A has no array of its own: the G1MF table is a stack local of the G1M loader 0x4F6A30, filled by 0x4F8BA0 (0x128 bytes in version 0030, 0x13C in 0031, so 0x4A-0x4E first exist in 0031), and the only read of 0x4A in the exe is 0x4FCE03 in the arena sizer 0x4FC9F0, which adds value x 8 bytes to the model's one arena allocation; every 8-byte chunk array already has its own slot (NUNO3 0x3D / 0x4E, NUNO4 0x46, NUNS 0x2B, NUNO5 p6 0x5B). All 31,910 stock WO3U G1Ms are G1MF 0023 / 0024 (no 0x4A), and it is 0 in every other model scanned (OPPW4 306, SW5 26, SoP 701, a DW Origins sample of 4,391, and the 807 NUNO5 models); no G1MF 0031 / 0032 file was found, so what those exporters counted there is unknown. Ports write 0x4A = 0. If a port ever needs NUNO5 p12 above 0, 0x4A has the right weight and no other user, so it could carry the p12 total; that is a decision, not a decoded fact. The census also held, in all 807: 0x56 = sim count, 0x61 = p10 total, 0x62 = p10 word total; DW Origins and Nioh 3 write 0x57 as the sum of L, as WO3U needs.

Stock bug: an empty NUNV sub-section (0x4FBF6C -> 0x4FBF7E) or an empty NUNS sub-section (0x4FA9EB -> 0x4FA9FB) stores 0 to model +0xA0, the NUNO1 root, instead of its own +0xB0 / +0xD0, so if it is read after NUNO1 the NUNO1 cloth is dropped. Ports must never write an empty NUNV or NUNS sub-section.

Other games (read-only census; group-count slots matched record totals with no mismatch wherever records exist):

| Game | G1M | Cloth chunks | WO3U loader |
|---|---|---|---|
| WO3U stock | 0036 / 0037 | NUNO 0026 sub 1 / 2 / 3, COLL 0012 | native |
| DW8 | 0036 | NUNO 0024 sub 1 / 2, COLL 0012 | accepted |
| Spirit of Sanada | 0036 | NUNO 0024, NUNV 0011, COLL 0012, empty HAIR 0011 | accepted |
| SW5, OPPW4 | 0037 | NUNO 0029 / 0032 sub 1-4, NUNV, NUNS, COLL 0013 / 0014 | accepted; COLL 0013 and 0014 share one layout (see below) |
| Stranger of Paradise | 0037 / 0038 | NUNO 0033 / 0034 sub 2 / 4 / 5 | accepted; G1MF 0037 read as 0x198 bytes, NUNO4 / NUNO5 read with WO3U's newest layouts (not verified) |
| DW9 | 0037 (30,606 models) | NUNO 0026 sub 1 / 2 / 3, NUNV 0011, COLL 0012 | accepted; NUNO 0026 is WO3U's own version |
| DW Origins | 0039 for 43,301 of 43,349 models | NUNO 0035 / 0036 (641 chunks), NUNO sub 6 (87, no WO3U reader) | header gate rejects 0039; at most 48 older models load |
| Nioh 3 (sample) | 0039 for 456 of 458 | none in the sample | rejected |

No game has a SOFT chunk or a non-empty HAIR chunk. COLL: the reader 0x4F85B0 takes 0x70-byte records for versions above 0012 (0x60 otherwise) and presets +0x60 / +0x62 to 0xFFFF; every 0013 and 0014 sub-section in SW5, OPPW4, Stranger of Paradise and DW Origins matches that size, and the two versions share layout and constants. Only Stranger of Paradise fills +0x64..+0x6F, which no WO3U reader found reads (Nuno4Sim_Build 0x5C50B0 copies the record to collider +0x10..+0x7F, and the collider readers stop before +0x70). Not scanned: SW5 / OPPW4 / Stranger of Paradise non-character archives, Stranger of Paradise .lnk containers, most of Nioh 3, and DW8's nested containers.
