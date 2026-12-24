# Effects: G1FX packs, emitters and the effect manager

This file covers visual effects in Warriors Orochi 3 Ultimate: effect packs and ids, the G1FX file, emitters, particle operators, curves, loop modes, emission shapes, force fields, trails, mesh effects (G1EM / ME1G), the effect manager and its pools, and the limits a converter must respect. Reference version: WO3U PC (Steam, 11 December 2026 capture) unless a line says otherwise.

Addresses are RVAs (offsets from the start of the loaded exe). Function and table names are descriptive labels given during the decode; the exe carries no symbols for them. "Self-relative offset" means a field whose value is added to the field's own address to reach the target.

The word "effect" also appears in the skill, weapon-attribute and accessory tables. Those passive bonuses use their own id space (0x00 to 0x79) and have nothing to do with the visual effects described here.

## How an effect reaches the screen

The effect manager is one large object built at boot. Battle setup loads effect packs from the LINKDATA archives; each pack holds a G1T texture set, a number of G1FX effect files and sometimes an ME1G mesh container. Every G1FX is registered under a global effect id. Game code (motions, unit states, triggers, items) asks the manager to spawn an id at a position or on a bone. The manager creates an instance, the instance runs its emitters every frame, the emitters spawn and update particles through operator lists, and the particles are written into dynamic vertex pools and drawn with one of the effect shaders.

## Effect ids and packs

Global effect ids run from 0 to 0x7BD (1,982 ids). The per-id instance arrays at manager +0xAE0 and the per-id count table are sized for exactly 0x7BE ids. A scan of all code finds 596 sites in 140 functions that depend on this: 192 id bounds (0x7BD / 0x7BE), 147 uses of the inline +0xAE0 array (id x 8, up to +0x48D0) and 257 uses of the file 6734 part pointers (+0x4900 / +0x4908 / +0x4910). Raising the cap means moving the 0x3DF0-byte array, patching all of those and growing 6734 part 0 by two bytes per id; the scan matches register-displacement forms only, so the list may not be complete. Using free ids below the cap is the safer route.

| Ids | Count | Filled by | Pack |
|-----|-------|-----------|------|
| any id named in the pack's id table | - | Fx_LoadPack 0x2971E0 | archive 11280 + p (p < 0x96) |
| any id named in the pack's id table | - | Fx_LoadBattlePack 0x297F30 | archive 11591 + q (Duel only) |
| 0x680 to 0x733 | 180 | Fx_LoadStagePack 0x299A70 | one per stage |
| 0x734 to 0x749 | 22 | Fx_LoadPack6737 0x299200 | archive 6737 |
| 0x74A to 0x793 | 74 | Fx_LoadPack11891 0x299610 | archive 11891 |
| 0x796 to 0x7BD | 40 | Fx_LoadActorPack 0x298780 | archive 11504 + p |

The numbered archive scan found 2,548 G1FX items in 368 entries. There are 2,280 distinct byte sequences after decompression. Counts below include repeated items and describe file contents independently of what a given battle loads.

| Archive IDs | Entries containing G1FX | G1FX items |
|---|---:|---:|
| 6737 | 1 | 22 |
| 11280..11429 | 144 | 1,082 |
| 11430..11503 | 68 | 620 |
| 11504..11590 | 84 | 633 |
| 11591..11880 | 70 | 117 |
| 11891 | 1 | 74 |

All 2,548 items have version 0025, a size at +8 equal to the item length and 9 at +0xC. The count at +0x10 is 1 in 2,270 items, 2 in 275 and 3 in three. The first offset at +0x14 equals 0x14 + 4 × count.

The outer pack is a plain list: u32 item count n, then n pairs of (u32 offset, u32 size), then the items back to back.

| Pack | When it loads | Layout |
|------|---------------|--------|
| 11280 (common), 11281 | battle setup (Fx_BattleSetupPacks 0x294450); 11280 stays resident | item 0 = u16 count + u16 1; item 1 begins with count × (u16 kind, u16 id), global id = kind x 512 + id; item 2 = G1T; items 3 onward = G1FX; last item ME1G if present |
| 11280 + p, p 4 to 0x94 | on demand (characters and similar) | same as 11280. p 0x6E, 0x75 and 0x7C are skipped; p 2 and 3 load 11284; p 0x95 loads 11429 |
| 11591 + q | battle setup, Duel mode only; q comes from the two 4-card decks; 9 slots, refcounted | same as 11280. The range check at 0x297F6F accepts q = 0..289. At 0x298015 the file ID is q + 11591. Of these files, 220 are 16-byte stubs and 70 contain effects. File 11598 has two effects and a mesh |
| 11430 + s (s < 0x46), 11408 + s (s 0x5A to 0x5F), 21939 + s (s 0x46 to 0x59, DLC) | battle start, when the stage has an effect set | item 0 = G1T; items 1 to n-2 = G1FX for each id 0x680 to 0x733 whose byte is 1 in the stage's 180-byte mask; last item ME1G (empty in 11430 onward and 11498 to 11503) |
| 6737 | battle setup | item 0 = G1T; item i (1 to n-1) = G1FX for id 0x733 + i (no id table) |
| 11891 | some battle setups (not every battle; the condition is not yet traced) | item 0 = G1T; item 1 = ME1G; item i (2 to n-1) = G1FX for id 0x748 + i |
| 11504 + p | on an actor request | item 0 = G1T; then G1FX for ids 0x796 + i, stopping at 0x7BD; last item may be a mesh |
| 11883 | battle start, only when a size field in the system block is non-zero | G1T only; replaces 11281's textures |

Use the declared count for the ID table. File 11280 declares 226 effects but has 232 four-byte rows in item 1. The six trailing pairs repeat kind 3 IDs 122..127. The 1,082 declared pairs across the range 11280..11429 match the reverse index in file 6734 part 1, including ordinals. They represent 1,010 distinct global IDs.

Stage numbers 68 and 90 both select file 11498. Likewise 69 and 91 select 11499 (0x299AD4..0x299B05). File 6735 has empty masks for 68 and 69 but six set bytes each for 90 and 91. A populated pack therefore does not imply a populated mask for every stage that selects it.

Stock pack 6737 holds 23 items, so it registers ids 0x734 to 0x749 (0x2993BF, item count test at 0x29947C). Stock pack 11891 holds 76 items and registers 0x74A to 0x793 (first item 2 at 0x299788, id at 0x2997BF). Stock data has no overlap. If 6737 is given 24 or more items, its last id collides with 11891's first: both battle setups load 6737 first (0x2946F3 / 0x294703 and 0x295025 / 0x295035), FxResSlot_FindFree hands out the lowest free slot, and the only id search (0x29DEC0) returns the first used and enabled slot in index order, so 6737's copy wins. Fx_LoadStagePack refuses stage numbers above 0x62. The pack loaders choose between two pack variants through Fx_HighQualityEnabled 0x19830, which reads a config byte.

