# Engine limits

This table collects hard limits from the system pages. Addresses are RVAs (offsets from the start of the loaded exe). Reference version: WO3U PC (Steam, 11 December 2026 capture). The system page for each row explains the limit in context.

| System | Limit | Value | Address (RVA) | What breaks past it |
|---|---|---|---|---|
| engine heaps | double free | not detected | inner free 0x568BC0 | freeing a block twice corrupts the free list |
| engine memory | engine globals block | 0x18100000 bytes | 0x278100 | allocation returns NULL; failure notifier at 0xBBF7F0 is ignored |
| Gauntlet tactics | parts of file 14283 | 0xA600 and 0x1100 bytes | GauntletTactics_Load 0x2643A0 | larger part overflows game data |
| file system | open files / requests | 64 / 64 | config 0xAE1870 | 65th open returns an error |
| file system | path length | 0x400 characters (roots 1023) | file system 0x55F2F0..0x563640 | longer roots copied unchecked |
| Gauntlet files | rows in 14284 / 14291 / 14285 | 160 / 200 / 100 | Gauntlet_LoadTables 0x266540 | short file over-read; extra rows ignored |
| archives | file ids | 36,200 (0x8D68) | merged index 0xE28CC8; File_LoadById 0x2DDCD0 | id refused, load fails; more ids need a larger table and patches to File_LoadIndex, File_LoadById and the weapon-pack loader 0x5B410 |
| archives | negative file id | not refused | File_LoadById 0x2DDD11 (signed test) | reads before the merged table |
| archives | reader slots | 8 (000-003 plus language archives) | 0xE282C0 | no slot for another archive |
| archives | index file length | 0x8D68 x 0x20 bytes | File_LoadIndex 0x2DD9C0 | a short index is read past its heap block; garbage records merged |
| archives | compressed chunk size | 1 byte to 512 KiB for totals ≤ 1 MiB, otherwise 1 byte to 1 MiB | 0x2DD4FE..0x2DD544 | zero chunk size or zero chunks per block causes division by zero |
| archives | compressed chunk count | 509 (fits the 0x800-byte header) | File_ReadCompressed 0x2DD440 | reads past the header buffer |
| archives | compressed total size | must equal index size | File_ReadCompressed 0x2DD440 | heap overflow of the destination buffer |
| archives | zlib chunk length | scratch buffer size | 0x55C5A0 | input pointer NULL, read from address 0 |
| archives | missing or short entry | none | plain reader 0x2DCF60 | retries forever (hang) |
| copy protection | .bind and stub header bytes | unchanged | 0xFAC000..0xFDE718 | checksum fails, process terminated (code Q) |
| copy protection | debugger at start | none | unpacker 0xFAC3D0 | process terminated (code T) |
| online | leaderboard detail ints | 64 | 0x6B7CE0 | only Steam's own cap protects the 0x40-int buffer |
| online | ranking rows | 100 | TusMgr_EnumStep 0x27FCA0 | rows past 100 ignored |
| online | invasion data buffer | 0x944 bytes | 0xE27020 (filled by 0x27DEB0) | size comes from the request; every share record the game builds is exactly 0x944 bytes, so only a foreign size could overflow toward 0xE27A20 |
| online | TUS browse list | 300 x 0x40 | CTusManager +0x12588 (TusStorage_Sync 0x27EFB0) | stock bug: the cap is tested before each group of up to 3 records, so records 300-301 overwrite the count at +0x17088 |
| online | pong samples | 10 | pong handler 0x2FD490 | writes past the 0xB0-byte object |
| online | achievement officer range | ids 0..0x90, Gauntlet members up to 0x95 | 0x4EC950..0x4ED5CE | added characters are never counted |
| render command buffer | buffer size | 8 MiB (0x800000) | 0x5487E0 (RenderCmd_Submit) | commands are recorded into this buffer and replayed by the render thread |
| render command buffer | headroom before wrap | 256 KiB (0x40000) | 0x5487E0 (RenderCmd_Submit) | more than 256 KiB written between two submits runs past the buffer end; the render thread replays it unchecked |
| render command buffer | submit countdown | 32 draws (0x20) | dev+0x2B68, decremented by 39 draw writers (0x547B90, 0x547DF0, 0x547F10, 0x548130, 0x4FFE50 and others) | more draws only cause more submits; non-draw commands do not count down |
| render command buffer | submitted block ring | 128 blocks (0x80) | 0x5487E0 (RenderCmd_Submit) | submitter spins until the render thread frees a block |
| render command buffer | handler table | 106 opcodes | 0x78AAD0 | opcode indexes the table with no bound check |
| render commands | command buffer / headroom | 8 MiB / 256 KiB, submit every 32 commands | producer 0x5487E0 | more than 256 KiB of non-draw commands between submits overflows the buffer |
| render commands | opcode table | 106 entries, no bound | table 0x78AAD0, consumer 0x549B50 | an opcode past 105 calls a wild pointer |
| render passes | render targets per pass | 8 | 0x544C00 | stack buffer overrun |
| shader library | slot names | 157 (0x9D) | 0xAB53D0 (name table) | fixed table filled at battle load |
| shader library | model shader name | must be registered | 0x501110 (ShaderLib_ResolveModelShaders) | slot -1; negative index and call through a bad pointer at draw time |
| shader registry | handles | 164 (0xA4) | 0x466C50 (ShaderReg_Add) | returns 0xA4 when full; callers store it unchecked |
| shader registry | handle width | 1 byte (255 entries) | 0x466C50 | a larger registry cannot be addressed by name lookup |
| shaders | effect-shader constant offset | below 32 KB | 0x502FC0 | register bitsets on the stack overflow (cookie abort) |
| shaders | lights per shader-set slot | 32 | 0x516420 (ShaderSet_UploadLights) | 32-vec4 stack buffer overrun |
| shaders | material parameter count | at most the shader's declared count | 0x5043E0 (ShaderParams_Write) | overruns the next parameter and the heap block |
| shaders | cbuffer binding | every cbuffer bound | 0x539B80 (Device_ClaimCBufferSlot) | bind point -1 writes outside the slot table |
| shaders | billboard accessory Type | 0..14 | 0x5203C0 | missing Type indexes a 15-entry table with 0xFFFFFFFF |
| shaders | texture-animation columns / rows | whole numbers >= 1 or all zero | 0x524AA0 | integer divide by zero every draw |
| shaders | compute shader through decorators | unsupported | 0x50F620 (ShaderSet_SetCSObject) | compare against absolute address 0 |
| textures | G1T extended header size | 0xC to 0x14 | 0x53FE80 | stack overwrite |
| textures | officer texture slot | 1024 x 1024 or 512 x 1024, DXT1 + DXT5 | 0xCF380 (UnitTexSet_Init) | pre-allocated slot sizes |
| textures | pooled weapon texture sets per size class | 64 (16 in mode 1) | 0xD2710 (CWeaponTextureSetMgr vf1, branch 0) | writes through a NULL entry (crash); the HD hook guards only the native branch |
| textures | texture slots per shader decorator | 16 | shader decorator +0x88..+0x100 | slot 0x10 writes the field after the table |
| G1T | extended header size | 0xC..0x14 | 0x53FFF9 (read in G1T_DecodeAndCreateTextures) | no bound, no stack cookie: loop index, record pointer, output pointer, return address |
| G1T | offset-table offset | at least the header size | 0x543380 (G1T_ReadHeader) | wraps to a huge unsigned skip |
| G1T | extra-data view array | matches per-texture counts | 0x53FE80 | writes past the extra-data buffer |
| G1T | format code | below 0x80, listed in the SRV table 0x78B350 | 0x78BD70 (bpp table) | reads past the 128-entry table; an unlisted code creates DXGI_FORMAT_UNKNOWN |
| G1T | texture type (dword 0 bits 0-3) | 0 to 4 | 0x540067 | types 5-15 skipped silently, no texture created |
| G1T | platform | 0 or 10 | G1T_ReadHeader 0x543419 | the whole G1T fails to load |
| G1T | mip count | 15 | 0x542F80 | 4-bit field |
| G1T | power-of-two side | 1 << 15 | 0x53E0E0, 0x53F7A0 | 4-bit log2 field |
| G1M | accepted G1M version | 0x30303333 to 0x30303338 | 0x4F6A30 | model refused |
| G1M | G1MF summary totals | must cover every chunk's contents (incl. NUNO3 +8 bytes per group when [7] is 0) | 0x4FC9F0 | chunk readers overrun the parse arena from both ends |
| G1M | G1MS chunks per model | 8 | 0x4FA7A0 | 8-entry stack list overwritten; fast-fail on return |
| G1M | bone ids named by cloth, motions, effects | must exist in the bone-id table | 0x4F4ED0, 0x4F5270 | index -1; reads bones[-1] and a garbage parent |
| G1M | attribute elements per list (G1MG 0x10005) | 32 | 0x4F91E7 | n x 8 bytes copied into a 256-byte stack buffer before the n <= 32 check |
| G1M | vertex declaration attributes | 16 | 0xE5FC0 | declaration overrun |
| G1M | vertex streams per mesh | 8 | 0x50C640, 0x51EC00 | stack array overrun |
| G1M | weights per vertex | 7 | 0x50CF40 | 8-row tables read past; wrong shader flags |
| G1M | mesh-group skeleton index | 0 or 1 | 0x4FB6D0 | holder object and arena overwritten |
| G1M | shared vertex-buffer index | inside the buffer list | 0x4FC320 | wild refcount write; stack offset table overrun |
| G1M | submesh / palette index, shadow link byte +9 | inside their lists | 0x4FC690 | crash at 0x4FC920 reading -1 |
| G1M | mesh group | at least one submesh | 0x501110 | crash at 0x501150 reading 0x40 |
| G1M | bones per submesh palette | 32 | 0x50C310 | 33-40 read the next shader constants, 41+ read zero; mesh stretches |
| G1M | palette entries (engine ceiling) | 512 (0x6000-byte block) | 0x500410, 0x500670, 0xE5E00 | write past the constant block |
| G1M | palette entry with bit 31 (parent bone) | parent model must exist | 0x4F2250, 0x4F2840, 0x4F3480 | NULL parent read, crash |
| G1M | vertex pool per unit model slot | 0x100000 bytes | 0xAE520 | buffers past the end dropped, then memcpy to NULL at 0x74551E |
| G1M | index pool per unit model slot | 0x20000 bytes | 0xAE610 | write past the pool |
| G1M | vertex / index pool per weapon slot | 0x64000 / 0x10000 bytes | 0xAE520, 0xAE610 | write past the pool |
| G1M | vertices per vertex buffer | 65535 | 16-bit indices | triangles address wrong vertices |
| G1M | CPU heap per unit model slot (parse arena) | 0x19000 bytes | 0xAE8E0 | not measured |
| G1M | bone points per piece | 16 | 0xB4460 | heap write past the model |
| G1M | extra model list (ids 314-394, 2570 up) | 50 slots | 0xAEEA0 (write at 0xAEF25) | writes through a NULL slot, crash |
| G1M | unit model manager slots | 16; 20 in Duel and Gauntlet; 8 in camp frames | 0xAE8E0, kind from 0x4C9D0 (write at 0xAEF6C) | writes through a NULL slot, crash |
| G1M | model group cache | 10 groups x 32 models | 0x57190 | not traced |
| G1M | model references | 192 | resource table | request dropped |
| G1M | weapon models / weapon texture sets referenced per hub | 128 each | 0x57540 | load returns 0 |
| G1M | spawn model and texture caches | 122 entries each | 0x5BAC0 | unit waits to spawn |
| G1M | weapon part model | must be loaded before the part is built (set entry +0x1B8 must name the actor's weapon row) | 0x39460; trail attach 0x3F312 | trail faults at 0xE8539 in 0xE8510 |
| G1M | shader registry | 255 entries | ShaderLib_FindByName | 1-byte handle wraps |
| G1M | primitive shader-slot index + base | 0..511 | 0xE2790 | heap write, wild virtual call |
| G1M | material parameter count | at most the shader's declared count | 0x5008C0 | next parameter and heap block overwritten |
| Cloth | cloth bone ids | inside the model's bone-id table | 0x57CD90 | 0x40-byte write at a garbage index (async path) |
| Cloth | parent chains | acyclic | cloth worker | worker thread hangs |
| Cloth | NUNO1 node indices | below node count (below 32768) | 0x582350 | solver writes out of bounds |
| Cloth | NUNO2 node count | at least 1 | 0x5DBE40, 0x5DD4E0 | count - 1 wraps; ~4 billion iterations writing past the arena |
| Cloth | NUNO2 warm-up step (+0x3C) | above 0 when duration (+0x38) is above 0 | 0x58AD60 | reset loop never ends |
| Cloth | NUNV warm-up step (record +0x54) | above 0 when duration (+0x50) is above 0 | 0x58F2C0 | warm-up loop never ends |
| Cloth | NUNS node ranges and links | inside the node array | 0x5993B0 | out-of-bounds position write |
| Cloth | NUNO3/5 link entries | at least 1 node each | 0x5A99B0 | zeros written before the buffer |
| Cloth | NUNO3/5 sibling copy ranges | start + count inside both node counts | 0x5A0760 | memcpy past heap buffers |
| Cloth | NUNO3/5 influences per node | 4 | Nuno35 solver | out-of-range reads |
| Cloth | NUNO4 node count / chain count | at least 2 / at least 1 | 0x5C50B0 | record refused (nodes) or writes past node arrays |
| Cloth | NUNO4 nodes per chain | at least 2 (3 with tip nodes, 4 in mode 1) | 0x5BECC0, 0x5BF410 | chain end wraps; writes past the node array |
| Cloth | NUNO4 bone-map palette index | inside the palette | 0x5BFDF0 | 0x40-byte write past the palette |
| Cloth | NUNO4 link rest length (+0x44) | not 0 | NUNO4 solver | cloth turns to NaN |
| Cloth | NUNO4 parameter block | 0x94 bytes | 0x5C50B0 | size not checked |
| Cloth | worker arena per thread | at least 0x10000 bytes, reserved once per sim | 0x57FBF0 | colliders added later overrun the bump arena |
| Cloth | cloth job ring | 749 jobs | 0xBADF0 | sender waits |
| cloth workers | job ring | 749 jobs, 4 threads | 0xBADF0 | sender waits (stall, no crash) |
| Animation | joints per animated skeleton | 192 (stock maximum 174, entries 8104 and 24177) | 0xBB174, 0x569D20 | pose scratch (0x2400 bytes per queue) overrun |
| Animation | pose command buffer | 71,568 bytes per buffer, 2 per queue, 4 queues (all four take model records); records up to 224 bytes | six openers: 0xB16F0, 0xB2060, 0xB26D0 (two), 0xB0240, 0xB0330 | header-only check; op byte written near NULL and payloads past the buffer, crash |
| Animation | pose queue heap block | one per queue | 0x569BA4, stored at 0xBB1B4 | NULL queue dereferenced by 0xB16F0 |
| Animation | per-frame pose buffer | 0x400000 bytes (main mode) | 0xBADF0, 0xE6F00, 0xB1620 | NULL returned, copy crashes |
| Animation | frame arena for Skel_BeginFromModelPose | bones x 0x34 bytes per call | 0x6A90C0 | bone records written through NULL |
| Animation | op slots per pose record | 8 | builders 0xB0258 and five more, runner 0x569D20 | no check; a cross-fade body record can reach 9 or 10 ops, corrupting the motion pointer and misaligning the queue |
| Animation | loaded motions per cartridge | 612 (stock maximum 142) | 0xE03C0, 0xE04D0 | load fails |
| Animation | motion pack entries | 511 | cartridge entries (u16, 0x1FF = empty) | entry 511 read as empty |
| Animation | motion allocator block records | 120 | 0xC6410 | unit waits to spawn |
| Animation | motion cartridges held | 96 | resource table | request dropped |
| Animation | foot IK leg bones | 3/5/7/9 and 4/6/8/10 | 0x49C30 | wrong joints bent (ids unchecked) |
| effect workers | command ring | 3 contexts x 0x80 commands | 0x2D28E0 | sender spins (stall, no crash) |
| effects | G1FX payload size | >= 0x14 and true | 0x5EA6F0 | read length underflows; about 4 GB copied into a 0x20-byte block |
| effects | G1FX body size dword | must equal the real body size | effect resource vtable 0x7A68D8 | GPU upload buffers sized wrong; counts and offsets read past the body |
| effects | global effect ids | 0 to 0x7BD (0x7BE ids) | instance arrays at manager +0xAE0 (manager 0xBC8068) | id refused |
| effects | effect resource slots | 0x400 | 0x29DE70 | returns 0; six pack-loader callers write through it (crash) |
| effects | on-demand pack slots | 20 | 0x29C3B0 | pack not loaded |
| effects | stage effect packs | stage <= 0x62 | 0x299A70 | pack refused |
| effects | effect heap | 0x2769CC0 bytes | 0x2968A0 | allocations fail |
| effects | emitter kind | 0 to 14 | 0x7A52E0 | wild call |
| effects | particle operator kind | 0 to 37 | 0xA37E10 | runs loop-mode table code |
| effects | loop mode | 0 to 4 | 0xA38660 | mode 5 calls a destructor |
| effects | curve kind | 0 to 11 | 0xA39BE0 | string data run as code |
| effects | emission shape kind | 0 to 15 | 0x62DA00 | 16+ wild call |
| effects | emission shape kinds 13 to 15 | never emit; if kept, +0x68 = 0 | 0x62DAE0 (only writer 0x62D380 stores NULL) | raw pointer from the file is dereferenced |
| effects | force field kind | 0 to 19 | 0xA390E0 | wild call |
| effects | motion kind | 0 to 10 | 0xA392C0 | 11 loops forever / stack overflow; 12+ wrong functions |
| effects | field operator kind | 0 to 21 | 0xA39490 | wild call |
| effects | type-update kind | 0 to 4 | 0xA390B8 | wild call |
| effects | primitive kind | 0 to 11 | 0x7A66D0 | 12 to 23 run the wrong handler; 24+ wild call |
| effects | draw kind | 0 to 159 | 0xA360B0 / 0xA379B0 | out-of-table read and call |
| effects | sprite shader byte | 0x80 to 0xED | 0xA37C30 | out-of-table read |
| effects | sprite modifier op | 0 to 0xB | sprite writers 0x60FAC0 | loop never advances (hang) |
| effects | indexed operation id | 0 to 53 except 18, 19, 33 | 0xA39900 | call to address 0 |
| effects | op-list class 5 / 11 / 9 sub-index | 0 to 7 / 0 to 3 / 0 to 11 | 0x637F20 | float written at a garbage particle offset |
| effects | constant-vector index | 0 to 3 | field operators 0xA39490 | wild call |
| effects | animator entry kind | 0 to 0xB | record instantiation | loop never advances (hang) |
| effects | burst key count (ops 5, 14 to 16) | >= 1 | operator stubs | reads about 32 GB past the key table |
| effects | UV frame count | >= 1 | 0x5F61C0 | divide by zero |
| effects | particle capacity (+0xC) | >= 1 | 0x5FF260 | divide by zero; write to address 0x10 |
| effects | trail ring length (+0x232) | 1 to 255, fits the particle record | 0x608400 / 0x609820 / 0x60AF90 | write before the ring; divide by zero |
| effects | trail time per segment (+0x234) | > 0 | 0x600700 | broken U step |
| effects | group trail capacity (+0x242) | >= all child particles and >= 2 | 0x5F4200 | heap overflow |
| effects | effect mesh vertex elements | <= 6 | geometry reader 0x5FF940 and curve converter 0x6427D0 | stack buffer overflow; reachable only through a mesh-source shape holding a mesh resource, which the engine never creates |
| effects | attach slots | 256 | 0x611E30 | -1 stored unchecked; lands as attach byte 255 |
| effects | pack 6737 items | 23 (ids 0x734-0x749) | Fx_LoadPack6737 0x299200 | 24 or more collides with pack 11891's id 0x74A; 6737's copy wins |
| effects | motion-frame cue slots | 50 | manager +0x78E30 | cue skipped |
| effects | unit-kind cue slots | 50 | manager +0x79B08 | cue skipped |
| effects | motion-frame cue body sections | 0x41 to 0x68 | 0x2A0180 | no cues for other sections |
| effects | unit-attached effects | 150 slots, 42 kinds | 0x287960 | effect not started |
| effects | attached-effect live list | 900 | world object +0x90 | effect not attached |
| effects | weapon-piece effect records | 360 | 0x64DC0 | effect not spawned |
| effects | tracked bullet effects | 100 | 0x293820 | index 100 writes 8 bytes past the object |
| effects | effect sets per camera slot | 0x80 | effect ring | sets silently dropped |
| effects | worker command ring | 0x80 | 0x2D28E0 | sender spins |
| effects | effect shader constants | < 32 KB | shader register assignment | stack overwrite |
| effects | refresh rate in effect timing | >= 5 Hz | 0x2A48D0 | integer divide by zero |
| post effects | render target pool | 3 fixed + 32 pooled | 0x649410, 0x649640 | fixed slot table |
| post effects | MRT count | 4 (more than 8 refused) | 0x64D420 (MRT functor) | 3-slot stack list overrun |
| post effects | targets per pass | 4 | 0x652030 (pass begin) | stack list and slot fields overrun |
| post effects | root target size | render size at pass load | 0x648250 (PostFx_LoadPass) | a resolution change keeps the old size until the passes reload |
| post effects | heap | 0x32000 bytes (200 KB) | 0x2A7960 (PostFx_Init) | fixed at boot |
| sound | voice sets per bank | 64 | 0x6C62D0 | bank refused |
| sound | channels per voice set | 16 | 0x6C62D0 | bank refused |
| sound | voice pools (A, B, A + B) | 240 | 0x6C62D0 | bank refused |
| sound | source voices per bank | 128 | 0x6C62D0 | bank refused |
| sound | free voices | pool size | 0x6C4FA0 / 0x6E1450 | new sound dropped silently |
| sound | renderer graph nodes | 16 | 0x6C0200 | refused |
| sound | KWB2 variation sound index | < 128 | 0x705160 | writes past the 0x80-byte cue array; 0x87+ overwrites the next cue's bank pointer |
| sound | KWB2 loop points | loop end > loop start | 0x705720 | divide by zero |
| sound | bank / stream header size | >= header length (0xC / 0x18) and true | 0x6544B0 / 0x6545D0 / 0x654CB0 | read length wraps |
| sound | MS-ADPCM channels | 2 | 0x72BC60 | stack cookie overwritten |
| sound | MS-ADPCM samples per block | 2 to 512 | 0x6E7A30 / 0x72C180 | heap and stack overflow; 1 loops about 2^31 times |
| sound | MS-ADPCM coefficients | 15 | 0x6E9CC0 | voice refused (silent); the RIFF parser 0x709780 refuses more than 16 |
| sound | RIFF stream channels | 8 | 0x6CBBD0 | send-matrix copy overruns the stack |
| sound | Ogg / KOVS channels | 6 | 0x708400 | stream refused |
| sound | KOVS loop-segment table | 5 entries | 0x70B740 | count and reader pointer overwritten; wild call |
| sound | KTAC frame size | 0x1200 bytes | 0x732B70 | ring descriptor overwritten |
| sound | KTAC channels | 6 | KtacHdr_Parse 0x731083 on the decode thread (header check 0x730920 accepts 8) | stream stops in its error state, no sound |
| sound | KWB2 sounds per bank | 128 in practice | play path 0x7051D3 (u8 index < count) | no loader cap; stock maximum 128 |
| sound | SE instances | 32 2D + 96 3D | Sound_PlayCue 0x4907D0 / 0x490A80 | new cue dropped silently unless flagged (then a slot is stopped) |
| sound | voice-set ids | 0 to 0xB3 | CharSound_Request 0x491A20 | refused |
| sound | PCM sample width | 16-bit or float | 0x6F9180 | 24-bit negative samples become loud distortion |
| sound | output channels | 8 | 0x6EBBE0 | not supported |
| sound | voice ids | below 0x84CA (33,994 indexed clips) | 0x49E1D0 | refused |
| sound | voice set v (unit table row +8) | below 0xB4 (missing banks for 158..164, but rows still reference 160..162) | normally archive 6189 + v | bank refused |
| sound | voice index tables | 32 | 0x49D5C0 | fixed in code |
| sound | sound banks | 450 | 0x491630 | falls back to archive 0x182D |
| sound | bank slot groups / slots | 9 / 15 | 0x491630 / 0x655B90 | uninitialised pointer released |
| sound | BGM tracks in BGMLink.g1l | 226 | 0x48AD80 | fixed 0x3A0-byte header read too short |
| sound | BGM ids | 0 to 0x11C | 0x48B2B0 | used as an unbounded G1L entry index |
| sound | IMS tracks per descriptor | 1 to 16 | 0x70EC70 | refused (-5) |
| sound | renderer node input list | 16 | routing link | link silently skipped |
| units | live unit actors (CActData) | 180 (0xB4) x 0x490 | actor pool +0x2F10; Unit_AllocActor 0x3C0E0 | no actor slot; officers, soldiers and siege engines share the 180 |
| units | AI entries | 180 x 0x1F0 | AI manager 0xBC2BC0 +0x22800; AI_UpdateAll 0x129AA0 | fixed table |
| units | roster rows | 180 x 0x1C | battle data +0x97160 | indexed by unit id below 0xB4 |
| units | unit records / move records | 604 (0x25C) | battle data +0x160; AI manager +0x6300 | stage data must stay within 604 unit ids |
| units | officer slots | 144 (0x90) x 0x110 (120 placements + 24 bases) | 0xBCAE10; Battle_Setup 0x224800 | index 0x90+ faults near address 0 |
| units | unit types | 2206 (0x89E) x 0x30 | game data +0x19DC0; UnitData_Serialize 0x26A900 | reads a null-page dummy; table cannot grow in place |
| units | sections (character ids) | 0..0x95 (150) | Unit_CharacterId 0x19AC0 (compare 0x19BB8) | returns -1 for non-player units; weapon class -1 |
| units | per-character sub-tables | 145 (0x91) | switch pairs, costume table, AI data pointers, lists | rows past 145 missing |
| units | bond switch-in attacks (file 10105) | 145 rows x 0x14, up to 3 partner pairs each | 0x35620, indexed by officer id (team +0x1960) | officers past row 144 get no bond switch-in attack |
| bonus | costume banks paid by bonus campaigns | costume below 25 (0x19) | 0x26F3C0, clamp on character block +0xBC | costumes 25 and up count as none; campaign kind 0 pays only costumes 10-24 |
| units | officer test by unit type | type < 0x60E | Hit_BaseDamage 0x21E70 and about 47 sites that compare the type directly | non-officer treatment for damage, EXP, drops, reactions, speech, mounts |
| units | speech-muted bitset | ids 0..0x60F (0xC2 bytes); writers refuse 0x60E and up | battle data +0x161266; readers 0x19B082, 0x19089E, 0x18C43E; writers 0x1903A0, 0x245CB0 | read past the set; no room for more bits in the suspend blob |
| units | per-type event bitsets (script actions 460, 1300, 470) | types 0..0x60F (0xC2 bytes each); writers do no range check | battle data +0x161020 / +0x1610E2 / +0x1611A4; writers 0x245BF0 / 0x245C30 / 0x245C70; readers 0x199CEE, 0x199D20, 0x199DF8, 0x199FB6, 0x19A2C4, 0x19A4AC | a higher type reads and writes the next set |
| units | battle speech queue | 2 entries of 0x23C (text 0x220 bytes) | [0xBC2CB0] +0x121C8; producer 0x1863F0; consumer 0x19DF60 | a new line is refused while the current entry is busy |
| units | speech voice set | unit row +8 in 0..0x91, 0xA7..0xB3 or 0xB4..0xC4 | line lookup 0x2E74B0 (0x2E7533..0x2E754E) | line -1: speech box with face and name, no text, no voice |
| units | speech line id | 0x84C9 or below | voice 0x19DFE9; text 0x26BDB0 | no voice; text is the empty string at 0xAC03B8 |
| units | action 280 placement and unit | placement 0..119, unit 0..2205 | 0x188D00, 0x188D18 | no placement bounds check, invalid unit fails before either store |
| units | speaker type in action 50007 | 0x89D or below | TrigA50007_UnitDialogue 0x18C3F0 (0x18C49A) | reads address 4 |
| units | 1000-KO comment ally search | officer slots 0..99, 2000.0 units | 0x19AE00 (loop 0x19B020, float 0xAE0774) | slots 100..143 are never considered |
| units | KO count per character | 999,999 | team member +0x118; 0x23EEE0 (0x23EF6C..0x23EF91) | capped |
| units | sworn-ally token count per side | 0x96 bytes | team +0x1848; 0x45FAE | refused in stock; write past the side block without the test |
| units | Gauntlet material count per side | 0x200 bytes | team +0x1648; Item_ApplyPickup 0x45940 | no bound at the write |
| units | post-battle ally list | 20 entries | team +0x1518 / +0x1568; 0x3036B0 (0x303781) | the loop stops at the first entry above 0x90 |
| units | preload flag bytes | side x 0x89E + type | 0x1CA5AD | a type above 0x89D marks the next side's entry or past the end |
| units | per-unit-type battle list | 0x89E | battle data +0x16BF50; 0x224070 | capacity fixed |
| units | squad kind | < 37 | table 0x243660 | unbounded read |
| units | animal (mount) pool | 100 x 0x500, unit numbers 180..279 | world +0x18 +0x619F0; Animal_Alloc 0x336F0 | allocation fails |
| units | mount index ai +0x102 | 0..99, 100 = none | Mount_PlaceCalledAnimal 0x126E59; AI state 90 0x102654 | read past the animal pool, wild virtual call, stray write |
| units | unit groups | 128 x 0x128, 5 members | world +0xA8; allocators 0x94070, 0x94290, 0x94560 | no group created; the unit has none (Group_IndexOfUnit returns -1) |
| units | mount kinds | 0..9, 13, 14 | Animal_Alloc 0x336F0 | kinds 10..12 and 15 build no animal |
| units | Gauntlet tactics | 256 x 0xA6 + 128 x 0x22 | file 14283; GauntletTactics_Load 0x2643A0 | enlarged file overwrites part 1 and the next block |
| units | formations | 12 records; file 40 <= 9 rows | 0xC76E30; Formation_LoadTables 0x228900 | writes past the static array |
| units | clone pools | 30 / 120 / 30 | Clone_Spawn 0x17000 | null write when full |
| units | member clone pools | 26 / 104 | MemberPool_SpawnClone 0x11B10 | null write when full |
| units | status pool | 440 x 40 | world +0x18 +0xC07F0; UnitStatus_AddOrRefresh 0x631B0 | statuses dropped |
| units | visual status pool | 440 x 0x20 | world +0x18 +0xBD0F0; 0x63020 | dropped |
| units | attached-effect pool | 900 x 0x10 | world +0x90 | dropped |
| units | piece-effect pool | 360 | world +0xA0 | dropped |
| hits | hittable officer slots | slot < 0xB4 | Attack_HitOfficers 0xD3A60 | slot 180+ never hit |
| hits | hit memory | 192 bits + timer byte per slot | Attack_TestTarget 0xD3F70 | sized for 180 slots |
| hits | victim list | 60 | HitList_AddVictim 0x64E30 | entry not added |
| stage | map size | 0..128000 on x and z | all grids | queries fail outside |
| stage | map ids | < 0x60 | per-map loaders, Stage_LoadFileTable 0x4AEEC0 | rejected before a file id is built (the failure is ignored at 0x4CEA30); header loader reads a wrong file. The scenario sheet's s16 map id is unchecked |
| stage | minimap / stage effect ids | <= 0x62 | Minimap_Load 0x154CD0 | no minimap or stage effects |
| stage | sky pack index (BO2O header +0x10) | < 0x30 | Stage_LoadSkyPack 0x4B8470 | no sky pack |
| stage | regions | 128, 8 links each | battle data +0x9E020 | region byte must be < 0x80 |
| stage | region-cell memberships | 19660 | battle data +0x162534; Region_BuildCellLists 0x2207F0 | overwrites area groups and the unit-type list |
| stage | stage model groups (MDLK) | <= 5 | 0x4D2FC0 | slot arrays overwritten |
| stage | stage model (MDLK) entries | 1280 across all 5 groups | 0x4D2FC0 | the group gets 0 entries; load fails |
| stage | COLK entries | no cap; usable 0..32767 (s16 index) | Stage_Load 0x4C5D10, map-object init 0x4D31B0 | entries past 32767 cannot be named |
| stage | GTSO grid | 256 x 256 cells of 500 units | 0x4CDEB0 and readers | cells clamp to 0..255; a file shorter than 0xD0 + W x H x 8 is read past its end |
| stage | object placements | x, z >= 500, inside grid, index < 2400 | Stage_PlaceObjects 0x4C7250 | out-of-bounds nav write |
| stage | object radius | <= 128000 / 256000 | ObjGrid_InsertObject 0x4C1830 / 0x4C0D70 | grid cell head corrupted |
| stage | event points | <= 50 rows | ScnPoints_Load 0x1AA560 | heap write |
| stage | minimap tiles / markers | <= 20 / <= 16 | Minimap_LoadTable 0x155110 | stack and heap overflow |
| stage | gimmicks | 356, 256 keys, 80 gates, 64 ladders, 8 sequences, 16 ships | gimmick manager 0xBC8280 | dropped |
| stage | ship placement objects | >= 10 | ship gimmick init | pointers left unset then written |
| stage | area hazard lists | 180 per side, 3 lists of 0x168 bytes | AreaHazard_Tick 0x1C8AD0 (cap 0x1C8D22) | no life drain past 180 |
| stage | wind gimmicks | 10 | world +0x68 | dropped |
| stages | point file rows | 50 | ScnPoints_Load 0x1AA560 | heap write |
| event scenes | scene count | 87 (check < 0x57) | item 21 block A, GD+0x35AB68 | a new scene needs a block A row |
| event scenes | parts per scene file | 7 | EventScene_PreloadScenario 0x2C5E60 | overflows a 7-entry stack array and part records |
| event scenes | actors per list | 100 | EventScene_ParsePart 0x2C6D40 |  |
| event scenes | subtitles / second list | 35 / 8 | EventSceneRes_LoadLists 0x2DA140 | writes past the 0xA80-byte event player |
| event scenes | cues with effect handles | 40 | EventScene_Tick 0x2CC2F0 | handle slots run out |
| short events | actor slot | below 3 | ShortEv_Skip 0x1A2C30 | ops 4 / 30 index past the slot array |
| short events | wait | 600 frames | ShortEv_Step 0x1A1E30 | longer waits capped |
| UI | window layers per frame | 20 | window register 0x2E6290 | no free slot |
| UI | main menu ids | 9 (all used) | ModeSelWin_Open 0x422660 | a tenth overwrites window fields |
| UI | character select tab | 30 per tab, 9 tabs | 0x342FF0 | extra characters dropped from the tab |
| UI | faction tab value | 0-8 | character block +0x26 | dropped from select; -1 in the Musou Battlefields list writes outside it |
| UI | portrait index | 0..0x95 | CharaSel_DrawPortrait 0x346CE0 | portrait not drawn |
| UI | usable character id | up to 0x91 | Char_IdUsable 0x4470B0 | refused |
| UI | item arena per frame | 0x960 battle, 0x3000 char select, 0x2F9C4 customize, 0x80 Duel | UiItemPool_Alloc 0x1F0450 | returns null; callers that ignore it fault |
| UI | list sort scratch | 1000 | 0x1F0310 | list left unsorted |
| UI | panel list array 1 | 270 (9 x 30) | 0x3F1D10 | dropped |
| UI | panel list array 2 | 290 (2 x 145) | 0x3F2070 | dropped |
| UI | battle-result bond list | 145 used of 150 | 0x2FDA50 | dropped |
| UI | loading-screen character order | 0x91 ints | 0x1F7730 | 146-148 entries overwrite a vtable pointer |
| UI | weapon-get list | T x 50 (T = 1 or 2) | BattleResult_ListWeapons 0x3006C0 | two-player edge case overflows the 50 / 51 buffers |
| UI | weapon purchase / sell lists | 1400 | 0x4103C0 / 0x419090 |  |
| UI | Gallery model change list | 41 | 0x3C8980 | costume rows dropped |
| UI | suspended teams on Resume card | 2 | ModeSelWin_Open 0x422660 | 3-13 overwrite window fields |
| UI | message window text | 0xA0 / 0x200 bytes | Msg_PrepareText 0x2E6CD0 | truncated |
| UI | overhead name label | 12 two-byte glyphs or 21 Latin bytes | 0x1EADA0 |  |
| UI | menu-button slots | 10 (x, y) slots shared by every table-driven menu | slot table 0xBA7200; CBriefingWin page builder 0x336CB0 | menus have no origin field of their own; editing a slot moves every menu that reads it |
| UI | move-list section | below 0x96 (150) | 0x311700 (`cmp eax, 0x95`) | section clamped to -1: blank rows and another character's move text |
| save | character records in SAVEDATA.BIN | 150 | Save_Serialize 0x2488F0 | no room |
| save | rejected character record | first one | 0x258CA0 | serializer returns failure before processing later records |
| save | weapons in SAVEDATA.BIN | 145 x 16 | 0x26C8C0 | no room |
| save | Duel preset section check | 0x95 | 0x2629C0 | serializer returns failure |
| save | rewrite shorter than file | no truncate | SaveFile_OpenWrite 0x274E50 | old tail stays in the file |
| save | commit / rollback coverage | 0x96 chars, 0x578 weapon rows, 0x91 x 16 stores | Progress_Commit 0x248C60 / Progress_Rollback 0x248D70 | data elsewhere never committed or rolled back |
| save | Gauntlet unlock bits | s < 0x96 (160 bits) | GauntletUnlock_TestBit 0x265390; setters 0x251EC6, 0x42CF2C (+4 more), 0x433D21 | no bit; next bytes are the party shorts; an unguarded store writes into the saved head |
| save | Gauntlet party member checks | section 0x95 or below | 0x1AE240, 0x421E10, 0x421EA3, 0x427D40, 0x429121 | no share roll; mode button 0 off; party counts as empty or incomplete |
| save | suspended speech queue | 0x524 bytes | GD+0xE55A4; capture 0x1C60AF, restore 0x19CD92 | entries not in state 1 or 2 are reset |
| save | level-99 mark list | sections 0..0x90 (0x91 stack bytes) | 0x42F30A, 0x3BA7E8, 0x4174F9, 0x36D6CA and siblings | a higher section writes one byte up the stack |
| save | suspend unit records | units 0..179 | capture 0x64D20; resume respawn loop 0x1BEE26; restore 0xAAC60 | higher units are not saved and not respawned |
| save | suspend blob | 0xA0000 bytes, fixed in the file; used up to blob +0x820FA | GD+0xA50C0; file offset 0x2800C (four-byte prefix at 0x28008) | 0x1DF06 free bytes at the tail, zeroed at every capture |
| save | weapon store commit copy | bytes +0x08..+0x1F of each 0x20-byte half | 0x26C830 | the first 8 bytes of each half are never copied |
| save | suspend troop list | 30 words | Suspend_PackOfficerRec | overwrites the record's own fields, then the next record |
| save | Customize slots | 20 + 30 | CustomData_CopySlot 0x2626E0 | index refused |
| save | play time | 3,599,999 | commit-and-save routine 0x2E4550 | capped |
| data | unit table rows | 0x89E (2206) | GameData_LoadEntry32 0x247000 | extra rows unread |
| data | officer unit types | below 0x60E | officer tests | counted as soldiers |
| data | character rows | 0x96 (150) | GameData_LoadEntry32 0x247000 | extra rows unread |
| data | weapon rows | 0x578 (last 0x577) | GameData_LoadEntry32 0x247000; 0x257C50 | extra rows unread; higher rows fail the 0x577 tests |
| data | recipe rows read (file 14119) | 145 + 26 | AlchemyRecipes_Load 0x2573E0 | extra rows ignored |
| data | alchemy weapon id | 1250..1394 | Alchemy_MakeWeapon 0x439360 | null recipe read |
| data | alchemy list recipe lookup | X rows 0x4E2..0x572 | 0x437BAC, 0x43884A | null recipe pointer, read near address 0 |
| data | DLC weapon name rows | 0x2EE..0x383 (750..899), 150 x 0x18 | name table 0xBC4D60; 0x1F4C7A, 0x3C800D | other rows outside the text-path bands get the default name |
| data | preload weapon term | rows 0x578 or below | 0x50A40 (0x50F88) | term dropped; preload key differs from the spawn key, no flag 0x400 |
| data | weapon alchemy list lines | 0x91 inline lines of 0x40, stack array of 148 | CWeaponAlchemyWin +0x3108; builder 0x438A10 | rows past 0x91 are not listed; raising the list capacity alone changes nothing |
| data | tactic records (file 14283) | 256 x 0xA6 | GauntletTactics_Load 0x2643A0 | larger file overflows into part 1 and past |
| data | Gauntlet tables 14284 / 14291 / 14285 | 160 / 200 / 100 rows | Gauntlet_LoadTables 0x266540 | short files over-read |
| data | bond matrix | 145 x 145 | GD+0x36880 |  |
| data | level | 99 | Battle_CheckLevelUp 0x239250 | EXP stops |
| game data | units read from pack | 0x89E rows | GameData_LoadEntry32 0x247000 | extra rows ignored |
| game data | characters read from pack | 0x96 rows | GameData_LoadEntry32 0x247000 | extra rows ignored |
| game data | weapons read from pack | 0x578 rows | GameData_LoadEntry32 0x247000 | extra rows ignored |
| game data | bonds read from pack | 0x91 x 9 | GameData_LoadEntry32 0x247000 | extra rows ignored |
| game data | BGM rows read from pack | 0x11D | GameData_LoadEntry32 0x247000 | extra rows ignored |
| AI | behaviour trees | 23 trees, 128 AI types, 5 overrides | BT_LoadTrees 0x134830 | hard-coded counts |
| AI | tree node category | known categories only | BT_CreateNode 0x134C20 | null node, write to address 0xC |
| AI | classic AI states | 105 | tables 0xA5C680 / 0xA5C4E0 / 0xA5C180 / 0xA5C330 | entries 0x69+ read the next table |
| AI | AI class byte ai +0xFE | 0..0x21 | weight table AI manager +0x648D8 | unbounded read |
| AI | AI order 0x14 | never use | AI_SetGroupState 0xEB490 | call to address 0 |
| AI | attackers per target (trees) | 8 | target record +0x30 | AI refused |
| AI | AI levels | 15 | AI data file 14128 | fixed range |
| background jobs | job table slots | 8 | 0xC07040 (Job_Add 0x2DC8F0) | a ninth job is dropped with no error |
| behaviour trees | trees in file 14293 | 23 | BT_LoadTrees 0x134830 | unknown node category writes to address 0xC |
| bullets | bullet ids | 0..5998 | BulletData_Get 0x58580 | record 0 returned silently |
| bullets | bullet pool | 256 x 0x1F0 | world +0x28; Bullet_AllocSlot 0xA4E00 | spawn dropped |
| bullets | flagged bullets per owner | 6 | Bullet_SpawnFull 0xA99B0 | oldest ended |
| bullets | shot count | <= 16 or 0xFF | shot spread 0xD90F0 | stack overrun |
| C runtime | *_s destination size | caller buffer | _invalid_parameter_noinfo 0x75A10C | immediate fail-fast, process ends |
| C runtime | stack buffer | guarded by cookie | __security_check_cookie 0x741120 | fail-fast through __report_gsfailure 0x7412EC |
| camera | presets | 6 x 0x20 | 0xAB5240; Cam_ApplyPreset 0x477F50 | fixed |
| camera | HUD width table | 9 entries | 0xAC9D38 | falls back to 1280 |
| camp | list entries | 5 | Camp_BuildList 0x3E3AC0 |  |
| collision | BVH node children | <= 8 | PhysBvh_RayWalk 0x66A260 and pair walkers | stack overwrite |
| collision | collision mesh vertices | < 16384 | feature keys 0x676AF0 | colliding contact keys |
| collision | shape-vs-mesh contacts | 64 | PhysContacts_Add 0x688E50 | 65th overwrites the last |
| collision | MPR iterations | 128 | 0x696B20 | loop stops |
| culling | cascade draw list meshes | 1024 in both groups together; draw window 1024 per group | 0x489550 (DrawList_Init); fill 0xE2790 / 0xDE980 | the fill has no bound: entries are written past the mesh array into the model records and past the 0xD008-byte list |
| culling | stage object radius | 128,000 units | 0x4C1830 (ObjGrid_InsertObject) | level-6 insert corrupts a cell list head |
| draw | render targets per pass | 8 | 0x553F30 (Device_BeginPass) | 8-slot stack arrays overrun |
| draw | draw-packet contexts | 4 (shared with characters) | 0xB0330 (DrawCmd_EmitMeshPacket) | writes near the NULL page when full |
| draw | pose-command queues | 3 queues, one record per posed model | 0xB16F0 | only the header is checked; payload written past the end |
| draw | presentation model lists | 3 x 56 | 0xC0EB0 (ModelBlock_AddUnitModels) | later parts dropped silently |
| draw | point lights | 30 | 0xBC7A0 (Scene_UpdateLights) | dropped silently |
| draw | 2D UI ranges per frame | 0x3FF | 0xBC4D18 (2D queue) | not traced |
| draw | sort buckets | 0x1FF | 0x4D9570 (DrawList_SortAndSubmit) | fixed on-stack bucket table |
| drops | battle weapon slots | 50 (47 + 3 reserved) | team +0x7F8 | no slot |
| drops | officer KO counter | 100 | team member +0x11C; Battle_OnKill_Rewards 0x1DDA30 | capped |
| frame timing | frame rate base | 60 fps, frame step 1 (60) or 2 (30) | 0xBA536C (step), limiter in 0x2E0EE0 | changing the 60.0 alone speeds up every gameplay timer |
| grass | kinds | 32 | 0x5796F0 (GrassField_AddKind) | 33rd kind merges into slot 31; id-0 cells never drawn |
| grass | items per kind | 32 | 0x578250, 0x578AD0 | stack overrun; above 75 also overflows the patch object |
| grass | instances per field | 1024, budget 0x200000 (halved in split screen) | 0x4D0280 (Field12411_Build) | fixed |
| grass | kinds | <= 32 | GrassField_AddKind 0x5796F0 | kinds merge, id-0 cells vanish |
| grass | items per kind | <= 32 | GrassPatch_GenerateCpu 0x578250 | stack overrun |
| grass | cell type | <= 31 | GrassField_Update 0x579C70 | wild pointer |
| input | players | 2 | Input_ReadPlayer 0x2833B0 |  |
| input | button ids | 32 | Input_ReadPlayer 0x2833B0 |  |
| input | inputmap file size | 0xC0 | 0x282970 | other sizes reset to defaults |
| LOD | model LOD switch distance | 1500 / 2400 / 3000 units | 0xC3160 (Lod_IsBeyondDistance) | by graphics setting +0x28 |
| LOD | terrain LOD scale height | 10000.0 (11000.0 on map 0x14) | 0x659B90 (Terrain_LodScale) | fixed constant, independent of resolution |
| main heap | growth | none (forward scan from cursor, split only if remainder exceeds 0x28) | Heap_Alloc 0x4E16F0 | allocation returns 0; callers skip construction or crash later on a null pointer |
| main heap | sub-allocator size | 40 MB (0x2800000) | Heap_InitSub 0x4E1900 | allocation returns NULL |
| mesh | vertex streams | 8 | 0x50C640 (Shader_CommitStreamLayout) | 32-byte stack array overrun |
| mesh | input-layout elements | 32 | 0x540A80 (InputLayout_FindOrCreate) | returns NULL |
| mesh | repeated (semantic, index) pair | none | 0x55AD60 (InputLayout_GetOrCreateVariant) | 32-entry stack array overrun |
| motion heap | size | 4 MB (0x400000) | 0xBA4C5 | generic soldiers without a model stay hidden while 0x60000 bytes or less are free |
| movie | display texture ring | 4 (stock 2) | 0x6A4A50 (MfMovie_Init) | clamped to 4; 0 grows an index past its flags |
| movie | D3D9Ex device size | swap-chain size at init | 0x6A4B40 | not re-created on a resolution change |
| movies | movie id | 0..41 | Movie_PlayBlocking 0x2EDB70 | higher ids play movie 0 |
| movies | subtitle lines | 30 per movie | Movie_SetupSubtitles 0x2EE2F0 | File 49 has groups for 0..40 only. The id comparison also accepts 41. |
| pose queues | command buffer | 71,568 bytes x 2 per queue, 4 queues | six openers (0xB16F0 and five more) | header-only check; op byte written near NULL, crash |
| pose queues | bones per animated model | 192 | pose runner 0x569D20 | writes past the per-queue scratch (memory corruption) |
| resolution | resolution slots | 9 | 0xAC9D38 (width table), 0x27AB00 (heights) | index 9+ reads 1280 x 720 at every site |
| resolution | stored registry index | 0..8 | 0x27AB60 | value above 8 becomes 6 |
| resolution | fullscreen size | exact table size the monitor can show | 0x27A570 | other sizes refused at boot |
| resolution | display-mode search | adapter 0, output 0 only | 0x278B40 (DXGI_FindDisplayMode) | other monitors and GPUs not checked |
| resolution | 2D virtual space | 1280 x 720 | 0x1E6D90 (2D flush); sprite draw 0x1FC460 | UI stretches to any aspect; sites that scale y by W/1280 (CPrimLine vf2 0x1FDE10 and the others in 16-ui-and-menus.md) are misplaced away from 16:9 |
| resolution | effect-layer view aspect | 16:9, baked at battle start | Fx_BattleStart 0x295550, 0x4FE805 | effects drawn through the four fixed views stretch on 21:9 and other non-16:9 screens |
| resolution | swap-chain MSAA index | 0..2 | 0x53D590 (SwapChain_Create) | index 3 gives 0 samples and CreateSwapChain fails |
| scenarios | scenario ids | 410 (0x19A) | Story_PostBattle 0x417340 | stage clear table and event block B end |
| shadows | cascaded shadow map | 2048 x 4096, 2 cascades | 0x4687E0 | fixed target size |
| shadows | cascades in the cascade view | 4 | 0x56CD60 | fields after the array overwritten |
| skinning | joints per shader record | 32 | 0x50C310 (Shader_SetJointCount) | 33-40 read the next constants; 41+ read past the constant buffer |
| skinning | bone palette | 512 matrices (0x6000 bytes) | 0x500410 (ModelMesh_BindJointPalette) | file count not checked against the block |
| skinning | weights per vertex | 7 | 0x50CF40 (ConstSet_SetSkinWeightCount) | 8-row tables indexed past the end |
| sky | sky pack index | below 0x30 | 0x4B8760 | no sky |
| sky | shadow cascades | <= 4 | ShadowCascade_SetView 0x56CD60 | object tail overwritten |
| story | intermission rows | 50 per scenario block (file 14099) | InterMission_Build 0x3EE290 | row 51 overwrites count and speaker marks |
| terrain | material layers | <= 3 | BlendTerrainOld_BindMaterial 0x4DD750 | shader fields and heap overwritten |
| terrain | header byte +0x8E | non-zero | Kftk_ReadEntryTable 0x65A2B0 | divide by zero at load |
| terrain | _MHK dimensions | (w+1)(h+1)x4+0x20 fits 32 bits | Heightfield_Load 0x661B00 | reads past samples |
| triggers | nodes per trigger list | 256 | ScnTrigPool_Init 0x198840 | extra triggers dropped, record leaked |
| triggers | trigger / flag id | below 256 | Trig_Run 0x197E50 | flag set / test indexes past the flag banks |
| triggers | timer and scenario variable index | below 16 | Trig_MakeAction 0x1915F0 | actions 90-130, 510, 1360 write past their arrays |
| triggers | officer slot in actions | up to 0x8F | Trig_MakeAction 0x1915F0 (op 480) | null record write |
| triggers | army index | below 3 | Trig_MakeAction 0x1915F0 (ops 250, 310, 390, 1380) | writes past the 3 army records |
| triggers | scenario slot | below 120 | Trig_MakeAction 0x1915F0 (ops 280, 430, 440, 560) | overwrites the scenario map-event links |
| triggers | base index | below 24 | Trig_MakeAction 0x1915F0 (op 50) | reads past the base records |
| triggers | dialogue line index | below 300 | section 3 voice table | no voice id |
| triggers | map event id | below 80 | BattleStart_FireLayoutEvents 0x2D4110 | event left inactive |
| triggers | battle message ring | 64 | BattleMsg_Push 0x2365D0 | ring wraps over unread messages |
| triggers | suspend "other" queue area | 0x2800 bytes | Suspend_CaptureTrigQueue 0x198B50 | more than about 75 pending messages overflow into the region records (save corruption) |
| text | generic text getter row check | none | 0x270650 via 0x2705A0 | an uncapped caller reads past the table |
| text | table 2 / 3 / 4 rows | below 100 / 200 / 1000 | 0x26FAB0 / 0x1EED00 / 0x26FAF0 | caller refuses the id |
| text | table 5 row via id + 0x2148 / 0x227D / 0x26C6 respectively | at most 0x437C | 0x270010 / 0x2700D0 / 0x2701C0 | caller refuses the id |
