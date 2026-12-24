# Textures and the G1T format

This file covers the G1T texture container as the engine reads it (header, per-texture records, formats, mips, size limits), how the loader turns it into Direct3D 11 textures, and how textures are bound to shaders. Reference version: WO3U PC (Steam, 11 December 2026 capture).

Addresses are RVAs (offsets from the start of the loaded exe). Read them in an unpacked image: SteamStub encrypts `.text` on disk. `dev` is the render device singleton at RVA 0xBBF7B8.

G1T files sit inside other files: costume and weapon texture sets, shader packs, effect packs (item 0 of most effect packs is a G1T), stage files such as the grass field file 12411, and UI resources.

## How the loader reads a G1T

The four stream paths below start with G1T_ReadHeader (RVA 0x543380) and ends in G1T_DecodeAndCreateTextures (RVA 0x53FE80).

| Entry point | Used by | What it does |
|---|---|---|
| Texture_LoadFromStream (RVA 0x53FBC0) | character shader packs, resource loader | Reads the header, skips the offset table, allocates, decodes and creates every texture; no mip clamp |
| Texture_LoadFromStreamClamped (RVA 0x53FCC0) | texture context manager, TexSet_LoadFromMemory (RVA 0xCF280) for costume and weapon sets | The same with a caller-supplied mip drop count and maximum level |
| Texture_DecodeFromStreamInline (RVA 0x540370) | one caller | Decodes headers only (flags 1): pixel data is skipped by offset deltas and no GPU texture is made |
| Texture_UploadFromStream (RVA 0x53FDB0) | the same caller, afterwards | Re-reads the header and creates the GPU textures only (flags 2) |

### File header

G1T_ReadHeader reads 0x14 bytes and returns 0 on a bad magic, version or platform.

| Offset | Size | Field | Rule |
|---|---|---|---|
| +0x00 | 4 | Magic | 0x47315447 (bytes "GT1G") |
| +0x04 | 4 | Version | Read as a little-endian dword; accepted values are 0x30303230, 0x30303330, 0x30303430 (0x14-byte header), 0x30303530 and 0x30303630 to 0x30303634 (0x1C-byte header). Any other value fails the load (RVA 0x5433C0..0x5433EC) |
| +0x08 | 4 | File size | Not checked by the header reader |
| +0x0C | 4 | Offset of the texture offset table | Trusted; the reader skips (offset - header size) bytes |
| +0x10 | 4 | Texture count | Sizes the record table |
| +0x14 | 4 | Platform | Only for version 0x30303530 and later; must be 0 or 10 (RVA 0x543415..0x54341C), and both are treated the same. Any other value fails the load |
| +0x18 | 4 | Extra-data size | Only for version 0x30303530 and later |

From version 0x30303530 on, the header is 0x1C bytes. The version does nothing else in the header reader; in the decoder it also gates the extended texture header (version 0x30303630 or later, RVA 0x53FFCD). Versions 0x30303631 to 0x30303634 therefore behave like 0x30303630.

The scan covered the four numbered archives and ENG, including embedded containers and repeated occurrences. It counted 114,785 G1T headers in 8,499 archive entries, with 144,127 texture records. These are storage counts. They include resources that may never reach this loader.

Version 0x30303630 appears 114,782 times. The three 0x30303530 containers are all in entry 12910. Platform 10 appears 114,474 times and platform 0 once (entry 9598). The remaining 310 use platform 16, which the header check rejects. These include 270 two-texture containers in archive 000 and 40 one-texture containers in archive 002 (11349..11388).

Use the u32 at +0x0C as the base B of the texture offset table. Each u32 at B + 4i is relative to B. In the surveyed files, B = 0x1C + 4 × count. The words between the 0x1C-byte header and B are separate from the extra-data block. The offset table comes first, followed by extra data and then texture records. In every container the offsets increase strictly and the first equals 4 × count plus the extra-data size. Only 69 containers have a nonzero extra-data size. For example, entry 11142 has 219 textures, B = 904 and 1,236 bytes of extra data. Its first relative offset is 2,112 (876 + 1,236). The decoder reads or skips this block at 0x53FEDC..0x53FF23.

The extra-data block holds a per-texture view array. With flags bit 1 the loader reads it into the area after the record table; otherwise it skips it. Each entry is (byte 2 x 4 + 4) bytes long, and the loader sets byte 3 of the last entry of each texture to 1, the others to 0.