Each loaded G1FX takes a resource slot record (+4 archive id, +0x10 global id, +0x14 size, +0x18 copied G1FX, +0x20 G1T pointer, +0x28 ME1G pointer). FxResSlot_FindFree 0x29DE70 hands out these records from a table of 0x400 at manager +0x8A338.

## The G1FX file

G1FX_Read 0x5EA6F0 checks the magic `G1FX` and the version `0025` (little-endian words 0x47314658 and 0x30303235 at 0x5EA734 and 0x5EA742), reads a 0x14-byte header and copies the rest into a resource object. The payload size field in the header must be at least 0x14 and true. A smaller value underflows the read length and the copy runs about 4 GB into a 0x20-byte block.

The body holds sub-effects and four lists of records:

| List | Contents |
|------|----------|
| A | shared emission sources: a spawn shape (+0x80), an operator list (+0x7C count, +0x90 table), 13 start values at +0x3C to +0x70, an optional transform source (+0x94) and linked emitters (+0x78 count, +0x88 table) |
| B | effect items that bind shapes at +0x2C / +0x30 / +0x38 and carry 13 value records at +0x24 to +0x68 |
| C | emitters (below) |
| D | force fields (below) |

The effect-resource object (vtable 0x7A68D8) reads a body whose first dword is the byte size. That size is copied raw and also sizes two GPU upload buffers that are refilled every frame, so it must match the real body. Counts at body +8, +0xC, +0x10, +0x14 and the offset tables at +0x18 to +0x24 are not checked against the body size. Body +0x2C is a fade period used as a divisor (0 gives NaN alpha), and +0x40 / +0x44 are the substep count and step. A loader record whose tag is not 1 returns nothing and the effect is silently missing; an effect-set child record whose tag is not 1 drops the rest of the set.

## Emitters

An emitter is a list C record. Its kind is the u32 at +4. The per-kind method table is at 0x7A52E0: 0x140 bytes (40 pointer slots) per kind, kinds 0 to 14. The row for kind 15 holds data, so a kind of 15 or more calls garbage.

| Kind | Role | Emitters in stock data |
|------|------|------------------------|
| 0 | generic particle emitter (shared init and update) | 148 nested, 73 top level |
| 1 | sprites | 706 |
| 2 | particles (fields not split from kind 0) | 400 |
| 3 | group (children at +0x220 count, +0x230 table); most top-level items | 328 of 431 top level |
| 4 | per-particle history strip, textured (second UV animator along the strip) | 12 |
| 5 | per-particle history strip, plain | - |
| 6 | camera-facing trail | 15 |
| 7 | mesh | 174 |
| 8 | group, shares almost every slot with kind 3 | - |
| 9 | beam / line segment | - |
| 10, 11 | controllers: no particles, they run an operator list on the emitter itself | - |
| 12 to 14 | exist in the method table; fields not decoded | - |

Counts come from a sample of 423 G1FX in 52 archive entries (1,612 drawing emitters, 4,256 operators).

Method slots that are confirmed: slot 1 is the message handler (Fx_DispatchById path), slot 2 the init (Fx_EmitterInit 0x5FFC80, which dispatches on the kind without a range check), slot 3 the update and reap, and the next slot culls and sorts. Slot 0 of the group kinds 3 and 8 starts child emitters per particle. The message handler takes a code in the low byte: 0x10 loads the kind's fields from a data record, 0x11 writes them back, 6 sets one property by id (0xB to 0xE are the B, G, R, A colour bytes, 0xF the whole colour, 0x10 the vector at +0x40), 7 forwards to a child, 0x12 does nothing. Unknown codes fall to the shared handler at 0x60CA50. The low 4 bits of emitter +8 are the blend mode.

Emitter fields used by the generic update:

| Offset | Meaning |
|--------|---------|
| +4 | kind |
| +8 | low 4 bits: blend mode |
| +0xC | particle capacity; sizes the particle and GPU buffers; must be non-zero |
| +0x14 | offset to the draw record (trails: +0x26C). Draw record +0x3E = shader index, +0x98 = default colour ARGB |
| +0x20 onward | particle layout table: the offset of each per-particle field, -1 = absent |
| +0x1E0 | runtime only: zeroed for every emitter at instance creation (slot 23 ClearState 0x5F78E0 / 0x5F2B70 / 0x5EFD20 and Fx_EmitterInit 0x5FFC80), so the file value (0 in every stock emitter) is never used and the readers that start from it return early |
| +0x200 | self-relative offset to the loop-mode / UV animator record |
| +0x204 | motion object |
| +0x208 / +0x20C | operator list 1: count / table; runs every frame per particle |
| +0x210 | flags: bit 0 kill when age >= life, bit 1 kill when alpha < 2, bit 3 kill when off screen, bit 16 hide (not kill) when alpha < 2 |
| +0x214 / +0x218 | operator list 2: count / table |
| +0x21C | per-emitter block; in particle emitters it holds the inline emission shape at +0x180 |
| +0x220 | particle kinds: self-relative u32 offset to an attach-source record (kind 0..4 at +0x14), bound by slot 2 0x5ED880 at 0x5ED90C through 0x6306A0 -> 0x643770; 0 in all 5,885 stock particle emitters. Groups (3 / 8): child count, children at +0x230 |
| +0x228 | depth bias added to the sort depth |
| +0x230 onward | kind-specific fields |

Particle fields seen through the layout table in stock data: +0x30 to +0x32 colour bytes, +0x33 alpha byte, +0x34 / +0x38 size, +0x3C rotation (radians, wrapped to [-pi, pi)), +0x40 UV rectangle, +0x50 position, +0x60 / +0x64 UV animator state and frame, +0x68 life, +0x6C age. Kind-specific fields sit above 0x80.

## Particle operators

An operator record is: +0 size, +4 kind, +8 target field, +0xC flags (bit 0 write a float, else a 0-255 byte), +0x10 input field (usually age), +0x14 life field or nested-operator kind, +0x18 second input, +0x1C count, period or first expression opcode, +0x20 embedded curve record or operands. The operator table is at 0xA37E10, 7 pointers per kind, kinds 0 to 37. The table ends where the loop-mode table starts, so kind 38 or more runs loop-mode code.

