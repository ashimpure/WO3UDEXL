# Rendering and shaders

This file covers the Direct3D 11 device, the render command buffer, draw lists and culling, the shader registry and shader binding, character shader inputs, post effects, shadows, sky and grass, the movie player's own Direct3D 9Ex device, and how the game handles resolution and aspect ratio. Reference version: WO3U PC (Steam, 11 December 2026 capture).

Addresses are RVAs (offsets from the start of the loaded exe). Read them in an unpacked image: SteamStub encrypts `.text` on disk. Offsets written as `dev+0x...` are fields of the render device object, a singleton at RVA 0xBBF7B8.

The renderer is Koei Tecmo's ktgl library. Its debug overlay names itself "KTGL For DX11(x64)[2.11.1]".

## The D3D11 device

GfxDevice_Acquire (RVA 0x53B390) returns the device singleton. Device_CreateD3D11 (RVA 0x543470) builds it at start-up and again on every display-mode change. It runs these steps in order:

1. Releases old resources and adopts a 0x90-byte settings block (from the override argument, or the saved copy at dev+0x2F48) into dev+0x2FE8.
2. Calls D3D11CreateDevice with the feature levels at dev+0x2F18, or 0xB000 (level 11_0) when none are set. It can adopt an outside device and context instead (dev+0x2F28 / +0x2F30).
3. Builds an MSAA (multisample anti-aliasing) quality table at dev+0x30D0 for three sample counts.
4. Creates the swap chain through SwapChain_Create (RVA 0x53D590), which calls IDXGIFactory::CreateSwapChain and then MakeWindowAssociation with "no Alt+Enter". When bit 0 of dev+0x2F10 is set, it subclasses the window procedure to Device_WndProc (RVA 0x544A60).
5. Wraps the back buffer (dev+0x3108). When the render size differs from the output size, it creates a separate render-size colour target at dev+0x30F0 and draws into that (dev+0x30E8). The depth target lives at dev+0x30F8 / +0x3100.
6. Creates GPU timer queries, a 900-byte blit vertex shader (constants `ktglViewport`, `ktglColorScale`), 9 internal pixel shaders, a 3-element input layout and one sampler.
7. Reads the refresh rate from DwmGetCompositionTimingInfo into dev+0x30C8.

| Field | Meaning |
|---|---|
| dev+0x30A8 | ID3D11Device |
| dev+0x30B0 | IDXGISwapChain |
| dev+0x3078 / +0x307C | Render width / height |
| dev+0x3054 / +0x3058 | Output (swap-chain) width / height; 0 or less means "use the render size" |
| dev+0x30F0, +0x30E8 | Render-size colour target and its view, when render size differs from output size |
| dev+0x308C | Present sync interval (set by RVA 0x5443F0; this is the 30 / 60 fps step) |
| dev+0x30C8 | Refresh-rate ratio |
| dev+0x2F40 | Error sink; every failed create reports its HRESULT here |
| dev+0x3228 / +0x3230 / +0x3238 / +0x3240 | Memory counters: static textures, dynamic textures and targets, static buffers, dynamic buffers |

