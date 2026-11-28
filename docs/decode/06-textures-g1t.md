# Textures and the G1T format

This file covers the G1T texture container as the engine reads it (header, per-texture records, formats, mips, size limits), how the loader turns it into Direct3D 11 textures, and how textures are bound to shaders. Checked in WO3U PC (Steam, current build).

Addresses are RVAs (offsets from the start of the loaded exe). Read them in an unpacked image: SteamStub encrypts `.text` on disk. `dev` is the render device singleton at RVA 0xBBF7B8.

G1T files sit inside other files: costume and weapon texture sets, shader packs, effect packs (item 0 of most effect packs is a G1T), stage files such as the grass field file 12411, and UI resources.

## How the loader reads a G1T

Every path starts with G1T_ReadHeader (RVA 0x543380) and ends in G1T_DecodeAndCreateTextures (RVA 0x53FE80).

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
| +0x04 | 4 | Version | Read as a little-endian dword; accepted values are 0x30303230, 0x30303330, 0x30303430, 0x30303530 and 0x30303630 to 0x30303634 |
| +0x08 | 4 | File size | Not checked by the header reader |
| +0x0C | 4 | Offset of the texture offset table | Trusted; the reader skips (offset - header size) bytes |
| +0x10 | 4 | Texture count | Sizes the record table |
| +0x14 | 4 | Platform | Only for version 0x30303530 and later; must be 0 or 10 |
| +0x18 | 4 | Extra-data size | Only for version 0x30303530 and later |

From version 0x30303530 on, the header is 0x1C bytes. After the header comes the extra-data block (the size at +0x18), then the offset table (count x 4 bytes), then the textures.

The extra-data block holds a per-texture view array. With flags bit 1 the loader reads it into the area after the record table; otherwise it skips it. Each entry is (byte 2 x 4 + 4) bytes long, and the loader sets byte 3 of the last entry of each texture to 1, the others to 0.

### Per-texture header

Each texture starts with an 8-byte header. The loader reads it as a format word:

| Bits / byte | Meaning |
|---|---|
| byte 1 | Format code (ktgl format, below 0x80) |
| bits 4-7 | Mip count |
| bits 16-19 | log2 width |
| bits 20-23 | log2 height |
| bits 24-27 | log2 depth (volume textures) |
| top nibble | Extended header present |

When the top nibble is set and the file version is 0x30303630 or later, a 12-byte extended header follows. Its first dword is its own size. The loader then reads (size - 0xC) more bytes into the stack slots that hold an explicit width and height. The intended size is up to 0x14, which gives a 2D texture its true width and height instead of powers of two.

A type field picks the texture kind:

| Type | Kind | Header decoder | Creator |
|---|---|---|---|
| 0 | 2D | Texture_Decode2DAndCreate (RVA 0x53E9A0); width / height from the extended header | Device_Create2DTexture (RVA 0x53EBA0) |
| 1 | Cube | Texture_DecodeCubeHeader (RVA 0x53E0E0); square, side = 1 << width nibble | Device_CreateCubeTexture (RVA 0x53DB10) |
| 2 | Volume | Texture_DecodeVolumeHeader (RVA 0x53F7A0); width / height / depth = 1 << nibbles 16 / 20 / 24 | Device_CreateVolumeTexture (RVA 0x53F1F0) |
| 3 | 2D array | Texture_DecodeArrayHeader (RVA 0x53E820); width / height from the extended header +0xC / +0x10, array count from +8 | Device_CreateArrayTexture (RVA 0x53E290) |
| 4 | Cube array | Cube decoder, array count from extended word +8 | Cube creator |

Flags bit 0 decodes, bit 1 creates. The output count goes up by one per texture. After creating, the loader adds the total size to the static-texture counter (dev+0x3228).

## The texture record

Texture_Alloc (RVA 0x540510) allocates a texture set and its record table. A set is `count x 8 + 0x28` bytes (TextureSet_Bytes, RVA 0x55BDA0); the record table is `extra + count x 0x48 + 0x18` bytes (TextureRecTable_Bytes, RVA 0x55BDB0). TextureSet_LinkRecords (RVA 0x55BCD0) points set entry i (+0x28 + i x 8) at record i (table + 0x18 + i x 0x48). The extra-data area starts at table + count x 0x48 + 0x18 (RVA 0x55BC90). The set vtable is at RVA 0x78C4D0, the record vtable at RVA 0x78C4F0.

| Record field | Contents |
|---|---|
| +0x00 .. +0x20 | Five COM pointers: the resource and its views |
| +0x30 / +0x32 | Width / height (the decoders write them in that order; which one the size helpers treat as width is unproven) |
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
| SRV format pair | 0x78B350 | Linear / sRGB view format per code (`code x 2 + srgb`) |
| 3D texture format | 0x78BB50 | DXGI format for volume textures |
| Depth formats | bit masks 0x1800180380020 / 0x20070000000CC00 | Codes in these masks get depth-stencil views instead of render-target views |

When the sRGB bit (+0x36 bit 15) or dev+0x2F00 bit 0 is set, the creators make both a linear and an sRGB view. Shaders bind the view through `1 + bit 15`.

Codes seen in stock data:
- 0x59 and 0x5B are the codes the engine pre-allocates for officer texture slots. They match the G1T codes for DXT1 (BC1) and DXT5 (BC3).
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

The weapon texture manager's native-size branch (CWeaponTextureSetMgr vf1, RVA 0xD2710) has 64 slots. When all 64 are used, the stock code writes through a NULL slot.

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
| Format code | below 0x80 | The bits-per-pixel table is 128 entries; a larger code reads past it |
| Mip count | 15 in the file header field | 4-bit field |
| Power-of-two side from the header | 1 << 15 | 4-bit log2 fields; non-power-of-two sizes need the extended header |
| Officer texture slot | 1024 x 1024 or 512 x 1024, DXT1 + DXT5 | Pre-allocated sizes |
| Weapon native-size slots | 64 | Write through a NULL slot |
| Texture slots per shader decorator | 16 | Slot 0x10 writes the field after the table |

## Settled since first publication

- ktgl format codes map to DXGI through three 128-entry tables with no bound check: resource 0x78BB50, SRV 0x78B350, RTV / DSV 0x78B750. 0x59 / 0x5A / 0x5B are BC1 / BC2 / BC3 (as are 0x06-0x08, 0x10-0x12 and 0x60-0x62), 0x5C is BC4, 0x5D BC5, 0x5E BC6H, and 0x5F and 0x66 are BC7.
- The G1T and G1M parsers never use the peek call; every read checks its byte count, so a truncated file fails cleanly. The collision parser has not been checked yet.

## Unknown / unproven

- **Unproven:** which bits of the 8-byte texture header hold the type field, and what bits 0-3 and the remaining bytes mean. A side-by-side read of the decoders at RVA 0x53E0E0, 0x53E820 and 0x53F7A0 against stock files would settle it.
- **Unproven:** whether the loader accepts BC3 or BC7 in a character normal-map slot. The sampler does not care about the format; the format code and the pre-allocated officer slots decide. A live load of such a costume would settle it.
- **Unproven:** the meaning of the platform values 0 and 10, and of the version values 0x30303631 to 0x30303634.
- **Unproven:** whether texture slot 0x10 (one past the 16-slot table) is spare by design. It is never cleared on release.