| Kind | Stock count | Effect on the target |
|------|-------------|----------------------|
| 0 | 3 | curve(input) |
| 1 | 3 | curve(input / life) |
| 2 | 67 | curve2(input, second input) |
| 3 | 1,349 | curve2(input / life, second input): the common "over life" operator |
| 4 | 1,170 | scalar expression, evaluated at spawn |
| 5 | - | burst: sum of key values whose time falls in (t, t + dt] |
| 6 | - | target += scalar expression x dt |
| 7, 8 | 130, 736 | nested operator, then a colour byte (8 = the alpha byte) |
| 9 to 12 | 1 | as 0 to 3 with a looping input (period +0x1C) |
| 13 | 55 | nested operator, then wrap to [-pi, pi) (rotation) |
| 14 to 16 | - | scaled and looping bursts |
| 17 to 20, 26 | - | vec4 and matrix expressions |
| 21 to 23 | 123 | nested operator on a scalar, then add (delta x axis) to the position block |
| 24, 25, 28 | - | nested operator on a sub-object |
| 27 | 625 | emitter colour channel x owner parameter |
| 29, 30 | - | curve of the distance along another object's axis |
| 31 to 37 | - | value from the owner's value table x an owner field |

The counts above describe one sample. A separate survey of 620 distinct G1FX records from 46 entries reported 722 particle-system objects and 13,159 operators, with kinds 0 (4), 2 (301), 3 (5,176), 4 (2,790), 5 (7), 7 (320), 8 (1,345), 11 (4), 12 (6), 13 (114), 14 (1,392), 16 (52), 21 (10), 22 (284), 23 (9) and 27 (1,345). Kinds 17..20 and 26 were absent from that sample. This does not establish absence across all 2,280 distinct records.

The engine walks G1FX records in place through self-relative tables (for example 0x5ED4C0), so the file layout is the runtime layout. The operator lists sit at:

| Holder | Lists (count / table) |
|--------|-----------------------|
| Particle emitters, kinds 0-2, 4-7, 9 and 12 (method slot 38 = 0x5ED480) | +0x208 / +0x20C and +0x214 / +0x218 |
| Groups, kinds 3 and 8 (0x5F3550), and controllers, kinds 10 and 11 (0x5F5E10) | +0x204 / +0x208 |
| Group sub-objects (+0x224 / +0x234) and list D bodies, through 0x6304F0 | +0x14 / +0x18 |
| List A items, when item +4 bit 4 is set (0x63B7A6) | +0x7C / +0x90 |

Nested operators (kinds 7, 8, 13, 21 to 25, 28 and 33) keep their inner record at +0x10 and its kind at +0x14. In stock data list 2, list D, the group sub-objects and the kind 10 / 11 emitters are empty.

Bursts (kinds 5 and 14 to 16) need a key count of at least 1. With 0 keys the code reads key[count - 1] with a zero-extended index, about 32 GB past the table.

Expressions are a small bytecode: +0x1C is the first opcode, operands follow from +0x20 as u32 / f32. The scalar table (0xA3A420) has 47 opcodes: constants, particle fields, random, fractal noise, arithmetic, sin / cos / tan / exp / log, min / max, piecewise tables, field ratios, vector lengths and dot products, a damped oscillator. The vec4 table (0xA3A5A0) has 40 opcodes and the matrix table (0xA3A6E0) shares an index space with angle opcodes, statements and object hops. Effects can keep twelve vec4 registers across one particle's expressions, three of them reusable as matrices. Stock data uses almost only scalar opcode 32 (field_a x field_b / field_c, 1,020 operators) and opcode 13. None of the opcode tables is range-checked.

## Curves

A curve record sits inside an operator at +0x20; its kind is at +4 and its parameters start at +0x10. The curve table is at 0xA39BE0, 6 pointers per kind. Let ramp(k) = clamp01(t x a_k + b_k), smooth(x) = x^2 (3 - 2x), and "approach" = an exponential ease toward a target after a start time.

| Kind | Stock count | Value |
|------|-------------|-------|
| 0 | 640 | ramp x scale (+0x1C) + base (+0x18) |
| 1 | 460 | hold +0x18 until +0x10, then approach +0x1C at rate +0x14 |
| 2 | 3 | smooth(ramp) x scale + base |
| 3 | 284 | base +0x20 + ramp1 x +0x24 + ramp2 x +0x28 (fade in and fade out) |
| 4 | 13 | linear ramp until +0x18, then approach +0x28 at rate +0x1C |
| 5 | - | linear ramp1 + smooth ramp2 |
| 6 | 11 | approach, then a linear ramp takes over |
| 7 | 2 | two approaches in sequence |
| 8 | 7 | approach, then a smooth ramp |
| 9 | 2 | linear ramp2 + smooth ramp1 |
| 10 | - | smooth ramp, then approach |
| 11 | - | smooth ramp1 + smooth ramp2 |

The verified table has 12 rows; a kind of 12 or more reads string data as code. Example from pack 11280 item 3: kind 0 with a = 2.0, b = -1.0, base 1.0, scale -1.0 holds full value until half life, then fades linearly to 0.

## Loop modes (UV animators)

The record at emitter +0x200 picks how the UV frame advances. The table is at 0xA38660: 5 records of 5 pointers, modes 0 to 4. Record 5 is the effect-resource vtable, so mode 5 calls its destructor. Record layout: +0 mode, +8 f32 rate (mode 4: two s16 scroll speeds at +8 / +0xA), +0xC u32 frame count N, frame k rectangle (u0, v0, u1, v1) at +0x10 x (k + 1).

| Mode | Frame |
|------|-------|
| 0 loop | fmod(time x rate + start, N) |
| 1 stretch over life | fmod(time x rate / life + start, N) |
| 2 free-running | phase += 1.0 per step, wrapped at N x rate; start phase = fmod(k x rate, N x rate) |
| 3 one-shot | floor(time / rate) |
| 4 scroll | rectangle of frame k, then u += fmod(speed_u x time / 1024, ceil(abs(u1 - u0))), same for v |

The frame count is used as a modulus, so N = 0 divides by zero (FxEm_CheckDrawState 0x5F61C0). FxCurve_Sample 0x62DAE0 does not check the frame index against N.

## Emission shapes

Fx_ShapeBind 0x62DA00 binds a shape record by its kind at +4 into the shape table 0xA38930 (0x78-byte rows, 15 slots: size measure, one random point, n random points, contains, prepare, and so on). Every point is multiplied by the 4x4 placement matrix at +0x10. Random numbers come from an LCG x * 0x10DCD + 1 (Fx_Rand01 0x62DE00). Azimuth is a radian range; elevation is a cosine range.