SwapChain_Create picks the back-buffer format from a table at RVA 0x78B750 (DXGI format values 28, 29, 87, 91, 41, 0, 10, 0, indexed by the request's format and sRGB fields) and the sample count from RVA 0x78BF68 (1, 2, 4, 0). Index 3 gives 0 samples and CreateSwapChain fails.

Device_Present (RVA 0x5431C0) forces a command submit, waits on the frame fence, processes deferred releases, flushes the context and calls IDXGISwapChain::Present with the sync interval at dev+0x308C. Device_ResizeSwapChain (RVA 0x544170) calls ResizeBuffers with the output size, or the render size when no output size is set, then re-wraps the back buffer and re-creates the render-size target.

Other device helpers:
- Device_CreateVertexShader (RVA 0x53BFB0), Device_CreatePixelShader (RVA 0x53BED0) and Device_CreateComputeShader (RVA 0x53BB30) wrap the D3D11 create calls and reflect the shader's bindings. The pixel-shader path records the constant index of `vATest` (alpha test). The vertex-shader path records `ksgClipPlane` and caps the clip-plane count at 8.
- InputLayout_FindOrCreate (RVA 0x540A80) caches input layouts by a hash of their elements. It returns NULL for 33 or more elements.
- GpuTimer_EndFrame (RVA 0x5429A0) ends the frame's timestamp queries and spins with Sleep(0) on GetData for the oldest slot. It only waits when the GPU is a full ring of frames behind. How often that happens in play is not measured.

At start-up, D3D9_ProbeCaps (RVA 0x27A600) creates a short-lived Direct3D 9 device to read the adapter caps into the system object, then releases it. It retries with software vertex processing if hardware fails. A Direct3D 9 wrapper DLL sees this extra device at boot.

## The render command buffer

The main thread records commands into a buffer, and a render thread replays them against D3D11.

Each command starts with a 32-bit word: the low 16 bits are the opcode, the high 16 bits a value or slot. For example, `(mode << 16) | 0x1D` sets the cull mode, `(slot << 16) | 0x46` followed by a 64-bit pointer binds a resource (RenderState_SetResource, RVA 0xE9520), `(slot << 24) | 0x4001E` binds a texture, and 0xFF000A carries a blend state. The write cursor is dev+0x2B58. Many setters keep a cached copy of each state and write only when it changes.

The sizes come from a 0x30-byte descriptor that the engine set-up (RVA 0x278100) copies into dev+0x4C..+0x7B. The defaults are written by App_InitDefaults (RVA 0x277E30) into the app object at RVA 0xE02260.

| Field | Live value | Meaning |
|---|---|---|
| dev+0x54 | 0x800000 (8 MiB) | Command buffer size |
| dev+0x58 | 0x40000 (256 KiB) | Headroom: a submit wraps to the buffer start when less than this remains |
| dev+0x5C | 0x20 | Submit countdown: reloaded on every submit, decremented by each draw |
| dev+0x60 | 0x80 | Ring of 128 submitted blocks (0x20 bytes each: start, end, state, fence) |

RenderCmd_Submit (RVA 0x5487E0) is the only place that checks capacity. When end minus cursor is below the headroom, it writes a wrap token (op 0x54) and a fence word, waits until the render thread has passed the buffer start, and restarts at the base. It then links the block into the ring and spins while the ring is full. No individual writer checks room.

Only draw writers decrement the countdown dev+0x2B68, and 39 functions do so inline. They include the four draw emitters (RVA 0x547B90, 0x547DF0, 0x547F10, 0x548130), the mesh range draw 0x4FFE50 (ops 0x2E / 0x30, one decrement per range), 0x21CEF0 (op 0x4E), 0x4CF9F0, 0x537E00 and a group from 0x56FBA0 to 0x657D60. State writes never decrement it. When a writer brings it to 0 it calls RenderCmd_Submit. In practice the game submits about every 32 draws, so more draws only mean more submits.

This device stream (cursor dev+0x2B58) is a different buffer from the render manager's draw-list command buffer at manager +0x50.

The consumer, RenderThread_DispatcherMain (RVA 0x549B50), walks each block through a 106-entry handler table at RVA 0x78AAD0, indexed by the raw 16-bit opcode with no bound check, and trusts the block's start and end. It ends with FinishCommandList. The table has 105 distinct handler addresses. Opcodes 0x60 and 0x61 share 0x5468D0, which combines two 32-bit words at +4 and +8 and advances by 12 bytes.

What fills the buffer between submits:
- Fixed writers are small. The largest seen are the binding reset (about 950 bytes) and a pass begin with its SRV unbinds (up to about 17 KiB). An SRV (shader resource view) is the object a shader samples a texture through.
- Shader-constant uploads carry inline data in two formats. For **0x38..0x3D**, the high half of the first dword counts four-byte words. Data starts at +8. For example, 0x545C70 advances by `8 + 4 × words`.
- For **0x3E..0x43**, the high half of the first dword gives the element size in bytes. The dword at +8 holds the starting element in the low half and the element count in the high half. Data starts at +12. The common helper at 0x547CF0 reads consecutive source elements. For sizes below 16 it spaces the destination elements 16 bytes apart. For sizes of 16 and above it copies the whole block at once. With word-aligned payloads the next command starts at `12 + count × size`. Isolated tests checked the output bytes and next-command pointers for 120 uploads across the twelve handlers.
- Op 0x34 (user-pointer draw) puts its vertices inline, so its size grows with the vertex count.

The bytes written by 32 draws plus any non-draw commands must stay under 256 KiB. A 0x6000-byte bone palette (24 KiB) uploaded per draw would allow only about 10 such draws between submits.

The per-stage constant-buffer shadow copies are 64 KiB each, 6 stages x 14 slots (RVA 0x54BCE0). Device_PrepareDraw (RVA 0x553A50) applies pending state before each draw. Device_BeginPass (RVA 0x553F30) pushes a pass with up to 8 render targets into 8-slot stack arrays and does not cap the count itself; every engine caller passes 1 or 0.

## Frames, views and draw lists

Battle_DrawView (RVA 0x1C1E90) draws one view per call. In 2-player split screen there are two views; Frame_DrawViews (RVA 0x2D4EA0) loops view 1 then view 0. Each view record is 0x2B0 bytes. For each view the engine sets the viewport from the resolution table, draws the world, the stage sky, effects, the musou cut-in models and the post-effect pass.

### Model list and LOD

ModelList_BuildFrame (RVA 0xBC210) runs every frame over the scene model list. For each model it picks an LOD (level of detail, the lower-polygon version used at distance) from the view's three distance thresholds, updates it and fills the draw lists. It then flushes the four draw-packet contexts.

ModelList_UpdateLod (RVA 0xBBFD0) stores the camera distance per view and steps the LOD with hysteresis. Two helpers set the switch distances from one graphics setting (video settings +0x28):

| Function | Rule | Values by setting 0 / 1 / other |
|---|---|---|
| Lod_IsBeyondDistance (RVA 0xC3160) | far when distance > 3000 x factor | 1500 / 2400 / 3000 units |
| Lod_DistanceLevel127 (RVA 0xC31C0) | 0 at the camera, 127 at range R = 6000 x factor | R = 3000 / 4800 / 6000 units |

Terrain LOD is separate. Terrain_LodScale (RVA 0x659B90) returns `terrain+0x80 / (tan(fov / 2) x 2 x h)`. All three callers pass h = 10000.0 (11000.0 on map 0x14), so terrain LOD does not depend on resolution.

### Draw items and sorting

DrawList_AddMeshItem (RVA 0xDFBD0) takes a 0x60-byte item from a per-frame stack. It records the mesh, its buffers, a pass byte (6 when two mesh flags are set, else 3), a sort key from the material, and a depth of slot x the list's depth scale. It also counts items per (pass, layer) in a small per-mesh block.

DrawSortList_Begin (RVA 0xDE8F0) opens a list. It clears the 0x1000-byte bucket table and resets the depth range. DrawList_SortAndSubmit (RVA 0x4D9570) normalises each entry's depth to 0..1, bucket-sorts the entries into up to 0x1FF buckets, and submits them in order.

DrawList_InsertModel (RVA 0xC2FD0) keeps the scene model list in two groups. Models with key bit 12 clear go to the head; models with it set go after the last such model.

DrawCmd_EmitMeshPacket (RVA 0xB0330) writes a 0x30-byte mesh packet header plus state op bytes into one of four draw-packet contexts that characters share. When a context is full, the stock code writes near the NULL page.

### Culling

The engine culls in several places:
- Shadow casters go through a cull worker built by ActorCullCoord_Init (RVA 0x4673E0). It runs on its own thread with a 3 MB heap and is fed per view. Each view has a model limit.
- Shadow-cascade draw lists (DrawList_Init, RVA 0x489550) hold mesh entries in one 1024-entry array shared by two groups. Stock never drops an entry; more than 1024 meshes in total overrun the array (see "Cascade draw lists" below).
- Grass cells are tested against the six view-frustum planes in GrassField_Update (see "Sky and grass").
- Terrain uses a quadtree walk per camera.
- Stage objects sit in a grid. ObjGrid_InsertObject (RVA 0x4C1830) puts large objects in higher grid levels; a radius above 128,000 units corrupts a cell list head.
- Stage occluders come from a `_COK` file. The loader checks the quad count against capacity.

### Cascade draw lists

Each culler coordinator holds eight draw lists, two sets of four. DrawList_Init (RVA 0x489550) allocates 0xD008 bytes per list and sets:

| Offset | Value | Meaning |
|---|---|---|
| +0x1020 / +0x1024 | 0 | mesh count of group 1 / group 2 |
| +0x1028 | 0x400 | mesh capacity; written here and never read |
| +0x1030 | block +8 | mesh array, 0x10 bytes per entry (0x400 entries = 0x4000 bytes) |
| +0x1038 | | model records (0x200 x 0x48 bytes, after the mesh array) |
| +0x1044 | 0x200 | model record capacity |
| +0x1048 / +0x1050 | 0 | start entry of group 1 / group 2 |
| +0x104C / +0x1054 | 0x400 | draw window of group 1 / group 2 (immediates at 0x489651 and 0x48965E) |

Only the constructor writes +0x1048..+0x1054. The sibling constructor 0xDE5F0 sets both windows to its own capacity.

Filling has no capacity test. 0x489680 adds a model record and tail-jumps to 0xE2790, which adds per-key counts and the group totals +0x1020 / +0x1024. 0xDE980 then places the entries by prefix sums: group 1 at [0, count1), group 2 at [count1, count1 + count2). The draw 0x489860 (reached only through the vtable) draws min(count1 - start1, window1) entries from the start of the array and min(count2 - start2, window2) entries from (start2 + count1), each through 0x489A50. The highest entry it reads is count1 + min(count2, window2) - 1, so the windows never read past what the fill wrote. In stock the 1024-entry array is the binding limit. More than 1024 meshes in both groups together are written past the mesh array into the model records that follow it, and then past the block, before a 1024-entry window can cut anything.

0x489A50 walks material runs. Per run it calls the material's vf +0x70 / +0x60 (activate), +0x80 (pass count) and +0xA0 / +0xB0 / +0x90 (pass begin, end, done). Per mesh it calls 0xE2F80 for state (call sites 0x489C02, 0x489D82, 0x489E83), which writes only the cull-mode token when it changes, then draws by mesh type +6: types 0, 2 and 4 through 0x4FFC40, type 1 through 0xDE460 and 0x4FF900, type 3 not at all. 0x4FFC40 writes the state of each submesh (vertex and index binds in 0x4FFE50, textures in 0x500C70, constant uploads) and then 0x4FFE50 emits one draw per range and decrements the submit countdown each time. Drawn meshes are therefore counted toward submits. Writes that are not counted: type-3 meshes, meshes whose 0x4FFC40 returns early, submeshes with no ranges, and material runs whose meshes are all skipped. Their bytes add up with no submit, and the draw window (1024 per group) is what bounds such a run.

### 2D layer

The UI is drawn after the 3D views from one global queue at RVA 0xBC4D18. Screens push ranges of `CPrim*` objects (sprite, quad, font, 3-slice, 9-slice, scissor), up to 0x3FF ranges per frame. The flush at RVA 0x1E6D90 sets the 2D state and calls each object's draw method. Every primitive stores its rectangle in 1280 x 720 virtual units and converts to pixels at draw time (see "Resolution and aspect").

### Fixed-size lists in the frame

| List | Size | Behaviour when full |
|---|---|---|
| Presentation model lists (ModelBlock_AddUnitModels, RVA 0xC0EB0) | 3 lists x 56 pointers | Later parts dropped silently |
| Point lights (Scene_UpdateLights, RVA 0xBC7A0) | 30 slots | Silent drop |
| Pose-command queues (appender RVA 0xB16F0) | 3 queues used, one record per posed model | Checks only the header; payload written past the end |
| 2D ranges | 0x3FF | Not traced |

## Shaders

### Shader container (`_S2G`)

Compiled shaders ship in `_S2G` containers. The parser at RVA 0x511660 (wrapper S2G_Load, RVA 0x512540) accepts `_S2G` with version "1000" to "4000", or `LHSK` version "7110".

| Version | Header size |
|---|---|
| 1000 | 0xDC |
| 2000 | 0xE8 |
| 3000 | 0xFC |
| 4000 | 0x118 |
| LHSK | 0xB8 |

The parser upgrades older headers in place by shifting every non-zero section offset by the size difference, so the body layout is the same for all versions. The header holds the magic, the version, the total size, a 32-byte name (for example `KTF-Lm` terrain lightmap), a sub-version string and a table of section offsets. It checks that total size equals the last offset plus the last size. The body is a permutation table plus the DXBC blobs (DXBC is the compiled D3D11 shader bytecode). Stage packs use version 3000; character packs use 4000. S2G_FindPermutation (RVA 0x5133E0) picks a blob for a set of options.

A new shader can ship as a stock-format `_S2G` holding compiled DXBC. No custom loader is needed.

### The shader library and the registry

The battle loading sequence (RVA 0x2D2AE0) fills the shader library with 157 (0x9D) slot entries representing 57 distinct names from the pointer table at RVA 0xAB53D0, through ShaderLib_SetSlotName (RVA 0x4FF730). Each name is stored as a hash:

- h = c0; then, per 3-character step: h += c0 x m x 0x1F, h += c1 x m x 0x3C1, m *= 0x745F, h += c2 x m (names up to 33 characters).

The slot names follow families. The 8 character families have 9 variants each (STD, STD-N, STD-NRi, STD-CNRi (cloth), STD-EfNRi, FSKN-N (skin), EYE-P (eyes), STD-EmNRi). Another 36 names occur twice each and 13 occur once each. For example, SHADOW and SDCTH occur twice, while SWATER, CNS and G1E occur once. Name parts: N normal map, Ri rim, C cloth, Ef / Em effect / emission, Lm lightmap, T0 / Tn / Te extra textures, B0 / B1 blend layers, TRBR / TRFR / TRLC / TRCP terrain, SM shadow map.

ShaderLib_BindSlot (RVA 0x500F30) puts a reference-counted shader object in the library's slot array at `lib+0x830 + slot x 8`. The library object is the same object as the view's model-view block. Slot 0x200 at lib+0x1830 is a per-pass override shader.

The shader registry block at RVA 0xBEDA00 has three parts:

| Offset | Contents |
|---|---|
| +0 | Library pointer |
| +8 | 164 (0xA4) u32 slot numbers; 0x9D means none |
| +0x298 | 164 shader object pointers |

ShaderReg_Add (RVA 0x466C50) takes the first free handle and binds it. It returns 0xA4 when all 164 handles are in use, and callers do not check. ShadowShaders_Load (RVA 0x467BC0) stores that value unchecked. A shader handle found by name is kept in one byte, so the registry can never exceed 255 entries even if it is enlarged.

### How a model's shaders are chosen and bound

ShaderLib_ResolveModelShaders (RVA 0x501110) matches each primitive's shader name against the library and writes a slot index 0..0x1FF into the primitive (+4), or -1 when the name is not registered. Six callers ignore the failure. A -1 later becomes a negative index into a per-layer histogram, and ShaderLib_DrawPairs reads `lib+0x830[-1]` and calls through it. Ported models must use registered shader names only.

ShaderLib_DrawPairs (RVA 0xE29C0), ModelObj_DrawPrimsByShader (RVA 0xDF7D0) and ClothModelObj_DrawPrimsByShader (RVA 0xDFFC0) draw (mesh, primitive) pairs. For each pair:

1. Shader slot = `lib+0x830 + ((primitive +0x2A + mesh +4) x lib+0x284C + lib+0x2850) x 8`. The stride and base select the pass.
2. Runs of pairs with the same shader are drawn together. The current shader is cached at lib+0x1840; the old one is ended (vf 0x70), the new one begun (vf 0x60).
3. For each pass (vf 0x80 count): begin pass (vf 0xA0), set constants and draw each primitive, commit (vf 0xB0), end (vf 0x90).

The cloth variant differs only in its final draw call, which also applies the rim-light preset.

Shader_BindBattleSet (RVA 0xBED10) re-binds the loaded character shaders to their library slots before the character pass. It binds 73 shaders, or a reduced set of 13 in one online mode.

Shader_CreatePasses (RVA 0x50E100) creates the per-pass vertex and pixel stage objects and links their constant tables. Shader stages are numbered 0..5 = VS, PS, HS, DS, GS, CS.

ShaderConst_Emit (RVA 0x51CB30) writes a constant upload into the command buffer: packet 0x10003E for the vertex stage and 0x10003F for the pixel stage, each with register, count and count x 16 bytes. The count is capped by the register's declared size.

SceneConstants_GetOrCreate (RVA 0x51B260) creates the shared constant set singleton at RVA 0xBBF360 (0x90D0 bytes) once. It holds identity matrices, the projection term `1 / tan(fov x 0.5)`, and constant buffers bound by slot: slot 0 is 0x6000 bytes, and other slots are 0x20 to 0x150 bytes.

RenderCtx_BuildSamplerSlots (RVA 0xE7350) fills 16 sampler-name slots for the current shader:

| Slots | Names |
|---|---|
| 0 .. n-1 | `sStage0` .. `sStage7` |
| n + 1 | `sSpMap`, when a shader flag is set |
| after those | `sShadow`, `sShadow2` .. `sShadow4` when shadows are on |
| next | `sJitter`, when a shadow flag bit is set |

The stage shader classes and their builders:

| Shader classes | Built by |
|---|---|
| CStandardShader, CCurvatureSkinShader, CCurvatureSkinAddRimShader, CActOcShader, CTwinkleEyeShader (characters) | Shader_CreateFromS2G (RVA 0xB9A50) |
| CShadowMapShader | RVA 0xE2240 |
| CStreamWaterShader, CTreeShader, CGrassShader, CConstantColorShader, CBlendMapTerrainShader_Old, CWriteDepthShader, CGeneralShader | StageShaders_Create (RVA 0x4D6020), from per-map pack 12337 (three `_S2G` files) |
| CSkyPlane, CStarShader, CCloudPlaneShader, CCloudParticleShader | RVA 0x4B8760 |
| CKTGLEffectShader | EffectShader_Create (RVA 0x2AAAA0), from RVA 0x296AE0 |

## Character shader inputs

CharShaders_Load (RVA 0xB7710) loads one shader pack: archive id 0x2C0D for battle, 0x2C0E for battle in split screen, 0x2C0F for the Gallery. A pack is a u32 count plus (offset, size) entries, each a compiled `_S2G` version 4000 shader. The two battle packs each have 67 entries and the Gallery pack has 13. Each descriptor spans 24 bytes. The cursor selected at 0xB780D..0xB781E points to the slot key at RVA 0xAB75F0 (battle) or 0xAB74B0 (Gallery). Relative to that cursor, the handle output pointer is at −0x10, the shader output pointer at −8 and the type at +4 (0xB7899..0xB78B6). The first complete rows therefore begin at 0xAB75E0 and 0xAB74A0. The slot key is an index into the 157 slot names. The type picks the class: 0 CStandardShader, 1 CCurvatureSkinShader, 2 CCurvatureSkinAddRimShader, 3 CActOcShader, 4 CTwinkleEyeShader. CharShaders_Free (RVA 0xB7BF0) releases them.

The three packs contain 147 vertex and 294 pixel shader blobs. The resource declarations in the DXBC RDEF chunks show that register numbers vary by permutation. The channels below come from 2,832 sample instructions, applying each destination mask to the texture swizzle. A shader can sample the same resource more than once.

| Slot | Name | Channels read | Contents |
|---|---|---|---|
| t0 | `sStage0` | rgba | Albedo; alpha is the specular mask and opacity, through the material constant `vSAMap` |
| t1 | `sShadow` | r | Shadow map |
| t1, t2 or t3 | `sNMap` | rgb | Normal map |
| t1..t4 | `sLit` | rgb | Lighting lookup |
| t1 or t2 | `sEmi`, `sEnv`, `sTwinkle` | rgb | Emission, environment and eye-twinkle maps |
| t2 or t3 | `sLUT` | rgb | Lookup map |

All 242 observed `sNMap` samples select RGB. For example, the Gallery has 14 pixel shaders binding this map at t1 and eight at t2. None of its 26 pixel shaders declares `sShadow` or `sLit`. An RGB-only sample does not establish what the alpha channel contains.

Engine-side constants on the character shaders:

| Constant | Set by | Contents |
|---|---|---|
| `cRim` | RimLight_Set (RVA 0xBFAC0) on six character shader objects | Rim colour and pulsed intensity |
| `rmScale`, `rmSharp` | Shaders_SetRimParams (RVA 0xBF790) on up to 28 shader objects | Scene-wide rim scale and sharpness |
| `ParamVs` | Shaders_SetParamVs (RVA 0xBFCC0) on 10 character shaders | (0.5, k, 1.0, f), f set by split-screen mode |
| `mL2W` | per draw | Joint matrices, 32 x float3x4 in `$Globals` |

The rim presets are a table at RVA 0xA5B9A0: 20 entries of 0x18 bytes (colour r, g, b; intensity low; intensity high; period in frames). Intensity = low + (high - low) x (cos(2 pi phase / period) + 1) / 2. RimLight_Blend (RVA 0xBB980) blends two presets; RimLight_Apply (RVA 0x3DBC0) re-sends only when the preset changes, pulses, is forced or is blending.

Lighting comes from three places:
- Scene_UpdateLights (RVA 0xBC7A0) restores a stock default light when a timed light runs out: direction (-0.22, -0.53, -0.82), colour (1.195, 1.165, 1.016, 1.0).
- ModelView_UpdateLights3 (RVA 0xAC070) turns three character lights each frame so they follow the player relative to the camera.
- World_ResetLightSets (RVA 0xAC430) writes three identical light sets with direction (-0.53, -0.147, -0.835) and two 45-degree angles.

Shader accessories attach extra inputs, and each needs certain keys or the shader is not created: EnvMap needs MapType, Reflection, Transform and RGBS; NormalMap needs Mirror, TexCoord, SpecularMap and Compress; Rim needs Target; EmiMap needs none.

Skinning limits:
- Shader_SetJointCount (RVA 0x50C310) clamps the joint count to the record's maxJoints. Every stock character shader has one record with maxJoints 32. Joints 33 to 40 read the next constants and 41 or more read past the buffer.
- ModelMesh_BindJointPalette (RVA 0x500410) takes the palette count from the file and never checks it against the 0x6000-byte block, which holds 512 matrices.
- ConstSet_SetSkinWeightCount (RVA 0x50CF40) indexes 8-row tables by the weight count, so a vertex can carry at most 7 weights.

## Post effects

PostFx_Init (RVA 0x2A7960) sets up the post-effect object (RVA 0xBC8060 holds its pointer) at boot. It gives it a 0x32000-byte (200 KB) heap and a parameter list with "Type" = 3 and "Exposure" = 1, and sets these defaults:

| Field | Default |
|---|---|
| +0x144, +0x148 | 0.18 (middle-grey key) |
| +0x1E8 | 2.2 |
| +0x140 | 15.0 |
| +0x14C | 0.85 |
| +0x150 | 1.0 |
| +0x154 | 0.15 |

The post-effect library is a ktgl manager singleton at RVA 0xBC10D0 (PostFx_GetManager, RVA 0x648350). The set-up routine at RVA 0x284BB0 loads the passes. PostFx_LoadPass (RVA 0x648250) builds a pass object from a `_SPK` shader pack, binds its inputs (PostFx_BindPassResources, RVA 0x648800) and loads its pixel shaders (RVA 0x6484D0). Render targets live in a slot pool of 3 fixed plus 32 pooled entries; the set-up routine sets the pooled count to 0x20. PostFx_CreateRenderTarget (RVA 0x6491F0) creates a target and registers it in the pool.

The pass types (functors) seen in the library are MGF (a 5-level chain), DOFMerge, MRT, BrightnessAndContrast, ImageBasedColorCorrect, lens ghost, star, anamorphic star and hex depth of field. PostFx_StarFilterSetup (RVA 0x64F4B0) reads STAR_PARAM_LINE_NUM, STAR_PARAM_LENGTH, STAR_PARAM_ATTENUATION and STAR_PARAM_INCLINATION and builds the star line directions and weights with atanf (RVA 0x752DC4) and powf (RVA 0x752FC0).

PostFx_RunViewPass (RVA 0x285E60) runs the view's post pass. The variant per view is either depth of field or the default:

| Variant | Constants |
|---|---|
| 1 (depth of field) | `fEyeToAtLength` (eye-to-target distance, or the focus value when above 0), `fAperture`, `fNear` |
| other | `vViewInfo` = (2 tan(fov/2) x aspect, tan(fov/2) x k, near / (far - near), near x far / (near - far)); `matV2W_1`..`_4` (view-to-world rows); height fog `HFOG_hfogParams`, `HFOG_hfogColor` when enabled |
| both | `vUVOffset` = viewport rectangle / screen size, `fFlareWeight`, `fFlareThreshold` |

PostFx_SetLightShaftParams (RVA 0x285B10) sets `vLightViewPos` (the light projected to the screen, z capped at 0.995) and `vLightShaftPower` (colour x |dot(view direction, light direction)|^3), so light shafts are strongest when looking along the light. Bloom_SetWeight (RVA 0x286300) writes `fBloomWeight` into four parameter tables. ToneMap_SetExposure (RVA 0x2A8460) stores and sends the exposure values.

Reloading the passes: 0x2A7BE0, with rcx the post-effect object ([0xBC8060]), runs the set-up 0x284BB0 and PostFx_LoadPass again, which re-sizes the root targets from device +0x3078 / +0x307C. Stock calls it at battle setup (0x1C49C0), in the event and Gallery loop (0x2D5740) and in camp (CWBCastleFrame vf12 0x45A700, inside the critical section at [0xC07470] +0x10). A renderer that changes resolution in game could call it after ResizeBuffers under that lock; whether that is safe mid-frame is untested.

Post-effect target sizes follow two rules:
- Root targets are sized once, at pass load, from the render size at dev+0x3078 / +0x307C. Nothing re-sizes them afterwards. The MGF chain, the depth-of-field weight textures (`texWeight`) and the star and anamorphic work targets are created at load.
- Work targets re-created per run follow their reference target. PostFx_DrawOrDefer (RVA 0x6507B0) and its sibling (RVA 0x6510E0) re-create pass work targets each time their slot runs, with size and format copied from the reference target (+0x40 width, +0x42 height, +0x46 format), not from the device.

The device render size is re-read every frame only for the fallback output viewport and for the depth-of-field pass height (RVA 0x64CA10). PostFx_SetViewportParams (RVA 0x653E10) recomputes its scale constants from the current pass view size on each upload. After a resolution change without a pass reload, viewports take the new size while the load-time targets keep the old one.

## Shadows

Shadows use a cascaded shadow map (CSM: the view is cut into depth slices and each slice gets its own part of one shadow texture). ActorCullCoord_Init (RVA 0x4673E0) creates it on a 2048 x 4096 depth texture (Battle_CreateTarget2kx4k, RVA 0x4687E0; ktgl format code 0x4F, 1 mip) with 2 cascades. The shadow texture is bound on sampler slot 15.

| Item | Function | Notes |
|---|---|---|
| CSM object | ShadowCuller_Ctor (RVA 0x529DA0) | vtable RVA 0x7866E0, 0xD30 bytes |
| Cascade fit | Shadow_FitCascadeMatrix (RVA 0x535240) | Light-view basis from the light direction; frustum slice corners from tan(fov x 0.5); keeps points inside each cascade's bounding sphere; picks another up vector when the light is near vertical; snaps the result |
| Directional cascades | Shadow_FitDirCascades (RVA 0x537A70) | Shadow camera kind +0x390: 1 directional, 2 point, 3 spot |
| Cascade viewports | Shadow_LayoutCascadeViewports (RVA 0x52AEF0) | Places each cascade inside the 2048 x 4096 texture |
| Shadow shaders | ShadowShaders_Load (RVA 0x467BC0) | 12 CShadowMapShader objects from archive 12911, registry keys 84..95 |
| Caster draw lists | DrawList_Init (RVA 0x489550) | One 1024-entry mesh array shared by both groups, draw window 1024 per group; see "Cascade draw lists" |
| Cascade view | RVA 0x56CD60 | No cascade-count bound; more than 4 overwrites fields after the array |

The default shadow light comes from World_ResetLightSets: direction (-0.53, -0.147, -0.835), with values 0.03, 3e-5, 3e-5 and 2,250,000 and two angles of pi / 4 after it.

## Sky and grass

### Sky

The sky shaders (sky plane, star field, cloud plane, cloud particles) are built at RVA 0x4B8760. SkyShader_Load (RVA 0x4B9900) loads one shader from a resource blob and reads its parameter floats. The ktgl sky renderer has an atmosphere plane, 2 cloud planes, a star field and cloud particles with a UV atlas; the dome is a DVS mesh read by DvsFile_Load (RVA 0x56D070), which checks its read lengths. View_DrawStageSky (RVA 0x4CF030) draws it per view when the stage renderer has a sky. StarShader_UpdateConstants (RVA 0x5719B0) computes the twinkle each frame from a polynomial sine. The sky pack is loaded only for map ids below 0x30.

### Grass and the instanced field

Per-map file 12411 (archive id 0x307B) holds a parameter block and a G1T texture. The stage loader (RVA 0x4D7010) loads it only when the stage header flag (+0x2C) is set and split screen is off. Field12411_Build (RVA 0x4D0280) builds a 0x4E0-byte field object with 1024 instances and a 0x200000-byte budget (halved in split screen).

GrassField_Update (RVA 0x579C70) runs every frame:

1. Takes and clears the 32 per-kind instance lists.
2. Updates each patch.
3. Walks the grid cells inside the view bounds, reading each cell's kind byte and height.
4. Keeps the cells that pass the six frustum planes.

Each patch fills its instances with GrassPatch_GenerateCpu (RVA 0x578250) or GrassPatch_GenerateGpu (RVA 0x578AD0). A patch regenerates only when its cell changes. It re-seeds a shared LCG (linear congruential random generator, x = x x 0x10DCD + 1) from the patch seed so the same cell always scatters the same way. Patches stop past a distance limit.

StageLight_Init (RVA 0x4CD980) creates five wind objects in a 1 MB arena: two gust generators, one wave and two per-view sway objects. The grass and tree shaders share the constant `g_vWindCurrentDir`.

| Limit | Value | Past it |
|---|---|---|
| Grass kinds | 32 | GrassField_AddKind (RVA 0x5796F0) returns 0, which is also the id of kind slot 31: a 33rd kind merges into 31, and id-0 cells are never drawn |
| Items per kind | 32 | Overruns a 32-entry stack array (security-cookie abort); above 75 also overflows the 0x130-byte patch object |
| Kind count in file 12411 | indexes a 256-byte stack array | No bound check |

## The movie player's Direct3D 9Ex device

Movies decode on their own Direct3D 9Ex device. Movie_CreatePlayer (RVA 0x6A2240) builds one of two players: kind 0 is a DirectShow player that adds a VMR9 renderer filter named "KTGL_VMR9"; kind 1 is a Media Foundation player that decodes with DXVA2.

MfMovie_Init (RVA 0x6A4A50) starts Media Foundation, keeps a reference to the ktgl device, creates a Direct3D 9Ex device through MfMovie_CreateD3D9ExDevice (RVA 0x6A4B40), and starts the clock thread. The ring of display textures is at most 4 (stock 2). The D3D9Ex device is created like this:

1. Direct3DCreate9Ex.
2. Back-buffer width, height and window from the D3D11 swap chain's description.
3. Finds the D3D9 adapter whose LUID matches the D3D11 adapter (0 if none).
4. CreateDeviceEx with hardware vertex processing and multithreaded flags (0x44), X8R8G8B8, windowed.
5. SetMaximumFrameLatency(1).

MfPlayer_OpenFile (RVA 0x6A4EF0) creates a lockable shared D3D9 render target at the video size and opens it in D3D11 with OpenSharedResource. MfPlayer_BltVideoSample (RVA 0x6A5620) blits each decoded sample through the DXVA2 video processor into that target. The DirectShow path does the same through a VMR9 surface allocator (surface count clamped to 16) and copies into one of four ring textures.

The D3D9Ex device is sized once, in MfMovie_Init, and nothing re-creates it on a resolution change. Movie files start with an `SV1G` header read by MovieSource_ReadHeader (RVA 0x6A23C0). At 21:9 and 32:9 the movie picture stretches to fill the window, with no pillarbox.

## Resolution and aspect

### The nine resolution slots

The game knows nine 16:9 resolutions. VideoSettings_Get (RVA 0x27A9F0) returns a static settings block; +0x10 is the resolution index, default 6 (1920 x 1080).

| Index | 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 |
|---|---|---|---|---|---|---|---|---|---|
| Width (table RVA 0xAC9D38) | 640 | 800 | 1024 | 1280 | 1366 | 1600 | 1920 | 2560 | 3840 |
| Height (function RVA 0x27AB00) | 360 | 450 | 576 | 720 | 768 | 900 | 1080 | 1440 | 2160 |

Out of range, the width reads give 1280 and the height function gives 720. Every width read is an inlined `index < 9 ? table[index] : 1280`. There are 2,204 code references to the table in 398 functions, about 1,100 read sites, each with its own `9` and its own table address. The height function has 879 call sites. Unrelated data follows the table, so it cannot grow in place. The menu labels are text ids 16..24 from the table at RVA 0xAD3A18, and another option's ids follow that table directly.

The index is stored as the `Resolution` DWORD (with `WindowMode`) under `HKCU\Software\KoeiTecmo\WARRIORS OROCHI 3 Ultimate\Graphic Setting`. The reader (RVA 0x27AB60) turns a value above 8 into 6; the writer is at RVA 0x27B650.

### Render size, output size and letterboxing

The engine keeps two sizes:
- Render size: the resolution slot. Display_RecreateDevice (RVA 0x279BF0) passes {table width, slot height} to Device_CreateD3D11, which stores it at dev+0x3078 / +0x307C.
- Output size: filled by Window_ApplyDisplayMode (RVA 0x279EB0) at app+0x15C / +0x160 and stored at dev+0x3054 / +0x3058.

Window_ApplyDisplayMode depends on the display mode (app+0x350):

| Mode | Window style | Output size |
|---|---|---|
| 0 windowed | 0x10CA0000, ex-style 0x200 | The slot size. If the slot does not fit the monitor, the index steps down until it fits and is written back to the settings |
| 1 borderless | 0x10020000 | The monitor's full rectangle |
| 2 fullscreen | 0x10080000 | The monitor's full rectangle |

When render and output sizes differ, Present_LetterboxBlit (RVA 0x544690) copies the render-size target into the swap chain at the render aspect:
- Output narrower than the render aspect: top and bottom bars of (outH - outW / (rW / rH)) x 0.5.
- Otherwise: left and right bars of (outW - outH x rW / rH) x 0.5.

It applies ceilf to the offset and fills the bars with black only when dev+0x3110 is set; Display_RecreateDevice sets it after every mode apply. So in borderless or fullscreen, any slot whose aspect differs from the monitor's gets bars. Windowed mode never does.

The same mode-apply path runs at boot and on every change. Display_ApplyMode (RVA 0x279460) and Display_Reset (RVA 0x278F70) call Window_ApplyDisplayMode, then Display_RecreateDevice. Both then flush, unbind all 32 texture slots and both render targets, clear to black, and set the viewport to the slot size. If a fullscreen reset fails, Display_RecreateDevice falls back to windowed and retries once.

The availability check (RVA 0x27A570) uses a 9-entry list built by RVA 0x278D80 from the table sizes and the window's monitor. Fullscreen accepts only an exact table size the monitor can show; windowed and borderless accept any size that fits. DXGI_FindDisplayMode (RVA 0x278B40) checks only adapter 0, output 0.

### 3D view: Hor+

Cam_InitViewProjection (RVA 0x468FB0) sets the viewport to {0, 0, table width, slot height}. Its default parameter block at RVA 0xAE1A30 is {35.0, 64.0, 80000.0, 0, 0.85, -0.25711, -0.45711, 0}: 35-degree FOV, near 64, far 80000. The block's 0.5625 aspect term is used only when the parameter pointer is NULL, and no caller passes NULL. All 10 live callers write their own width and height.

The projection at RVA 0x4FEA60 builds `m[5] = 1 / tan(fov / 2)` and `m[0] = m[5] / aspect`, so the FOV is vertical. The battle view (RVA 0x2ABFC0) sets aspect = width / height through RVA 0x4FEE40, and FOV is set through RVA 0x4FEEC0. The view is Hor+. A broader screen shows more scene at the sides with the same vertical framing.

| Aspect | Horizontal FOV at 35 degrees vertical |
|---|---|
| 16:9 | 58.6 degrees |
| 21:9 | 73.5 degrees |
| 32:9 | 96.5 degrees |

The split-screen view (RVA 0x2AE560) uses width / (height x 0.5).

### Effect-layer views: fixed 16:9

Fx_BattleStart (RVA 0x295550) seeds four effect-layer cameras at fx +0x850B0 + i x 0x1F0 through RVA 0x4FE9C0: fov +0x148 = 0.5236 (30 degrees), near +0x140 = 1.0, far +0x144 = 100000 and aspect +0x14C = 1.7778 (16:9, from RVA 0xADFAF0). The seed calls the camera update (RVA 0x4FE460), which builds the view matrix (+0x40), the projection from fov and aspect (+0xC0, aspect read at RVA 0x4FE805) and the view-projection (+0x100).

RVA 0x29CE00 attaches an effect to view[layer - 1] (layers 1-4). RVA 0x29CFD0 instead stores a caller camera at fx +0x85868 + layer x 8, and the draw path (RVA 0x29BFF6) uses that camera when one is set and the fixed view otherwise. It passes the camera to RVA 0x4FF3D0, which copies 0x150 bytes, matrices included, into its context (+0x2860) and publishes it as the current camera without rebuilding the projection. Nothing writes a view's aspect after the seed (displacement scan of fx +0x850B0..+0x85870). Effects started without a camera of their own are therefore drawn with a 16:9 projection on any screen; at 21:9 they stretch. The only stock caller of both attach routines is RVA 0x2AE560 (layers 1 and 2, effect ids 0x4F2, 0x4F8, 0x4F4 / 0x4F9 and 0x55B / 0x43F).

### What reads the slot instead of the device

Most size readers use the slot table, not the device render size:

| Reader | Behaviour |
|---|---|
| 2D layer | x scaled by width / 1280, y by height / 720, at draw time. The whole UI stretches to any aspect |
| Static scale initialisers (9 of them) | Compute width / 1280 x k once, before the registry is read, while the settings block still holds slot 6. They are 1920-based for every slot |
| Scene draw pass (RVA 0xBDD30) | Sets a hard-coded 1280 x 720 rectangle (1280 x 360 in split screen) before its draws |
| Ui_CreateScreenTargets (RVA 0x211820) | Three screen targets at the slot size, re-created on device re-create |
| Minimap | Fixed 512 x 512 target, composited by the 2D layer |
| Duel cards | Fixed 420 x 570 and 132 x 180 targets |
| Post-effect root targets | Device render size at pass load only |
| Movie D3D9Ex device | Swap-chain size at movie-player init only |

### Display change crash

A stock crash: when Windows sends WM_DISPLAYCHANGE (WndProc 0x2778E4, then Display_Reset 0x278F70) at a moment the monitor cannot be enumerated, for example after the PC has idled long enough to sleep the display, the swap-chain re-create (0x543470) fails and frees the device's query ring (+0x3200). The per-frame renderer 0x5429A0 keeps reading it and faults at 0x5429F4. It happens in windowed mode with or without the mod.

The path in full: WndProc 0x2778DF, Display_Reset 0x278F70, the slot pick 0x279EB0, 0x279BF0, then 0x543470. 0x543470 does not create a new device. It runs 0x544400, which frees the query ring (+0x3200), the render targets (+0x30E8..+0x3108) and the internal shaders, and then calls ResizeTarget, ResizeBuffers and SetFullscreenState on the existing swap chain before rebuilding them. Every failure exit leaves those fields null, and the error code is dropped (device +0x2F40 stays 0). A recorded crash failed inside ResizeBuffers (call at 0x5439FC) with the swap chain and device still alive. On failure, 0x279BF0 also releases one reference each on the device and on the global at 0xBBF7E0.

The game has no retry and no device-lost handling: it ignores Present's result (0x5432DE), and WM_SIZE, WM_ACTIVATE and WM_ACTIVATEAPP re-create nothing. Only a later WM_DISPLAYCHANGE, or the main loop's pending-apply check (0x2E1766 / 0x2E1784, app +0x35C != 9), runs the path again. Guarding the query-ring readers 0x539C40 and 0x5429A0 alone moves the fault one frame on, to BeginFrame 0x546ECA (a write through the null +0x30E8). A fix also has to make BeginFrame 0x546E50 return 0 while +0x30E8 is null (the main loop already skips the frame then) and has to re-run the path to bring the picture back.

## Hard limits

| Limit | Value | What breaks past it |
|---|---|---|
| Command buffer | 8 MiB, 256 KiB headroom, submit every 32 draws | Commands written between two submits beyond 256 KiB run past the buffer end; the render thread replays them unchecked |
| Command ring | 128 blocks | Submitter spins until the render thread frees one |
| Shader registry | 164 handles | ShaderReg_Add returns 0xA4 and callers store it unchecked |
| Shader handle | 1 byte | No more than 255 registry entries even if the registry grows |
| Shader library slot names | 157 | Fixed table |
| Unregistered shader name | slot -1 | Negative index and a call through a bad pointer at draw time |
| Joints per shader record | 32 | 33 to 40 read the next constants; 41 or more read past the constant buffer |
| Bone palette | 512 matrices (0x6000 bytes) | File count not checked against the block |
| Skin weights per vertex | 7 | 8-row tables indexed past the end |
| Vertex streams per mesh | 8 | Stream layout copied into a 32-byte stack array unbounded |
| Input-layout elements | 32 | InputLayout_FindOrCreate returns NULL |
| Repeated (semantic, index) pairs | must not repeat | InputLayout_GetOrCreateVariant (RVA 0x55AD60) overruns its 32-entry stack array |
| Effect-shader constants | below 32 KB | Register bitsets on the stack overflow (cookie abort) |
| Lights per shader-set slot | 32 | ShaderSet_UploadLights (RVA 0x516420) builds them in a 32-vec4 stack buffer |
| Material parameter count | at most the shader's declared count | ShaderParams_Write (RVA 0x5043E0) overruns the next parameter and the heap block |
| Cbuffer binding | every cbuffer bound | An unbound cbuffer keeps bind point -1 and Device_ClaimCBufferSlot (RVA 0x539B80) writes outside its table |
| Billboard accessory Type | 0..14 | Missing Type indexes a 15-entry size table with 0xFFFFFFFF |
| Texture-animation columns / rows | whole numbers >= 1, or all zero | Integer divide by zero every draw (RVA 0x524AA0) |
| Compute shaders through decorators | not supported | ShaderSet_SetCSObject (RVA 0x50F620) compares against absolute address 0 |
| Render targets per pass | 8 | Stack arrays overrun |
| Post-effect MRT count | 4 | More overruns a 3-slot stack list; above 8 is refused |
| Post-effect pass targets | 4 per pass | Stack list and slot fields overrun |
| Cascade draw list meshes | 1024 in both groups together (mesh array, +0x1028 never read) | No bound at the fill (0xE2790, 0xDE980): entries are written past the array into the model records and past the 0xD008-byte block |
| Shadow cascades in the cascade view | 4 | Fields after the array overwritten |
| Point lights | 30 | Silent drop |
| Presentation model lists | 3 x 56 | Silent drop |
| Grass kinds | 32 | 33rd merges into slot 31 |
| Grass items per kind | 32 | Stack overrun |
| Resolution slots | 9 | Index 9 or more reads 1280 x 720 at every site |
| Effect-layer view aspect | 16:9, baked at battle start | Effects drawn through the four fixed views keep a 16:9 projection; on 21:9 and other non-16:9 screens they stretch |

## Unknown / unproven

- **Open:** display change crash: the ResizeBuffers error code (so whether the device was removed), the reference count of the 0xBBF7E0 global, five other BeginFrame callers not fully read, and whether Windows sends a second WM_DISPLAYCHANGE when the monitor returns.

- **Settled:** 0x568E60 is the 3 MB job arena of CStgShadowSceneCoordinator (0x4673E0), and its 4 views are the shadow cascades. The job layout is sized from the cap (stock 0x200, set at 0x467791 / 0x4677BF). The workers 0x56C1A0 / 0x56C6A0 never check the cap; the guards sit at registration (0xBE30E, 0x4C6630). Player weapon parts from 0xBE000 skip the guard. Nothing checks the cascade count of 4.
- **Settled:** stock skinned shaders declare at most 32 bones (mL2W float4[96]), and the palette is uploaded again only when it changes (0x500410).
- **Settled:** op 0x34 is an immediate-mode vertex draw: word 0 = 0x34 | topology << 16 | stride << 24, +4 the vertex count, vertices inline, padded to 4 (handler 0x545BA0, table entry 0x78AC70). The executor 0x54FBF0 needs (count x stride + 0x17) / 0x18 units; above the context's capacity (ctx +0x2A18) the draw is skipped silently, otherwise it copies into a ring vertex buffer (cursor ctx +0x2A30, Map DISCARD on wrap, NO_OVERWRITE otherwise) and draws. The 2D batch ops 0x54EF30 / 0x54F220 / 0x54F7F0 share the ring. The executing context (0x53AD30, init 0x5549F0) takes its capacity from the descriptor dword 0x400 at 0xE0235C (set at 0x277F66), so the ring is 0x6000 bytes and one op holds at most 0x6000 / stride vertices: 1024 at stride 0x18, 1536 at 0x10, 2048 at 0xC. The recording context (init 0x548EE0) has no ring. count x stride is a 32-bit product and can wrap, which matters only if a mod emits the op. No stock code emits it: no 0x34 op word appears in any of the 253 functions that use the command cursor +0x2B58 (code outside .pdata not covered).
- **Settled:** a resize (0x278F70 to 0x279BF0 to ResizeBuffers) does not rebuild the post-effect targets (0x648250). They are rebuilt at the next battle or stage start, Gallery stop or camp set-up.
- **Settled:** all 106 render opcodes are named (per-opcode table on the research copy). Mapped here: 0x00 frame begin, 0x01 frame end, 0x02 / 0x03 push / pop a render-target set, 0x0D / 0x0E set VS / PS, 0x0F to 0x12 set GS / HS / DS / CS (stage order VS, HS, DS, GS, PS, CS; thunk tables 0x78AEF0 / 0x78AF20 / 0x78AF50), 0x28 / 0x29 set vertex / index buffers, 0x2C map / unmap, 0x2D to 0x33 and 0x66 draws, 0x34 draw with inline vertices, 0x37 Dispatch, 0x3E to 0x43 a stage-indexed helper (0x547CF0), 0x49 the sprite quad (vertex z from sprite +0x48) and 0x4A to 0x4E the other 2D batch emitters, 0x54 a debug marker (0xBBBBBBBB) and 0x57 skip. State ops do not call D3D directly: they write packed keys and dirty bits at device +0x289C (1 raster +0x2790, 2 blend +0x2798, 4 depth-stencil +0x27C8, 8 input layout), and 0x553A50 applies them before each draw, so a renderer hook that overrides state must act there or after it. Device +0x2A98, written by ops 0x35 / 0x36, has no reader found.
- **Settled:** the lighting preset comes from file 12040 + m through 0x4CDEB0 (table +0xC for modes 0x130-0x134 and 0x145-0x147, else +4). 0x4CA870 copies 6 presets to 0xBC82F0 + k x 0x440; the live copy is 2 x 0x8A0 per player. Fields include three light colours and directions, the shadow light direction, a box, and post values: vColorScale +0x2A0, vSaturationScale +0x2B0, fMiddleGray +0x2F4, vExposureRange +0x2F8, fGamma +0x300, fThreshold +0x304, fBloomWeight +0x308, fBrightScale +0x31C.
- **Settled:** GpuTimer_EndFrame never waits in practice: 0 Sleep(0) hits in 60 s of a crowded battle.
- **Settled:** the terrain upload. 0x4CF030 calls terrain vf11 (+0x58) on [[0xBC82C8] +0x60] with the view's cull object. The terrain object (vtable 0xA3C0B8) is built by the stage loader 0x4D7010 -> 0x658870 (magic 'KFTK') -> 0x658940; vf11 0x658ED0 binds texture sets and runs the chunk loop 0x657D60, vf12 0x6591A0 runs the twin loop 0x6577E0, and 0x659CA0 fills the visible list (count +0x1D4, 0x18-byte entries at +0x1F8). Per chunk, the terrain shader interface (vtables 0xADCFC8 / 0xA3C040) runs 0x4DDEA0 (world matrix through 0xE5F30 / 0xE5E00; slot 0 = (t, rec[0], t, rec[1]), slot 4 = rec[8..11], slot 8 = rec[4..7], rec being the chunk's 0x30-byte record), 0x4DDB70 (slot 1), 0x4DD750 (material, textures, slots 6 / 7 through 0xE77F0) and 0x4DD630 (raster state), then shader vf24 and the op 0x2E draw. CBlendMapTerrainShader_Old (vtable 0xADD018) vf12 0x656650 writes scene slot 0 and its own slot 9 (a 3-row matrix); vf24 0x656B20 binds textures, its own slots 2 / 3 / 10 and the lights (0x5174E0 or 0x516420), then calls 0x50A180 -> 0x50A500 (texture binds, op 0x1E) -> 0x5162D0, which flushes the dirty groups at set +0x68..+0x88 and +0x98..+0xB8 through 0x503C30 / 0x503AA0. The old "slots 3 to 9" are bits 3-9 of the shared light group [set +0x78], lights for every shader, not terrain constants. The GPU buffers are built once at load: vertex buffer 0x659B30 dispatches through slot +8 at 0x659B60, index buffer 0x6599D0 through slot +0x10 at 0x659A1D. Tables at 0xA3C0A0 and 0xA3C130 both resolve these slots to 0x65A3E0 (calls 0x540BF0) and 0x65A0A0 (calls 0x53C200), respectively. Other load helpers include, input layout 0x659AD0, textures through 0x53FBC0. Still open: the HLSL constant name of each slot.