### Per-texture header

Each texture starts with an 8-byte header, two dwords. G1T_DecodeAndCreateTextures reads it at RVA 0x53FF66:

| Dword / bits | Meaning |
|---|---|
| dword 0 bits 0-3 | Texture type (RVA 0x540067, table below) |
| dword 0 bits 4-7 | Mip count |
| dword 0 byte 1 | Format code (ktgl format, below 0x80) |
| dword 0 bits 16-19 | log2 width |
| dword 0 bits 20-23 | log2 height |
| dword 0 bits 24-27 | log2 depth (volume textures) |
| dword 0 bits 28-31 | Number of extra-data view entries for this texture (RVA 0x5402A3..0x5402E4) |
| dword 1 bits 28-31 | Extended header present (RVA 0x53FFBA) |
| dword 1, other bits | Sampler bits, packed into record +0x38 / +0x3A (bits 0-1, 4-5, 12-13, 16-17, 20-21 and 24-26; RVA 0x53EA12..0x53EB05) |

Of the 144,127 texture records, 144,059 are type 0 and 68 are type 1. The cube records all use format 0x59 and occur in archive 002 within entries 12337..12410. For example, entry 12337 has a G1T at byte offset 10,833,324 with first texture word 0x00885911. The type is the low nibble (1).

Dword 0 bits 28..31 are 1 in 9,280 records and zero in the rest. The extended header flag is set in 144,100 records, all with size 12. Dword 1 masked with 0x0FFFFFFF has eight observed values.

| Value | Records |
|---|---:|
| 0x1211000 | 115,371 |
| 0x211000 | 23,763 |
| 0x211111 | 2,247 |
| 0x11000 | 1,130 |
| 0x2222000 | 795 |
| 0x2222111 | 556 |
| 0x111000 | 136 |
| 0x11111 | 129 |

When the dword 1 top nibble is set and the file version is 0x30303630 or later, a 12-byte extended header follows. Its first dword is its own size. The loader then reads (size - 0xC) more bytes into the stack slots that hold an explicit width and height. The intended size is up to 0x14, which gives a 2D texture its true width and height instead of powers of two.

The type in dword 0 bits 0-3 picks the texture kind:

| Type | Kind | Header decoder | Creator |
|---|---|---|---|
| 0 | 2D | Texture_Decode2DAndCreate (RVA 0x53E9A0). Dimensions default to the header nibbles unless overridden by explicit sizes | Device_Create2DTexture (RVA 0x53EBA0) |
| 1 | Cube | Texture_DecodeCubeHeader (RVA 0x53E0E0); square, side = 1 << width nibble | Device_CreateCubeTexture (RVA 0x53DB10) |
| 2 | Volume | Texture_DecodeVolumeHeader (RVA 0x53F7A0); width / height / depth = 1 << nibbles 16 / 20 / 24 | Device_CreateVolumeTexture (RVA 0x53F1F0) |
| 3 | 2D array | Texture_DecodeArrayHeader (RVA 0x53E820); width / height from the extended header +0xC / +0x10, array count from +8 | Device_CreateArrayTexture (RVA 0x53E290) |
| 4 | Cube array | Cube decoder, array count from extended word +8 | Cube creator |

Types 5 to 15 jump to RVA 0x540280: no decode, no create and no error. The record stays empty and the loop goes on to the next texture.

Flags bit 0 decodes, bit 1 creates. The output count goes up by one per texture. After creating, the loader adds the total size to the static-texture counter (dev+0x3228).

## The texture record

Texture_Alloc (RVA 0x540510) allocates a texture set and its record table. A set is `count x 8 + 0x28` bytes (TextureSet_Bytes, RVA 0x55BDA0); the record table is `extra + count x 0x48 + 0x18` bytes (TextureRecTable_Bytes, RVA 0x55BDB0). TextureSet_LinkRecords (RVA 0x55BCD0) points set entry i (+0x28 + i x 8) at record i (table + 0x18 + i x 0x48). The extra-data area starts at table + count x 0x48 + 0x18 (RVA 0x55BC90). The set vtable is at RVA 0x78C4D0, the record vtable at RVA 0x78C4F0.