| Kind | Shape | Parameters |
|------|-------|------------|
| 0 | sphere shell volume, sector | +0x50 inner radius, +0x54 outer radius, +0x58 / +0x5C azimuth, +0x6C / +0x70 cos elevation |
| 1 | box volume, centred | +0x50 / +0x54 / +0x58 size x / y / z |
| 2 | cylinder volume, sector | +0x50 inner radius, +0x64 outer^2 - inner^2, +0x58 / +0x5C azimuth, +0x60 height |
| 3 | sphere surface, sector | +0x50 radius, +0x54 / +0x58 azimuth, +0x64 / +0x68 cos elevation |
| 4 | disc or ring (y = 0) | +0x50 inner radius, +0x60 outer^2 - inner^2, +0x58 / +0x5C azimuth |
| 5 | rectangle (y = 0) | +0x50 / +0x54 size x / z |
| 6 | cylinder surface | +0x50 radius, +0x54 / +0x58 azimuth, +0x5C height |
| 7 | cone shell at a fixed elevation | +0x50 inner radius, +0x64 outer^2 - inner^2, +0x58 / +0x5C azimuth, +0x68 cos elevation |
| 8 | circle line (y = 0) | +0x50 radius, +0x54 / +0x58 azimuth |
| 9 | line on y | +0x50 length |
| 10 | fixed point | +0x40 vec4 |
| 11, 12 | texture-source shapes | not split |
| 13 to 15 | point on a mesh, plus jitter of +-0x50 per axis | +0x68 mesh pointer (8 bytes), +0x5A element count, +0x5C / +0x60 self-relative tables, +0x58 pick mode |

Row 16 starts with the float 2 pi, so the valid range is 0 to 15. Stock list A shapes use kinds 3, 4, 8 and 10; no stock G1FX uses 11 to 15.

Kinds 13 to 15 sample a mesh through the pointer at +0x68. FxMeshSrc_SetResource 0x62D380 (shape table slot 12) has no direct caller; it is reached only through `[[shape +8] + 0x60]` from four forward-event sites (FxEmitter_ForwardEvent 0x5F2AA0, FxEmitter_ForwardEventB 0x5F4620 and FxGroup_ForwardEvent 0x63B6C0, two calls). Their only source is FxSet_ResetAll 0x5ECAB0, which passes 0, so the engine only ever stores NULL there (a reset that releases a held mesh). FxCache_CreateObject copies the G1FX body verbatim and Fx_ShapeBind sets only +8 and +0x64, so any other value comes straight from the file bytes and is used as a raw pointer. The add-ref in slot 14 runs on every list A shape at instance creation (0x613000) and dereferences it, so a non-zero +0x68 in list A crashes as soon as the effect is created; elsewhere it crashes when FxCurve_Sample or the mesh copy dereferences it. G1M and G1EM data cannot reach this path. A G1FX with one of these kinds is either inert (+0x68 = 0) or a crash. A scan of 2,526 G1FX in entries 11270-13000 found only shape kinds 0 to 10.

Shapes are bound at these places: list A +0x80 (always) and +0x84 (when non-zero); list B +0x2C / +0x30 / +0x38 (when non-zero); group emitters (types 3 and 8) at +0x218 / +0x228 (holder +0x10) and at +0x180 of the +0x210 block; particle emitters (types 0-2, 4-7, 9 and 12-14) inline at +0x180 of the block at +0x21C (0x5ED907, bound at 0x62E4A0). Types 10 and 11 bind no shape. A validator should check every one of these sites, and reject kinds 13 to 15 and anything above 15. A non-zero +0x68 only matters on kinds 13 to 15; in other kinds that offset is ordinary data or lies past the end of the record.

## Force fields (list D)

A force field is evaluated at a particle's position and summed into its motion. Record: +4 kind, +8 active, +0x10 age, +0x14 / +0x18 operator list (the field's own values can animate), +0x1C optional mask object. Methods are at 0xA390E0, three per kind.

| Kind | Field |
|------|-------|
| 0 | group: sums its children (+0x2C count, +0x30 table), optional local transform |
| 1 | constant vector (wind, gravity) at +0x30 |
| 2 | point attractor, inverse square, strength +0x44, minimum radius +0x40 |
| 3 | dipole-style field along an axis, radius +0x60, strength +0x64 |
| 4 | line attractor, strength +0x64 / max(d^2, +0x60) |
| 5 | as 3 about a line |
| 6 | vortex around the axis |
| 7 | turbulence: fractal noise over any of x / y / z / time |
| 8 | 4D noise over x, y, z and time |
| 9 | tornado: vortex + pull toward the axis + push along it |
| 10 | group, weighted by the mask |
| 11 to 19 | kinds 1 to 9 multiplied by the mask weight |

List D roots must use the group layout. The update reads +0x20 as a self-relative offset whatever the kind.

The motion object (+0x204) uses its own table at 0xA392C0 with motion kinds 0 to 10. Kind 11 is a wrapper row: binding it loops forever and evaluating it recurses until the stack overflows. Motion kinds 5 to 7 write through a null pointer when the size-source offset (+0x114 / +0x118) is set but the destination offset (+0xA4 / +0xA8) is negative, so those offsets come in pairs. Field operators use the table at 0xA39490, kinds 0 to 21.

## Trails, strips and beams

Kinds 4, 5, 6 and 9 install a draw callback into the particle layout at init.

Kinds 4 and 5 keep a ring of 0x20-byte points per particle (x, y, z, colour u32 at +0x18). The ring length is emitter +0x232 (u16). Each point goes through the world matrix the caller passes. Kind 4 runs its second UV animator (+0x240) along the strip, u = index / (length - 1) x emitter +0x234; kind 5 is the plain strip.

Kind 6 is the camera-facing trail (drawer at 0x600700). The particle keeps a ring of 0x30-byte points (position, a U offset at +0x20, colour u32 at +0x28) with start and end index bytes. Each point becomes two vertices pushed sideways along a vector built from the segment and the camera, so the ribbon always faces the viewer.

| Field (kind 6) | Meaning |
|----------------|---------|
| +0x230 u16 | flags: bit 0 also draw a head sprite (UV animator +0x200), bit 2 texture along V, bit 3 flip |
| +0x232 u16 | ring length (segment count) |
| +0x234 f32 | time per segment; the U step is the UV width / ((length - 1) x +0x234) |
| +0x240 | second UV animator |

Samurai Warriors 4 effect 21 (from SW4 data, for comparison) uses 40 segments at 0.00205 s and ribbon half-widths of 50.0 / -50.0; its trails follow one blade end each.