| Record field | Contents |
|---|---|
| +0x00 .. +0x20 | Five COM pointers: the resource and its views |
| +0x30 / +0x32 / +0x34 | Width / height / depth. The volume creator (0x53F53C) fills the D3D11 description with Width = +0x30, Height = +0x32 and Depth = +0x34, and the 2D upload loops (0x53E46A, 0x53F404) take the row length from +0x30 and the row count from +0x32, halving both per mip |
| +0x34 | Array count, or depth for volume textures |
| +0x36 | Packed: bits 0-6 format, bits 7-9 kind, bits 10-14 mip count, bit 15 sRGB |
| +0x38 / +0x3A | Packed sampler bits |
| +0x3C | Extended-header dword +4 |
| +0x41 | 0x7D when the record holds no resource |

## Formats

The format code is the low 7 bits of the format byte. Four tables indexed by it drive the loader:

| Table | RVA | Use |
|---|---|---|
| Bits per pixel | 0x78BD70 | 128 dwords; sizes every mip. Block formats are counted per 4 x 4 block |
| SRV format pair | 0x78B350 | Linear / sRGB view format per code (code x 8; +4 is the sRGB view) |
| Resource format | 0x78BB50 | Resource (typeless) DXGI format per code (code x 4), used for volume textures and at RVA 0x5411FA |
| RTV / DSV format | 0x78B750 | Render-target or depth-stencil view format per code (code x 8) |
| Depth formats | bit masks 0x1800180380020 / 0x20070000000CC00 | Codes in these masks get depth-stencil views instead of render-target views |

When the sRGB bit (+0x36 bit 15) or dev+0x2F00 bit 0 is set, the creators make both a linear and an sRGB view. Shaders bind the view through `1 + bit 15`.

All three tables hold 128 entries and nothing bounds the code (RVA 0x5411F0). The SRV table gives (linear / sRGB view):

| Codes | Format |
|---|---|
| 0x00, 0x09 | RGBA8 / RGBA8_SRGB |
| 0x01, 0x0A | BGRA8 / BGRA8_SRGB |
| 0x02, 0x0B | R32F |
| 0x03, 0x0C | RGBA16F |
| 0x04, 0x0D | RGBA32F |
| 0x05, 0x13 | R24_UNORM_X8 (DSV D24S8) |
| 0x06, 0x10, 0x59, 0x60 | BC1 / BC1_SRGB |
| 0x07, 0x11, 0x5A, 0x61 | BC2 / BC2_SRGB |
| 0x08, 0x12, 0x5B, 0x62 | BC3 / BC3_SRGB |
| 0x0F, 0x18 | A8 |
| 0x14-0x17 | R16_UNORM (0x14 and 0x15: DSV D16) |
| 0x19, 0x1C | B5G6R5 |
| 0x1A, 0x1D | B5G5R5A1 |
| 0x21, 0x22 | BGRX8 / BGRX8_SRGB |
| 0x23, 0x24 | R16G16_UNORM |
| 0x2A, 0x72 | R8 |
| 0x40, 0x42 | R10G10B10A2 |
| 0x41, 0x43 | RGBA16_UNORM |
| 0x46, 0x73 | R8G8 |
| 0x4C, 0x4D | R32G32F |
| 0x4E, 0x4F | R32F (DSV D32F) |
| 0x5C, 0x63 | BC4 |
| 0x5D, 0x64 | BC5 |
| 0x5E, 0x65 | BC6H_UF16 |
| 0x5F, 0x66 | BC7 / BC7_SRGB |
| 0x67, 0x74 | RGBA8_UINT |
| 0x68, 0x75 | R8G8_UINT |
| 0x69, 0x76 | R16G16F |
| 0x6A, 0x77 | R16F |
| 0x6B, 0x78 | R11G11B10F |
| 0x6C | R32F_X8X24 (DSV D32S8X24) |

All other pairs through 0x7C contain zeros. The last three pairs at indices 0x7D..0x7F are (1, 2), (3, 4) and (5, 0). No texture in the archive scan uses these codes. Their intended meaning is unconfirmed.

Codes seen in stock data:
- In that scan, 121,375 records use 0x59 (BC1), 19,408 use 0x5B (BC3), 3,343 use 0x01 (BGRA8) and one uses 0x03 (RGBA16F, entry 9598).
- 0x59 and 0x5B are also the codes the engine pre-allocates for officer texture slots.
- Stock character normal maps are BC1.
- The cascaded shadow map uses code 0x4F on a 2048 x 4096 target.