The trail history code (0x608400, 0x609820, 0x609380, 0x60AF90) divides by the ring length and stores indices in bytes. The ring length must be 1 to 255 and the ring must fit inside the particle record; 0 makes the update write before the ring and read index -1. The time per segment must be above 0. Group emitters also rebuild a shared trail buffer: FxEmitter_RebuildTrails 0x5F4200 writes a 16-byte point for every live child particle without checking the u16 capacity at +0x242, so +0x242 must cover all child particles and be at least 2. FxTrail_SolveSpline 0x62A4C0 smooths trail positions with a cubic spline.

Kind 9 draws each particle as a quad from point A to point B with per-end colour and width (drawer at 0x603620). Emitter data +0x240: bit 0 texture along V, bit 1 flip, bit 2 scale the UV length by a fill fraction, bit 4 curved beam, split into N pieces (N = the high byte of +0x240) along a cubic path.

## Mesh effects: kind 7, ME1G and G1EM

A kind 7 emitter draws a mesh per particle. Its cull-and-pick slot (0x5EF620) reads:

| Offset | Meaning |
|--------|---------|
| +0x230 / +0x234 / +0x238 | x / y / z multipliers on the particle size |
| +0x240 | mesh pick mode |
| +0x242 | key count |
| +0x244 | self-relative offset to an ascending float key table |
| +0x248 | self-relative offset to a u32 mesh-index table, one per key |
| +0x250 | mesh container: count at +0x14, 0x20-byte entries at +0x28 |

Pick modes: 0 by a size times a camera value against the keys (a distance LOD), 1 key index from the particle, 2 age mod the last key, 3 as 2 plus a per-particle offset, 4 age / life mod the last key, 5 as 4 plus the offset. Mode 1 does not check the particle's key index against +0x242.

The meshes come from the pack's ME1G item. The G1EM effect-mesh loader FxMesh_LoadG1EM 0x5EA340 checks its byte counts and bounds its counts and indices; its record readers accept fewer than 7 vertex elements. Two other paths (the effect geometry reader 0x5FF940 and the emitter curve converter 0x6427D0) copy n x 8 bytes of vertex layout into a 48-byte stack buffer, so a mesh with 7 or more vertex elements overflows it. Both reach the copy only through a mesh-source shape (kinds 13 to 15) whose +0x68 holds a real mesh resource, and the engine never creates one (see Emission shapes); the element count is u32 [[rec +8] +0x40] of that mesh's D3D input layout, which no file field feeds. No stock or file data can therefore trigger this overflow. The 6-element limit binds only code that hands a mesh resource to a mesh-source shape itself.

## Drawing

| Table | RVA | Valid range |
|-------|-----|-------------|
| draw-kind vertex writers (160 rows x 5 slots) | 0xA360B0 | draw kind (u16 +0xA) 0 to 159 |
| draw-kind sizes | 0xA379B0 | same |
| sprite shader table, indexed by (shader byte - 0x80) | 0xA37C30 | sprite shader byte 0x80 to 0xED |
| primitive kind table (24 pointers, then the float 4096.0) | 0x7A66D0 | primitive kind 0 to 11 |
| indexed operations (54 entries) | 0xA39900 | ids 0 to 53, except 18, 19 and 33, which are NULL |

The primitive table at 0x7A66D0 overlaps a second 12-entry table at 0x7A6730. Kinds 12 to 23 run the second table's handlers (the wrong ones) and 24 or more calls data. Modifier ops in a sprite's op list must be 0 to 0xB; a larger op never advances and the loop hangs. Fx_EmitParticleQuad 0x60FAC0 appends four vertices per particle and counts quads that do not fit. The model-attached path reads the same sprite shader table for kind 6 records, so their shader byte must also be 0x80 or above, and its other path needs a u16 at record +0x2A below 160.

Effect shaders bind up to 16 texture slots; the extra-slot loop (+0x1554 / +0x1558) is not checked against that array. Custom effect shaders must keep their constants below 32 KB, because register assignment marks them in 256-byte stack bitsets. Compute-shader effects through the shader decorators reach a compare against absolute address 0.

## The effect manager

The manager lives at global 0xBC8068. The start-up station allocates it once (0x96340 bytes, zeroed) and FxMgr_Construct 0x2DE7C0 builds its parts:

| Offset | Part |
|--------|------|
| +0xAE0 | per-id instance pointer arrays (0x7BE ids) |
| +0x4900 / +0x4908 / +0x4910 | parts 0, 1 and 2 of file 6734 (part 0: 2 bytes per effect id; byte 0 = instances per id, byte 1 bit 0 = fire and forget) |
| +0x5138 | part 0 of file 6735 (stage masks, 180 bytes per stage) |
| +0x53C0 | unit-attached effects (UnitFx) |
| +0x8718 | CEventEffectManager (40 event-effect slots, cleared when an event scene loads) |
| +0x8A40 | CItemEffectManager |
| +0x8E10 | CStageEffectManager |
| +0xDE20 | CWeatherEffectManager |
| +0x78E30 | motion-frame cue block |
| +0x79B08 | unit-kind cue block |
| +0x7BA60 | CEffectOperateManager |
| +0x84410 / +0x84418 | effect heap and its sub-heap |
| +0x85080 / +0x85088 | main instance list and four sub-lists |

FxMgr_LoadDefs 0x296FA0 loads files 6734 and 6735 at boot. FxMgr_InitPools 0x2968A0 allocates the fixed effect memory (next section).

Per frame, FxMgr_Update 0x29AC20 runs the motion-frame cues, the unit-kind cues and a third block at +0x7ABD0, then FxList_Update 0x29B2C0. FxList_Update takes the time step from the frame step, halves it while one global flag is set (probably slow motion), and walks four sub-lists and the main list. Each live instance runs FxEmitter_Update 0x2A5250, which advances its particle groups and is released when it reports done. Ids 0x796 to 0x7BD (and 0x672 to 0x674) can be advanced several steps at once, probably to catch up an effect that started late. Particle simulation runs on three worker contexts (FxMgr_PrepareBattleContexts 0x2D28E0) fed by a ring of 0x80 commands; senders spin while the ring is full.

Fx_Stop 0x2A5A60 has a soft path (the emitters stop spawning and the instance fades out) and a hard path (the instance is cleared at once and the manager is told why it ended, codes 1 to 4). FxMgr_StopAllInstances 0x29AA20 runs the hard path over every id.

Two tables let game data place effects on characters without code:

- Motion-frame cues (FxMotionCue_Load 0x29F700, Update 0x2A0180, Fire 0x29F8F0). File 11884 holds 40 u32 counts, one per body section 0x41 to 0x68, and file 11885 the 0x18-byte entries: +0 motion id, +4 effect id, +7 bone (at most 0x71), +8 frame, +0xA offsets and +0x10 rotations (s16), +0x16 attach mode (low 2 bits = 2 attaches to the bone; high nibble controls reuse). A character on a body section outside 0x41 to 0x68 gets no cues from this table.
- Unit-kind cues (FxKindCue_Update 0x2A3B90, Fire 0x2A3480). File 11886 holds 0xD1 byte counts and file 11887 the 0x1A-byte entries, keyed by unit kind below 0xD1.

FxInst_UpdateSound 0x2A94D0 plays a sound for an effect-side instance: sound id = 0x331 + byte 1 of the instance's row in file 6734 part 2 (0xFF or 0x7E and above = none). Ambience ids 9, 10 and 11 start or stop on a 10 % roll once a second and are held to 10 playing at once.

The respawn interval of effect 0x66E (FxMgr_TickAttachedEffects 0x2A48D0) is computed from the display refresh rate. That function also divides by (refresh rate x 0.2) cast to an integer, so a reported refresh rate below 5 Hz divides by zero.

## Memory and pools

FxMgr_InitPools allocates 0x2769CC0 bytes (about 41.3 MB) for the effect heap: 20 blocks of 0x5000 bytes for on-demand packs, a 5 MB block, a 128 KB block, and a 16 MB area of 128 pages of 0x20000. This budget is fixed at boot.

| Pool | Size | Where | When it is full |
|------|------|-------|-----------------|
| effect ids | 0x7BE | instance arrays +0xAE0 | ids at or above 0x7BE are refused |
| resource slots | 0x400 | FxResSlot_FindFree 0x29DE70 | returns 0; six callers in the pack loaders write through it unchecked (crash) |
| on-demand pack slots | 20 | FxPack_PickSlot 0x29C3B0 | returns 0, pack not loaded |
| pack table | 200 x 0xB0 | FxPackTable_Reset 0x29E910 | - |
| motion-frame cue slots | 50 x 0x38 | +0x78E30 | cue skipped |
| unit-kind cue slots | 50 x 0x30 | +0x79B08 | cue skipped |
| unit-attached effects | 150 slots, 42 kinds | UnitFx_Start 0x287960 | not started |
| attached-effect live list | 900 x 0x10 | world object +0x90 | not attached |
| weapon-piece effect records | 360 x 0x20 | PieceFx_FindFreeSlot 0x64DC0 | not spawned |
| event effects | 40 x 0x14 | CEventEffectManager | - |
| overflow instance pool | 128 x 0x90 at FxMgr +0x85920 | FxPool128_Ctor 0x2A6F60 (from FxMgr_Construct), alloc 0x29C100, release 0x29E150 | |
| tracked bullet effects | 100 x 0x18 at FxMgr +0x7DB0 | BulletFx_SpawnTracked 0x293820 (from 0x293EA0, called by Bullet_Spawn 0xA99B0 / 0xA2850 / 0xA2140) | if effect 0x540 fails to spawn while none is live, the index reaches 100 and an 8-byte write lands past the object |
| effect sets per camera slot | 0x80 default | effect ring | extra sets silently dropped |
| attach slots | 256 | FxAttach_FindSlot 0x611E30 | returns -1, stored unchecked at emitter +0x158; lands in the particle's attach byte as 255 |
| particle blocks | effect heap | FxEm_AllocParticleBlock 0x5FF260 | particle dropped, no crash |
| dynamic vertex pools | 2 x 5 buffers, sizes 0x800 / 0x400 / 0x400 / 0x400 / 0x200 | FxMgr_CreateVertexPools 0x296DF0 | overflow counted, quads not drawn |
| worker command ring | 0x80 | FxMgr_PrepareBattleContexts 0x2D28E0 | sender spins |

## Hard limits

| Limit | Value | Address | Past it |
|-------|-------|---------|---------|
| G1FX payload size | >= 0x14 and true | G1FX_Read 0x5EA6F0 | read length underflows, heap overflow |
| emitter kind | 0 to 14 | method table 0x7A52E0 | wild call |
| particle operator kind | 0 to 37 | 0xA37E10 | runs loop-mode code |
| loop mode | 0 to 4 | 0xA38660 | mode 5 calls a destructor |
| curve kind | 0 to 11 | 0xA39BE0 | string data run as code |
| emission shape kind | 0 to 15; never 13 to 15 | Fx_ShapeBind 0x62DA00 | 16+ wild call; 13 to 15 use a raw pointer from the file |
| force field kind | 0 to 19 | 0xA390E0 | wild call |
| motion kind | 0 to 10 | 0xA392C0 | 11 infinite loop / stack overflow; 12+ wrong functions |
| field operator kind | 0 to 21 | 0xA39490 | wild call |
| type-update kind | 0 to 4 | 0xA390B8 | wild call |
| primitive kind | 0 to 11 | 0x7A66D0 | 12 to 23 wrong handler; 24+ wild call |
| draw kind | 0 to 159 | 0xA360B0 / 0xA379B0 | out-of-table read and call |
| sprite shader byte | 0x80 to 0xED | 0xA37C30 | out-of-table read |
| sprite modifier op | 0 to 0xB | sprite writers | loop never advances (hang) |
| indexed operation id | 0 to 53, not 18 / 19 / 33 | 0xA39900 | call to address 0 |
| op-list class 5 / 11 / 9 sub-index | 0 to 7 / 0 to 3 / 0 to 11 | FxRes_RunOpList 0x637F20 | float written at a garbage particle offset |
| animator entry kind | 0 to 0xB | record instantiation | loop never advances (hang) |
| constant-vector index | 0 to 3 | field operators | wild call |
| burst key count (ops 5, 14 to 16) | >= 1 | operator stub | read about 32 GB past the table |
| UV frame count | >= 1 | 0x5F61C0 | divide by zero |
| particle capacity +0xC | >= 1 | particle and GPU buffers | divide by zero, write to address 0x10 |
| trail ring length +0x232 | 1 to 255, fits the particle record | 0x608400 / 0x609820 / 0x60AF90 | write before the ring, divide by zero |
| trail time per segment +0x234 | > 0 | trail drawers | broken U step |
| group trail capacity +0x242 | >= all child particles, >= 2 | 0x5F4200 | heap overflow |
| effect mesh vertex elements | <= 6 | geometry reader 0x5FF940, curve converter 0x6427D0 | stack overflow; reachable only through a mesh-source shape holding a mesh resource, which the engine never creates |
| effect ids | 0x7BE | +0xAE0 | refused |
| resource slots | 0x400 | 0x29DE70 | null write |
| on-demand pack slots | 20 | 0x29C3B0 | pack not loaded |
| stage effect packs | stage <= 0x62 | Fx_LoadStagePack 0x299A70 | refused |
| attach slots | 256 | 0x611E30 | attach byte 255; effect of that byte not traced |
| effect heap | 0x2769CC0 bytes | FxMgr_InitPools 0x2968A0 | allocations fail |
| effect shader constants | < 32 KB | shader register assignment | stack overwrite |