Texture_ComputeBytesByKind (RVA 0x55B9A0) computes a texture's byte size by kind: w x h x n for 2D and arrays, w x w x 6 x n for cubes, and w x h x d for volumes with all three halved per level. Texture2D_GetBytes (RVA 0x558DA0) sums (array << shift) x h x w x bpp / 8 over the mips with a floor of 1 per side. It counts per pixel, so BC mips smaller than 4 x 4 are undercounted. The counters are bookkeeping only.

## Mips

The mip count is a 4-bit field in the texture header and a 5-bit field in the record. Texture_SkipTopMips (RVA 0x542F80) takes a drop count and a maximum level:

1. It drops up to the drop count of top mips while more than one mip remains. Each step decrements the size nibbles and the mip count and halves the stored width and height.
2. When the maximum level is below 0x7FFFFFFF, it drops more levels until log2 of the largest side is at most that level.
3. It always keeps at least one mip and sides of at least 1.

It returns the number of levels dropped, which the creators use as the offset into the file's mip data. The creators read every stored mip and skip the declared extra ones through the stream.

## Officer and weapon texture slots

UnitTexSet_Init (RVA 0xCF380) prepares the costume texture manager. The slot pair count depends on the kind: 16, 8, 20, 20 or 16 for kinds 0, 1, 2, 3 and other. Each slot gets two textures pre-allocated on the device through Gfx_CreateRenderTarget (RVA 0x540600): one with 1 mip and format 0x5B, one with 9 mips and format 0x59. One slot table holds 1024 x 1024 slots, the other 512 x 1024. So stock officer textures load into fixed DXT slots of those sizes.

The Edit Color feature (EditColor_RecolorTexture, RVA 0x4DF170) recolours texture 0 of the officer costume G1T on the CPU, assuming the DXT5 block layout. It runs only when the costume's Edit Color triples hold an edit.

The weapon texture manager (CWeaponTextureSetMgr, object at hub +0x6E0) is reached from HubRes_AcquireWeapon (RVA 0x57540) for texture set slots below 0x797. Its vf1 (RVA 0xD2710) branches on the set id:

| Branch | Set ids | Storage |
|---|---|---|
| 0, pooled | 0x1E4, 0x2E8, below 0x3D3, 0x40A..0x796 | size-class pools |
| 1, fixed | 0x3F9..0x409 | one entry at this +0x50 |
| 2, native | 0x3D3..0x3F8 and 0x797 up | the G1T at its own size |

Branch 0 picks a size-class array from the first texture's size (128 x 128 at +0x40, height 256 at +0x28, height 128 at +0x30, anything else at +0x38) and takes the first entry whose byte +0 is 0. The entry count is at this +0x20: 64 per class, or 16 in mode 1 (set by 0xD0750). When no entry is free the pointer stays 0, and the code still writes byte 1 to address 0 and the header to +4 / +8, so the game crashes. The hub's reference pairs allow 128 sets, so more than 64 distinct pooled weapon texture sets of one size class (more than 16 in mode 1) loaded at once crash. The bound is stock; more officers and new weapon rows make it reachable. The current HD texture hook on this function guards only the native branch, so the pooled branch needs the same free-entry test or a fail-closed return.

## How textures are bound

A texture reaches a shader through a command in the render command buffer: `(slot << 24) | 0x4001E` followed by the resource pointer.

The engine has several binders, one per kind of shader:
- Device_BindTextureFromSet (RVA 0x55C110) is the plain path. It writes op 0x1E (20 bytes, slot 0) only when the texture changes.
- EffectShader_BindTextures (RVA 0x5E0630) walks the effect shader's texture slots. 1 means skip and 0 means unbound. It takes the resource and the linear or sRGB view, and writes the bind command when either differs from the cache. It then builds the sampler slots and selects the pass.
- ModelMesh_BindTextures (RVA 0x500C70) resolves each of the shader's texture slots through the model data. The shader gives a slot count and a slot map.
- Shader_BindDescriptorTextures (RVA 0x51F470) binds the named textures a shader descriptor lists when the shader is created. It fails if any is missing, and then the shader is not created.
- Material_BindTexture (RVA 0xE7870) binds stage material textures. Ids of 0x4000 and above go through a second lookup.