## Free effect ids

No loader checks for duplicate ids. FxResSlot_FindFree 0x29DE70 takes the lowest free slot, and FxMgr_SpawnById 0x29DEC0 returns the first used slot holding the id. A pack registered before the stock packs (11891 is registered by Fx_BattleSetupPacks 0x294450, then the actor packs) therefore shadows the stock effects with the same ids for the whole battle. Live, in a Free Mode battle on map 17, the registry held stage effects in slots 0-7, pack 0 (11280) in 8-233, the mod's own pack in 234-285, then pack 1, 6737 and four actor packs; the extra pack registered synchronously right after pack 0 (the async field +0x84EF4 stayed 0), and 11891 did not load at all.

An earlier survey of selected packs (11280-11429, 11504-11515, 6737, 11891, stage packs 1664-1843), the ids named in data (files 11882, 11885, 11887, 11889), the 211 constant spawn calls (58, 59, 1266, 1934-1936, 1939 and others) and the footstep and ground cue tables (183-380, 512-590, 1586-1610) reported 522 candidate IDs below 0x680. That survey did not cover all actor or Duel packs. An unused budget alone cannot prove that an ID is safe to assign. The largest runs are 591-637, 1555-1585, 773-802, 807-834 and 844-871. Above 0x680, treat 1844, 1940, 1941 and 1963..1981 as unconfirmed. Their file 6734 part 0 budget bytes are nonzero (30 for ID 1844 and 1 for the others). Ids below 0x680 are also covered by file 6734 part 1, whose rows in the five runs listed here match no pack. Their part 0 budgets are zero and none of the 108 distinct Duel IDs fall in these runs, so a new pack must set its budgets. The musou-presentation records come from files 9977 + g (g below 0x52, loaded by 0x2BD630, copied by 0x2B3540) and are spawned as u16 + 0xE3 by 0x2B1C70; their 333 distinct ids (227-588, 638-772, 1391-1525) are all registered by stock packs and fall outside the free runs. Id 638 is used, so the 591-637 run ends there.

## Converter rules

These rules apply to anyone writing G1FX files, for example when converting effects from Samurai Warriors 4.

1. Write the little-endian magic and version as bytes `XF1G` / `5200` with a true payload size of at least 0x14, and a body size dword that matches the body.
2. Keep every kind field inside the table ranges above. None of the tables is range-checked.
3. Never emit an emission shape of kind 13, 14 or 15, in an emitter spawn source, in list A (+0x80 / +0x84) or in list B. If one has to stay, write 0 into its 8-byte field at +0x68 and keep its u16 +0x5A and tables valid.
4. Give every trail a ring length of 1 to 255 that fits the particle record, a time per segment above 0, and size group trail buffers (+0x242) for all child particles.
5. Keep particle capacity, UV frame counts, burst key counts and GPU sub-entry counts (+0x20C) non-zero, and make the node stride fit the block.
6. Keep every self-relative offset and every per-particle field offset inside the file and inside the particle record. The engine checks none of them.
7. Write size-source and destination offsets as pairs for motion kinds 5 to 7.
8. An emitter that uses an attach manager needs a non-zero attach offset (+0x220, or +0x238 for kinds 3 and 8) and must not be kind 10 or 11.
9. Do not set emitter flag +0x210 bit 4 together with a negative +0x8C, and do not give a field test an interval while the emitter's +0x104 is negative. Both reach a null pointer.
10. Keep effect meshes at 6 vertex elements or fewer.
11. Keep every loader record and effect-set child record tag at 1, and the fade period non-zero.

## Unknown / unproven

- **Settled:** emitter method slots 2, 13, 14, 24 and 25. Slot 2 (0x5ED880) binds UV +0x200, motion +0x204 (0x633B80 / 0x633BC0), emission +0x21C (0x62E490), the attach source +0x220 and the operator lists; slot 13 (0x5EE2B0) returns the attach record or 0; slot 14 (0x5EE2D0) its +4 or -1; slot 24 (0x5F7930) stores the refcounted +0x1A0 and, when both are set, +0x158 = 0x611E30([0xBBFB78], emitter), a 256-entry table (the group version 0x5F2C80 forwards it to each child); slot 25 (0x5F79C0) says whether the record is present. Particle create 0x5FEB60 builds a per-particle attach object through the record's vtable +0x20 and [0xBBFB68] vf +0x48 and stores the attach byte at particle +7 / +6. In stock the attach path does nothing: [0xBBFB78] has no writer, and [0xBBFB68] is written only by a teardown store (0x5E7E05). Force fields live in the motion object at +0x204 (entry list +0x10 / +0x14; 0x6306C0), and 0x6304F0 is called from 0x5F24AF, 0x5F29B4, 0x5F4041, 0x614B9B and 0x614F9B. The effect reset 0x5ECAB0 (FxSet_ResetAll) releases +0x28 / +0x78 / +0xA0 and the G1EM reference.
- **Settled:** file 6734 part 0 byte 1. Bit 2 (value 4) is read only by 0x2A6CA0 (0x2A6CD2..0x2A6CE4), called from the placement functions 0x2A5630 and 0x2A57C0: when instance +0x14 bit 4, byte 1 bit 0 and +0x16 bit 0 are all clear, the placement transform (+0x50) goes straight to the attached object's bone and to the effect's sets (0x5EB940 with callback 0x2A4D70). Bit 1 (value 2) has no reader. Stock sets bit 1 on 541 ids and bit 2 on 314; two ids hold 5, where bit 0 blocks bit 2.

- **Settled:** pack 11504 + p is the event-scene pack for scene p, and pack 11883 loads in every battle with no condition.
- **Settled:** the stage mask table is file 6735, 100 rows of 0xB4 bytes (part 0 only). FxMgr_LoadDefs 0x296FA0 loads it to FxMgr +0x5130 / +0x5138 (0x2970C6, 0x2970F7); the constructor zeroes it (0x2DF055) and 0x2942C0 frees it. Its only reader is Fx_LoadStagePack at 0x299CC2 (row x 0xB4). Its only other writer is the DLC content step 0x271F00 (from 0x273CB0 <- 0x273B20, archive 0x39A2 + k): for DLC slots 0xA6..0xB9 it copies a 0xB4-byte row over rows 0x46..0x59 and 0x2B bytes to [0xBC8268] +0x20F4 + slot x 0x2B. Stock rows 0x46..0x59 are zero, and DLC entries 14920..14939 and stage packs 22009..22028 are in no LINKIDX, so those stages get no stage effects on PC.
- **Settled:** file 6734 part 1 is 0x680 ids x 16 bytes: four (u16 pack p, u16 ordinal) pairs per id, p = 0x1FF for none, where the ordinal is the id's index in pack 11280 + p's id table (all 1,082 stock pairs match both ways). Only the kill loops 0x2979E0 (0x297B10) and 0x29E340 (0x29E434) read it, the pack word only and byte-swapped; the ordinal has no reader.
- **Settled:** file 6734 part 2 is 256 x 4 bytes, the CStageEffectManager kind table (FxMgr +0x8E10; 256 slots of 0x50 at +0x8E20). The kind is the s16 at +0x72 of a stage-object locator record; StageFx_Add 0x2A86C0 is called from 0x4A0259, 0x4A4C4C and 0x4D458F. Byte 0 is the effect id - 0x680 (0xFF none; 0x2A8580, 0x2A8B00, 0x2A9110), byte 1 the sound cue - 0x331 (0x2A8580, 0x2A94D0, 0x2A97A0, 0x2A97E0), byte 2 the repeat period in seconds (x 60 ticks, random start phase at 0x2A89D8; 0xFF none), byte 3 the chance per period in percent, capped at 100 (0x2A8B00). The classifier 0x2A8580 sorts kinds into 3 none, 2 one-shot (not stored), 0 periodic fire-and-forget and 1 persistent and range-culled. Stock uses kinds 0..174.
- **Settled:** force fields act on velocity, then position (semi-implicit Euler in motion kind 0, 0x6306C0), through layout entries +0x44 / +0x48 / +0x90 with no -1 check. The list D update (0x6304F0) only animates the fields themselves. In 3,106 of the 3,120 stock kind-0 emitters (2,259 packs) layout +0x38 and +0x44 are the same slot, so the drawn position is the integrated one; the 14 exceptions are one template (emitter 0x5D4, packs 11434-11503), a 0x14-byte kind-0 record with no child table. If it were ever stepped, the solver would read the float 1.0 at +0x10 as a child count of 0x3F800000, and nothing stops it, so it must never be stepped. A 300-second battle with an execute watch on 0x6306C0, kept only when [rcx + 0x10] = 0x3F800000, saw no hit, which supports that stock never steps it. Do not copy this template into new effects. Particle w weights the translation row of the 4 x 4 transform (0xE9A30) in motion kinds 5-7 (0x630A50 / 0x630BB0 / 0x630CE0), in 0x637C30 and in field kind 2.
- **Partly settled:** kinds 12 to 14 are unused in stock. Kind 14 is a mesh particle with an animator list at +0xA4 / +0xA8; kind 13 has a stock bug that writes all four colour products into +0x34. The "about 92" draw cases are 91 cases on draw record +0x3E in method slots 30 / 31 (0x5F7B70 / 0x5F8BF0, GPU compute) that only pick light-constant groups; they need emitter flag +8 bit 9 and a GPU shader at +0x1B8, and no stock G1FX (2,259 files, 14,506 emitters) sets bit 9. Most other method slots are still open.
- **Settled:** curve kind 12 is invalid. The kind table has 12 rows (0 to 11) and nothing writes 12.
- **Settled:** the 128 x 0x90 pool is the effect manager's overflow instance pool at +0x85920 (keys at +0x8A120, a free hint at +0x8A320), and the 100-record block at +0x7DB0 is the tracked bullet-effect table, filled from the bullet spawners. Child effects (list A) run per frame through 0x614A70, then 0x63B8A0 (transform follow) and FxChild_RunOps 0x63B790, whose fractional spawn accumulator (0x63A180, +0x74) starts linked emitters through 0x615110 / 0x615090.
- **Settled:** body sections 0x41..0x68 are the 40 Samurai Warriors characters. FxMotionCue_Update 0x2A0180 reads unit table field 3 (row +0xA, game data +0x19DC0 + type x 0x30) and calls the cue fire 0x29F8F0 only for values 0x41..0x68 (0x2A024B / 0x2A024F). In stock file 32 only rows 65..104 (Yukimura Sanada to Masanori Fukushima) have field 3 in that range, one each. File 11885 is their 40-item cue pack (599 cues).
- **Settled:** motion-cue bytes. The only readers are 0x29F8F0 and 0x2A0420 (the +0xB90 table is read only at 0x29F943). +4 is a u16 effect id, so +5 is its high byte. +2, +3 and +6 have no reader; in the data +2 is the motion id - 0x80 or - 0x140, +3 is 0, and +6 is 0 in 540 cues and 4..10 in 59. The high nibble of +0x16 is the repeat rule (3 disabled, 1 skip when an identical cue is live, 4 / 5 stop the identical cue). In +0x17, bits 4-5 = 0x30 attach the effect to the unit's own model and bits 6-7 set what happens on a motion change (0x2A0420).
- **Settled:** the attach table 0xBBFB78 has no writer and read 0 in every Free Mode battle checked, so it is unused in stock and FxAttach_FindSlot never sees it full.
- **Settled:** stock never fills the attach table (see above). It only matters if a mod starts writing it.
- **Settled (corrected):** emitter +0x1E0 is not dead. The setters 0x605090 / 0x605110 (called from list A emission, 0x63A180 / 0x63B0F0) write self-relative links at +0x1E0 / +0x1E4 and a count at +0x1E8, but only when flag bit 9 is set, so it stays 0 in stock.
- **Settled:** G1EM meshes carry at most 6 vertex elements; the loader's record readers refuse 7 or more, and the 10 to 16 reading of 0x6224D0 was a different layout table.
- **Settled (stock leak, not a crash):** the release kill loops 0x2979E0 / 0x29E340 compare byte-swapped pack numbers, so only pack 0 ever matches, and mid-battle releases do happen in a crowded battle (packs 34, 51 and 105 cycle to refcount 0 and back). Survivors cannot draw freed textures: each effect object (0x29DEC0 -> 0x5E7850) holds references to its texture set (0x5ED130) and G1EM (0x5EFC60), and the release 0x297C20 frees only at refcount 1. The real defect is a leak: the next pack load 0x2971E0 zeroes the manager's pointers without releasing them, losing one texture set and one G1EM per release cycle. Live pool: 128 x 0x90 instances at FxMgr +0x85920 (+0x10 id, +0x14 flags with bit 0 = live, +0x28 effect object, +0x48 list link into 5 lists at +0x85080); registry at FxMgr +0x8A338 (0x400 x 0x30). Whether the effect destructor (vtable 0x7A52B8 slot 3) drops its texture reference is still open.