A shader decorator keeps exactly 16 texture slots (+0x88 .. +0x100). Render commands carry a byte texture slot, 16 per stage.

The sampler names a shader sees come from RenderCtx_BuildSamplerSlots (RVA 0xE7350): `sStage0` .. `sStage7`, then `sSpMap`, the shadow maps `sShadow` .. `sShadow4` and `sJitter`. On a display reset the engine unbinds all 32 texture slots.

Sampler states are packed into one word for the state cache:

| Bits | Field |
|---|---|
| 0-5 | Address modes U / V / W (2 bits each: wrap, clamp, mirror, border) |
| 6-9 | Minimum LOD |
| 10-15 | Filter |
| 16-18 | Anisotropy |
| 19 | Flag |
| 20-22 | Comparison |

A float after the word holds the LOD bias.

## Hard limits

| Limit | Value | What breaks past it |
|---|---|---|
| Extended header size | 0xC .. 0x14 | The loader has no upper bound and no stack cookie. Above 0x18 the size total is corrupted, above 0x20 / 0x28 the loop index and record offset (wild heap write), above 0x58 the output-count pointer, above 0xC8 the return address. The read is at RVA 0x53FFF9 |
| Offset-table offset (+0xC) | at least the header size | A smaller value wraps to a huge unsigned skip |
| Extra-data view array | entries must match the per-texture counts | The view walk writes past the extra-data buffer (heap) |
| Format code | below 0x80, and listed in the SRV table | The bits-per-pixel table is 128 entries; a larger code reads past it. An unlisted code creates DXGI_FORMAT_UNKNOWN |
| Texture type | 0..4 | Types 5-15 are skipped silently: no texture is created and no error is raised |
| Platform | 0 or 10 | Any other value fails the whole G1T load |
| Mip count | 15 in the file header field | 4-bit field |
| Power-of-two side from the header | 1 << 15 | 4-bit log2 fields; non-power-of-two sizes need the extended header |
| Officer texture slot | 1024 x 1024 or 512 x 1024, DXT1 + DXT5 | Pre-allocated sizes |
| Weapon native-size slots | 64 | Write through a NULL slot |
| Texture slots per shader decorator | 16 | Slot 0x10 writes the field after the table |

## Unknown / unproven

- **Settled:** the loader accepts BC7 (format 0x5F) in a character normal-map slot and it shades the same as BC3. Tested live: a copy of texture pack 30606 with its normal map re-encoded as BC7 at all 9 mips (error 0.50 / 255 against BC3) hot-loaded in the Gallery with no error. The D3D format the engine creates was not logged.
- **Settled:** the 40 platform-16 G1Ts in entries 11349 to 11388 are never loaded; their loader skips them at 0x2976AC.
- **Settled:** slot 0x10 is the "no slot" marker, not a spare slot. A shader holds 16 texture entries at +0x88..+0x100 and 16 sampler-name pointers at +0x110..+0x188; +0x108 is never initialised or read. The binder 0x50A500 loops over slots 0..15 only. The marker is set by 0x5113E0 (the name-to-slot map at shader +0x198), 0x511530 / 0x5115D0 (reflected slot below 0) and 0x50D970 (+0x155C with no descriptor), and checked by 0x656B20 (!= 0x10); CGeneralShader vf24 0x52F000 only tests >= 0. The unchecked writers (0x62A50, 0x62D30, 0xE4F90, 0xE52F0, 0x515E60, 0x52D880, 0x5303B0) land a marker's +0x88 write in the dead +0x108, which is the designed landing spot, but the +0x90 writes in 0x52D880 / 0x5303B0 land on +0x110, sampler-name slot 0. In D3D11 the SRV cache (ctx +0x530 + stage x 0x400) has 128 slots, so t16 is valid, but the sampler cache (ctx +0x1D30 + stage x 0x80) has 16, so sampler index 16 hits the next stage's slot 0: slot 16 can hold a texture, never a sampler. Live in Free Mode scenario 347, 0x52D880 / 0x5303B0 ran 29,278 times in 45 s and never with +0x155C = 0x10. Other maps and costumes were not checked.
- **Settled:** the COLK loader keeps no file size, so a truncated COLK file is read past its end. The G1T and G1M parsers are safe: they never use the memory stream's peek and check every read's byte count.
