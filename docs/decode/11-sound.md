# Sound: KTSL2, KWB2 banks, voices and streams

This file covers sound in Warriors Orochi 3 Ultimate: the KTSL2 sound library, KWB2 wave banks, voice pools, voice lines, music and other streams (Ogg, KOVS, RIFF, KTAC), the codecs, the mixer, submixes and reverb, and the format rules for replacement or new audio. Reference version: WO3U PC (Steam, 11 December 2026 capture).

Addresses are RVAs (offsets from the start of the loaded exe). Function names are descriptive labels given during the decode; the exe carries no symbols for them.

## Layers

The game talks to sound through a few managers that sit on top of Koei Tecmo's KTSL2 library. KTSL2 owns the voice pools, the stream players and a renderer: a graph of mixer and effect nodes that a "KTSL2_Render" thread runs into a PCM ring. The ring is handed to XAudio2 2.7 (the exe loads XAudio2_7.DLL and creates a mastering voice). A WASAPI output object also exists in the library. When the ring is full the renderer waits; when it is empty the output plays silence.

| Global | RVA | Role |
|--------|-----|------|
| sound engine | 0xBC8260 | device, 3D listener |
| SE manager | 0xBC8268 | sound effects: 0x80 voice slots of 0x20 bytes at +0x240, a 9 x 15 bank slot table |
| BGM manager | 0xBC8270 | music stream players |
| battle sound manager | 0xBC8278 | battle cues, Edit BGM choice |
| voice manager | 0xBC8258 | two streaming voice players |
| KTSL2 global object | 0xBC10E0 | the library itself |

Ktsl2_CreateSystem 0x6BC000 creates the library. The function at 0x6BCCF0 initialises the KTSL2 renderer (it calls MFStartup). The renderer graph holds at most 16 nodes. Its work-size function 0x6C0200 checks the node count against 0x10.

Volume options are shorts 0 to 15 in the save's settings block (BGM, SE, voice). Audio_ApplyVolumes 0x490300 divides them by 15 and scales by 13/15 before passing them on.

## Banks

### Resident voice index tables (archive ids 0 to 31)

VoiceMgr_Init 0x49D5C0 loads archive entries 0 to 31 at start-up and keeps them in memory. Each one is an index table: u32 entry count, u32 0, then count x (u32 offset, u32 size). The offsets are multiples of 0x200. Of the 33,994 offsets, 25,550 are not multiples of 0x800. All sizes are nonzero and every offset plus size fits the corresponding stream file. For example, zero-based record 3 in table 0 starts at byte 140288 and spans 46043 bytes. Table t's clips live in archive 003, id 14718 + t. Together the 32 tables hold 33,994 entries, exactly the voice id cap.

### Per-character and shared banks

SoundBank_LoadForSlot 0x491630(manager, player < 9, category < 15, bank < 450) loads bank k from archive id 6075 + k, except banks 439 to 449, which come from 0x52D0 + k (the DLC block). The unsigned check at 0x4916B7..0x4916BD rejects bank IDs above 449 before the later fallback at 0x4916F8. The stock indexes have no populated entries for the 11 DLC IDs produced by the formula above. The 9 x 15 table at manager +0x18 remembers what each slot holds. Battle teardown unloads the bank ids it finds below 0x1C2.

CharSound_Request 0x491A20 loads a character's voice set by id. It refuses ids above 0xC4 (0x491A2F) and maps id to bank id + 0x72 for ids 0 to 0xB3, or id + 0x10E for ids 0xB4 to 0xC4 (0x491A6B..0x491A81). It then refuses banks above 0x1B6 other than 0x1C2 (0x491B02..0x491B1B), so ids 0xB5 to 0xC4 fail. Id 0xB4 gives bank 0x1C2 (450), which passes that test, but SoundBank_LoadForSlot refuses banks above 0x1C1 (0x4916B7), and so does the bank find 0x491EA0 (0x491EAC). The usable range is therefore ids 0 to 0xB3. Ids 0x92 to 0x9D whose bank is not in mask 0xD43 load bank 0x105 instead when 0x491C10 returns false. Player groups: ids 0 to 0x83 and 0xA7 to 0xB4 use groups 4 to 5, 0x84 to 0x91 group 6, 0x92 to 0x9D group 7 and 0x9E to 0xA6 group 8.

The library slot functions (SndLib_LoadBankSlot 0x655B90 and its clear functions) assume group < 9 and slot < 15 and a non-null bank; a failed lookup releases an uninitialised pointer pair.

### KWB2 files

Each bank file is a 2-item pack: a 16-byte pack header (header size 0xFF8, body offset 0x1008, total size), then a `_HBW0000` wave bank header of 0xFF8 bytes, then the `KWB2` body with the sample data. This is the KWB2 family.

The bank and stream openers (WbdBank_Open 0x6544B0, WbhBank_Open 0x6545D0, G1L_Open 0x654CB0) trust the size field in the header. A size smaller than the header length (0xC or 0x18) wraps the read length, so the header size must be at least the header length and true.

Fields of a KWB2 sound that the voice code reads when it starts a sound (SndVoice_PlayFromBank 0x6C98D0 and SndVoice_ReserveForRequest 0x705160):

| Field | Meaning |
|-------|---------|
| +2 | priority (combined with the bank entry's +0x14) |
| +4 | per-sound instance cap: refuse, or kill the oldest instance |
| +5 / +6 | limit group / cap for that group |
| bank entry +0x18 | cap for the whole bank entry |
| variation set | a random pick in lo..hi; the chosen sound index is stored in the cue record |
| loop start / loop end | used as (position - loop start) mod (loop end - loop start) |

No loader caps a bank's sound count (the u16 at KWB2 +6). Binding a bank to a cue channel (SndLib_LoadBankSlot -> 0x6BB0F0 -> SndVoice_PlayFromBank) checks only the `KWB2` magic (0x705700), copies byte +0x10 and fills the cue's variation array with 0xFF; it never reads the count. The only count test in the play path is at 0x7051D3: the request's u8 sound index (+0x62) must be below KWB2 +6. Stock banks (210 present among 6075 + k, 0x52D0 + k and 0x182D) hold at most 128 sounds (banks 6076 and 6090 to 6097).

The cue record is 0x98 bytes with a 0x80-byte array at +0x11. SndVoice_ReserveForRequest writes the chosen variation at +0x11 + sound index (0x7052B4), bounded only by the bank's sound count. A sound index of 0x80 or more writes past the array; 0x87 or more overwrites the next cue's KWB2 pointer. SndVoice_StartFromBank 0x705720 divides by (loop end - loop start), so equal loop points divide by zero.

## Voices and pools

SndBank_Create 0x6C62D0 checks the bank descriptor before it allocates anything:

| Field | Limit |
|-------|-------|
| voice sets | 64 |
| channels per set | 16 |
| type-A pool | 240 |
| type-B pool | 240 |
| type-A + type-B | 240 |
| source voices | 128 per bank |

A descriptor past any of these is refused. The SE manager's setup passes this check with 9 groups x 15 slots, 128 instances and 0x20 + 0x60 = 128 voices. At run time the set index, channel and handle are all bounded.

Sound handles are 15 bits plus a table bit. SndHandle_GetState 0x6C61C0 splits a handle into an index (low 15 bits) and bit 15, which picks between 0x90-byte and 0xE0-byte voice records; the record must store the same full handle, so a stale handle is rejected.

When a sound starts and the pool is short, the library first applies the KWB2 caps above, then frees voices of lower priority (0x6C8C40). If it is still short, SndMix_UpdateVoiceLists 0x6C4FA0 drops the new sound with no error and no log. In the renderer, SndVoicePool_AllocVoice 0x6E1450 returns -11 when no voice is free and writes nothing.

## Cues and sound effects

Sound_PlayCue 0x4907D0 is the common entry point for cues (221 callers). Cues 0x3AF to 0x149C get a different default gain in the 3D play path.

The SE manager's 128 instance slots (+0x240, 0x20 bytes each) are shared by two play paths with their own caps. The 2D path (Sound_PlayCue) counts active slots with bit 12 clear and allows 32 (0x490905 / 0x4909B2); the 3D path (0x490A80) counts slots with bit 12 set and allows 96 (0x490C9E / 0x4911AC). 32 + 96 = 128, so the free-slot search cannot fail while both caps hold. At either cap a new cue is dropped and the function returns 0, with no log. Two exceptions make room instead: a 2D request with flag +0x14 bit 0, or a cue in the class tested by 0x491480, stops the first eligible 2D slot (0x490928..0x4909A3), and a 3D request with flag 0x2000 stops the farthest eligible 3D slot (0x4910DE..0x491154). The SE manager masks the channel cue with 0xFFF, so cues 0x1000 to 0x149C collide with low cue numbers in its lookups. Effects can carry their own sound (see the effects file: sound id = 0x331 + a byte from the effect definition table).

The IMS player (voice lines and event-scene sound) uses 1 to 4 voices per player. A play request takes a free voice from the caller's mask or steals the oldest track. IMS bank descriptors accept 1 to 16 tracks (0x70EC70).

## Voice lines

Voice_Play 0x49E1D0(manager, player 0 or 1, voice id) refuses a player above 1 and a voice id above 0x84C9. The 32 index tables form one voice id space. A missing clip falls back to archive id 14750. Each voice played sets a bit in the gallery's "heard" bitset. New voices need an index-table entry and data appended to the matching stream file; the table count of 32 and the 0x84CA cap are fixed in code.

Battle speech (a face, a name and a subtitle in the speech box) plays its voice through a two-entry queue in the battle message manager; the voice is keyed by the line id alone and skipped for line ids above 0x84C9 (0x19DFE9). The line id for a unit comes from its voice set, unit table row +8, and only voice sets 0..0x91, 0xA7..0xB3 and 0xB4..0xC4 give a line. See "The battle speech queue" in [12-units-and-ai.md](12-units-and-ai.md).

**Battle voices in Samurai Warriors 3** (SW3 Wii data and decompile). An SW3 battle line carries its voice id in its text: each string ends in SJIS 0x81 0x97 followed by a decimal id, and FUN_800edb70 cuts the string there and runs atoi on the rest. FUN_8013fd7c picks the clip: when the voice-language flag (r13-0x45D4, from options +0x1FF) is 1 the clip is the id itself, otherwise id + 0x2143; ids must be below 0x4287. The clip table at main.dol 0x805C1A00 has 0x4287 (17,031) entries of {u32 offset, u32 size, u32 padded size} into LINKDATA5, at file offset 0x800 + offset. Clips are DSP-ADPCM, 32,000 Hz, mono. The raw id is the Japanese clip and id + 0x2143 the English one, as the select voices below show.

The SW3 officer-select voice is a BRSAR menu sound, `SEQ_SE_MEN_SV<voice set>` in Sengoku3_sound.brsar (38 Japanese sounds at index 106..143 and 38 `_us` sounds at 147..184, each an 8-byte RSEQ label in file 410). On confirming a character, FUN_80191ce8 and FUN_801954c4 play id = character + 0x6A, except character 0x27 (Takamaru), who plays 0x8F (143, `SEQ_SE_MEN_SV100`). FUN_8013fd40 uses the same language flag: when it is not 1, ids 0x69..0x90 get + 0x29 (the `_us` sound) and action voices 600..0x8AA get + 0x653. For Takamaru, SV100 is wave 39 of BANK_SE_MENU (2.688 s) and SV100_us wave 39 of BANK_SE_MENU_us (4.284 s). SV100_us is sample-identical to LINKDATA5 clip 15755 (voice id 7240 + 0x2143), and SV100 is clip 7240 with 0.20 s cut from the start and the end trimmed. The line is "If you have the warrior's spirit, prove it to me now!".

**Officer Select voice in WO3U.** A byte scan of every direct call to the stream-voice functions finds no indirect caller, and only one character-select screen plays a voice: Officer Select (CCharaselWindow, vtable 0xACD218). Its DECIDE handler 0x344240 (only caller 0x343A84) writes the picked id to window +0x997C, stops both voice players (0x49DF80 for players 0 and 1), then builds the line id at 0x34443C as base + section, with base 0x64CC, or 0x8246 for sections 0x88..0x90. The call at 0x34444D goes to 0x49DDC0(manager, id, 0.0, 0.0), which takes the first free of the two players (the busy test at 0x49DDF8 compares the player's id with 0x84C9), calls Voice_Play 0x49E1D0 and on success starts the line through 0x49DEF0. The select line carries no subtitle. Officer Select is reached from Free Mode Battle Preparations item 1, the new-run Officer Select in Gauntlet and Story camp mode 7 (0x457E30), where item 1 is disabled in every Story briefing type. The Story camp's own officer selection (camp START menu item 3, CBriCharaSelWinSubMenu / CBriBushouSelWin) and the Gallery officer list call no voice function, so they are silent for every officer. The other direct callers of 0x49DDC0 are the Duel change (0x31B5C6) and the sound test / Gallery voice pages (0x3A759F); 0x49E460 serves stage clear, results and the battle speech box, and 0x49E630 the Battle Preparations greeting and four event-script commands.

**Character-select voice in Samurai Warriors 4 DX** (SW4 DX PC exe and data). The character grid, CUICharaMatrixMenuCtrl, plays the select voice in its vtable slot 3 handler: for character c up to 0x36 the voice id is u16 [table + c x 0x18 + 0x1D08] + 0x2F59, sent to the VOICE.BIN request function; ids below 0x30BB are VOICE.BIN clip indices. The table is LINKDATA_1ST file 1603 (9,188 bytes). From +0x1D08 it holds 55 rows of 12 u16 values, one row per SW4 character id:

| Row element | Use |
|---|---|
| [0] | the plain select voice |
| [1]..[9] | a partner variant, used for the k-th relation that matches the partner when the screen has a partner context |
| [10], [11] | two special modes |

Row 46 (Nobuyuki Sanada) holds 0x112..0x117 and 0x118 / 0x119, which are clips 12395..12402; his plain select voice is clip 12395, a mono 48 kHz KOVS of 29,167 bytes. The text archive LANG_ENG entry 68 names clip 12397 as a story line ("Ina, let us go forth together."), which confirms the row. No text row names 12395, so the select voice has no subtitle.

## Streams

### Music: bgm\BGMLink.g1l

BGM_OpenG1L 0x48AD80 opens the loose file `bgm\BGMLink.g1l` and reads a fixed 0x3A0-byte header: `_L1G0000`, u32 file size, u32 header size 0x3A0, u32 codec (10 = KOVS), u32 track count (226), then 226 u32 offsets. Every track is a KOVS stream. More than 226 tracks needs a larger header read in BGM_OpenG1L.

BGM_Play 0x48B2B0 takes ids 0 to 0x11C (285 ids) and hands the id unchanged to the stream player as the G1L entry index, with no bound. Ids 0x4F to 0xB2 and 0xEB to 0x11C are DLC tracks and play only when the DLC is owned.

In battle the current BGM id is D28 +0x160FF0 (D28 is the object behind the pointer at 0xBC4D28; reset to 0x11D at 0x2245DE, read at 0x1C98DC). Three writers set it: 0x2616F0 from the scenario record's s16 at +0xBA when it is 0x11C or less (0x261778, caller 0x238E1C), trigger action 70 (TrigA70_ChangeBGM 0x1886D0, at 0x188724) and the event script loader ScnEvents_Load 0x19D010 (0x19D196). At battle end the reward step 0x1BF870 (gold capped at 9,999,999, counters at 999) copies D28 +0x1770D0 into it. No instruction writes D28 +0x1770D0: the object is zeroed when allocated, the reset at 0x2244B6..0x2244F7 skips that field, and no block copy or computed base in D28 code covers it. So that copy sets BGM 0.

ATStream_Create 0x497320 builds the music player and starts the "ATStreamPlayer" thread (64 KB stack) on ATStream_ThreadMain 0x498060. The thread's state field: 0 quit, 1 idle, 2 starting, 3 playing, 4 stopping. Request flags carry play, stop, volume ramps, six per-channel ramps and loop on / off.

Other KOVS streams sit in the archives (archive 000 holds 85, archive 003 holds 33, ids 6514 onward) for jingles and event audio. EventSound_LoadStream 0x2C86A0 reads archive 6514 + id into memory and wraps it in a stub `_L1G0000` header; the streaming voice players use the same stub-header trick.

### Stream players

A KTSL2 stream set is a worker thread and up to 4 players (selected by a 4-bit mask). Each player has a 3-buffer ring, 6 sends and 2 matrices. A file cacher with its own worker feeds them. The stream decoders behind them:

| Format | Decoder vtable | Channel limit | Notes |
|--------|----------------|---------------|-------|
| RIFF PCM / float | 0xA403F8 | none in the parser (0x709DD0 only checks non-zero) | more than 8 channels overruns the send matrix in ImsTrack_Update 0x6CBBD0 |
| RIFF MS-ADPCM | 0xA404A8 | none in the parser (0x709780) | the decoder itself is sized for 2 channels |
| KOVS / Ogg | 0xA40558 | 6: SndStream_DetectFormat 0x708400 refuses more (-0x22); the opener passes 6 | the stream object allows 6 planes of up to 8 channels |
| KTAC (AAC) | 0xA417E0 | 6: the open accepts 1 to 8 (0x730920), then the decode thread refuses more than 6 | frame buffer 0x1200 bytes |

ImsTrack_Update 0x6CBBD0 copies a send matrix of channels x outputs x 4 bytes into 65-float stack slots. The channel count comes from the file header and is not capped on this path. SndMix_BuildPanMatrix 0x70EE20 limits the output count to 1 to 8 but not the input count, and any input x output product above 64 writes past a 64-float matrix. The renderer voice rejects more than 8 channels later, after the overrun has happened.

### KOVS

KOVS is Ogg Vorbis with a 0x20-byte header: magic `KOVS` (0x53564F4B), u32 data length, flags, and a key length of 0x100; the first 0x100 bytes of the Ogg data are XORed by position. A plain Ogg file (`OggS` at offset 0) is also accepted, with no key. SndOggStream_ThreadBody 0x70CC80 runs the decode.

The KOVS seek callback 0x70B740 records loop-start seeks in a table of 5 entries (+0x3D8 / +0x3EC / +0x400, count at +0x428). Logging (+0x3D6 = 1) is on only around one call, ov_pcm_seek 0x72D9E0 to the loop start (0x70CFC8..0x70D008), and only when the loop start is not -1 and the stream is not preloaded (0x70CFB6). A seek after a read adds an entry (0x70B7AB..0x70B7C6), a seek with no read since the previous one overwrites it, and the read callback adds the bytes read to the last entry (0x70B709). The entry count is therefore the number of read-separated seeks inside ov_pcm_seek. Every one of them happens in ov_pcm_seek_page (0x72DD00), a rescale64 bisection with a 0xFFFF chunk size that reads forward instead of seeking when the target is within 44,100 samples; the underlying seek runs only when the offset changes (0x72DFB7).

The table holds 5 regions. The seek array at +0x3D8 has 5 dwords before the byte counts at +0x3EC, so a sixth entry overwrites the first byte count. After the merge loop (0x70D00F..0x70D0D2) the region pointers go to +0x400 + i x 8 (0x70D1C7), so a sixth merged region overwrites the count at +0x428, and a seventh the reader pointer at +0x430, which the thread then calls. Emulating the seek and logging on 130 stock looping tracks of the music file gives at most 3 entries (2 in 118 tracks, 3 in 10, 1 in 2) and at most 2 regions after the merge (1 in 120, 2 in 10); 49 other music tracks were not checked. The 85 KOVS in archive 000 all have flags 0x11 (bit 0 set: no loop). A custom looping track stays far inside the limit with one logical stream, regular page sizes and a loop start more than about 1 s (44,100 samples) past a page boundary.

### KTAC

KTAC is Koei Tecmo's AAC container, decoded through Media Foundation's AAC decoder. KtacHdr_Parse 0x730FD0 checks the `KTAC` magic and header fields.

A KTAC with 7 or 8 channels is refused. Both openers (SndStream_Open 0x712800 with config {6, 6}, SndSrc_OpenStream 0x70EA80 with {6, 1}) call SndDec_Open 0x730A50, which refuses a config above 6 and stores it at +0xA0 / +0xA4. The open itself succeeds, because SndHdr_ParseE 0x730920 accepts 1 to 8 channels. The decode thread then passes +0xA0 / +0xA4 to KtacHdr_Parse as limits (call at 0x732CD7), which refuses more channels than +0xA0 (0x731083) or a +0x21 count above +0xA4 (0x7310A8), and the stream stops in its error state (state 4, 0x7342EC) with no sound. SndKtacDec_ThreadLoop 0x732B70 copies each frame into a 0x1200-byte input buffer using the frame size from the file's table, unchecked; a frame above 4,608 bytes overwrites the ring descriptor next to it. If every frame in the loop range has size 0, the buffered-ahead query spins forever.

## Codecs

### Vorbis

The Vorbis decoder is Tremor (the integer, fixed-point Vorbis decoder) with libogg 1.3.x framing. The file layer above it was read as Tremor's own vorbisfile code rather than stock libvorbisfile. It carries no version string; its code dates it between about 2010 and March 2018. Its seek functions follow the vorbisfile API: 0x72D9E0 is ov_pcm_seek and 0x72DD00 ov_pcm_seek_page, which match the libvorbis 1.3.x source line for line (READSIZE 0x400 at 0x72CF19; `offsets[1]` is the start of the last page, 0x72C4F5). Tremor shares that vorbisfile code. It is Tremor's vorbisfile: ov_read 0x72E9F0 is called once (0x70D66D) with four register arguments and none on the stack, returns OV_EINVAL (0x72EA19) when ready_state is below 2, takes int32 PCM from vorbis_synthesis_pcmout 0x736B60 and writes CLIP_TO_15(x >> 9) as 16-bit only. libvorbisfile's ov_read takes seven arguments and converts float PCM, and the binary has no float path.

CVE-2018-5146 is not patched. vorbis_book_decodevv_add 0x7392A0 checks only j < dim in its inner loop and misses the i < offset + n bound; vorbis_book_decodev_add 0x738580 has the same gap. A hand-built or malformed stream whose codebook dimension does not divide the residue partition writes past the per-channel PCM buffers. Streams from a standard Vorbis encoder (libvorbis, oggenc) never trigger it.

### MS-ADPCM

Format code 0x1000 is MS-ADPCM. SndAdpcm_DecodeBlock 0x72BC60, SndAdpcm_DecodeNibbles 0x72BFC0 and SndAdpcm_DecodeToMix 0x72C180 decode it.

| Rule | Why |
|------|-----|
| at most 2 channels | the per-channel decode state is sized for 2; 3 to 8 channels overwrite the stack cookie |
| 2 to 512 samples per block | SndVoice_Render 0x6E7A30 does not bound wSamplesPerBlock; one block overflows the heap scratch, and with 2 or more tracks the 512-sample stack buffer in 0x72C180; 1 sample per block makes the nibble loop run about 2^31 times |
| at most 15 coefficients | the voice parameter block (SndSrc_Configure 0x6E9CC0, test at 0x6EA5EB) refuses 16 or more; 16, which the RIFF parser allows, gives a silent voice |
| predictor byte below 7 | in-memory voices use the built-in 7-coefficient table, indexed unchecked (wrong audio only) |

The RIFF stream parser SndHdr_ParseB 0x709780 refuses more than 16 coefficients (0x709A31) and writes its fields only on success. Only the RIFF MS-ADPCM stream class (vtable 0xA404A8) returns coefficients from its getter (0x7095B0, and only in state 2, which follows a successful ParseB); the PCM, Ogg and KTAC classes return 0. So the three 16-entry copies (SndSrc_StateStep 0x6CF8F0, SndMix_UpdateVoiceParams 0x6D1A10, SndStream_ThreadLoop 0x6D4FE0) cannot overflow.

ffmpeg and the Windows ACM encoder default to 1,012 to 2,036 samples per block at 44.1 kHz. Those files crash the game.

### PCM

Source format codes (format context +0x17C): 1 S8, 2 U8, 3 and 5 S16 LE, 4 S16 BE, 6 and 8 S24 LE, 7 S24 BE, 9 and 11 S32 LE, 10 S32 BE, 12 F32. The 24-bit path at 0x6F9180 zero-extends samples, so every negative sample turns into loud distortion. Use 16-bit or float PCM.

## Mixer, submixes and reverb

The mixer thread (0x6C18F0) drains a command ring and steps parameter ramps (SndRamp_Step 0x704F90, curve kinds 1 to 4) for voices, submixes and the mastering voice. A master-mix voice object takes at most 4 child buses (8 with a flag).

Renderer node types (factory sizes from the effect descriptors):

| Node | Instance size |
|------|---------------|
| Mixer | 0x170 |
| Reverb (software I3DL2) | 0x1380 |
| XAudio2-style reverb | 0x1E0 |
| Compressor | 0x1B8 |
| Equalizer | 0x4D8 |
| Ducking trigger | 0x160 |
| Ducking compressor | 0x1B8 |
| Multi-effect | 0x540 |
| Mastering | 0x158 |

A routing link joins the target's 16-entry input list; when that list is full the link is skipped silently after the old link is removed.

The software reverb (SndReverb_CreateInstance 0x6DA700) takes an I3DL2 parameter set (11 parameters, levels in millibels) for 1 to 8 channels. Its mode field (+0x1228) selects early reflections plus late reverb (0), early reflections only (1) or late reverb only (2). It runs 8-tap early-reflection lines, two pre-delay lines, 12 comb lines and 3 diffusion stages per channel. Audio_SetReverbPreset 0x491390 stores a preset number and applies a parameter set for presets 0 to 4 (`cmp ebx,4` at 0x4913C0). Each set is 11 floats at 0xAD91C0 + 0x2C x preset, with a send gain per preset at 0xAD9178. Send levels run from -100 to 0 dB.

The values below are in the standard I3DL2 order. That order is inferred from the value ranges, not from field names.

| Preset | Room | Room HF | Decay (s) | Decay HF ratio | Reflections | Reflections delay (s) | Reverb | Reverb delay (s) | Diffusion | Density | HF reference (Hz) | Send gain |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 0 | -450 | -800 | 6.0 | 0.9 | -1000 | 0.10 | 500 | 0.05 | 100 | 100 | 5000 | 0.30 |
| 1 | -1000 | -6000 | 4.1 | 0.9 | -2000 | 0.07 | 1500 | 0.025 | 100 | 100 | 15000 | 0.30 |
| 2 | -450 | -1500 | 1.8 | 0.5 | -600 | 0.20 | -1200 | 0.10 | 20 | 100 | 5000 | 0.25 |
| 3 | -500 | -1000 | 1.2 | 0.5 | -900 | 0.07 | -2400 | 0.10 | 20 | 100 | 5000 | 0.30 |
| 4 | -450 | -450 | 3.0 | 0.85 | 0 | 0.179 | -300 | 0.10 | 80 | 100 | 5000 | 0.35 |

The compressor parameter record is +4 threshold, +8 slope above the knee (1 / ratio), +0xC knee width, +0x18 make-up gain, flag bit 0 bypass. Level-to-dB conversion goes through log10f at 0x7568F0. The integer-sample compressor variants ignore the side-chain key input.

Channel conversion kernels handle 1, 2, 6 or 8 source channels into 1, 2, 4, 6 or 8 output channels; any other pair mixes nothing. Output is capped at 8 channels (the output thread at 0x6EBBE0 accepts 2, 4, 6 or 8). Three stock quirks:

- stereo to mono (0x6F3200) writes only the first output sample;
- mono to 8 channels (0x6F37B0) uses a 6-wide stride and leaves part of the buffer unfilled;
- a mono voice on a 5.1 or 7.1 bus overwrites the centre channel where it should add to it.

## Attack shouts and voice sets

An attack's shout is attack record +0x46 (line 0-21) and +0x47 (frame), played by UnitVoice_PlayAttackLine 0x28A860 with its own random and alternate rules, so a shout plays on some swings, not all. The cue is 0x3AF + v x 22 + line, where v is unit table row +8 (D48 +0x19DC8 + id x 0x30): the per-character voice set. The ordinary bank file is 6189 + v, subject to the substitution in CharSound_Request described above. Action events 0x18C-0x19E play lines 0-18. Some lines are fixed by code: 0xD switch during an attack, 0x10 switch-in step or item pickup, 0x11 switch-in arrival, 2 / 3 and 0xF a partner joining a combined Musou, 4-7 falling off the map (7 if the fall kills) and 8 a unit effect timer step. The Duel template (file entry 32 item 20) +0x1A sets the duel-start line. Samurai Warriors 4 uses the same design. Its VOICE.BIN request path (0x4F93E0) carries only battle message-window dialogue, which maps to WO3U's spoken-line system. The attack shout is in the action record: once per action, when f32 +0xD8 is at or below the action time, 0xA9D40 rolls a line from the voice set (unit +0x5D6) and the shout kind (u16 +0xDC). The roll is 0-99 over up to five entries, silence included, from a row at *(table+0x88) + (set x 0x18 + kind + 1) x 0x10, with no cooldown; kind above 0x17 or a result of 0x1B or more is silent. Nobuyuki's file 1953 uses kinds 0-2 on normal attacks, 4 on charge starts, 5 on follow-ups, 6 on hyper attacks and 7 on Musou; 169 of 250 records have no shout. A converter writes +0x47 from SW4 +0xD8 (no shout means +0x46 = 255). The roll table is LINKDATA_1ST file 1628: a u32 count (1,824 = 76 sets x 24 kinds), 12 bytes of padding, then 16-byte rows at (set x 24 + kind + 1). A row holds four {weight A, weight B, line} triples at +0 / +3 / +6 / +9 and a fallback line at +0xC; a line of 0x1B or more is silent. One random 0-99 picks against the cumulative weights; unit +0x1850 bit 1 picks column A or B, which are equal in every row read. Kinds 0-7 are the same for sets 0-69 and never roll silence:

| SW4 kind | lines |
|---|---|
| 0 | line 0 |
| 1 | line 0 70%, line 1 30% |
| 2 | line 0 50%, line 1 50% |
| 3 | line 1 |
| 4 | line 2 |
| 5 | line 3 |
| 6 | line 0 40%, line 4 30%, line 1 30% |
| 7 | line 5 |

On the WO3U side, UnitVoice_PlayAttackLine treats +0x46 as a line index and keeps the last line at unit +0x217. Value 0 plays line 0 40%, line 1 20%, silence 40%; 1 plays line 0 20%, line 1 40%, silence 40%; 2 and 3 alternate against +0x217; 4-7 play line 7 if the unit's life is 0, otherwise the paired partner's current +0x46; 8-21 play as given; 22 and up are silent. There is no cooldown. +0x47 fires when t <= +0x47 < t + step x speed, only for actions 0x80-0x17F, and scales with speed like SW4 +0xD8, so +0x47 = round(SW4 +0xD8).

A converter fills the character's own bank slots with the SW4 lines and avoids 0 and 1 (SW4 kinds 0-17 never go silent) and the code-used slots 4-8, 0xD and 0xF-0x11. SW4's odds can be matched exactly through the bank. The line picks a sound within the cue (0x491CE0, then 0x6C7FE0 allocates the request with +0x30 = -1 and 0xD82A0 sets +0x62 = line). The KWB2 player (0x705720) plays the entry whose index equals request +0x30. Its only writer, 0x705160 in the mixer update, resets +0x30 to -1, then if the sound's flags (u16 +0) have bit 0x20 and it has at least two entries (the tag-group count at +7 if non-zero, else the entry count at +3) it picks by flags & 0x3000: 0x0000 uniform random, 0x1000 random without an immediate repeat, 0x2000 round-robin, 0x3000 always 0. The random source is the MSVC LCG at mixer +0x138, and the last pick is kept at cue record +0x11 + sound index, shared by every unit. With bit 0x20 clear, every entry plays at once. In mode 0x0000, k duplicates out of n entries give odds k / n, so a converter gives each SW4 kind its own free slot with entries in SW4 proportion (kind 1: seven of line 0 and three of line 1; kind 2: one of each; kind 6: four of line 0, three of line 4, three of line 1) and writes +0x46 = that slot. Static read, 30 Nov.

v must stay below 0xB4: rows 0xB4-0xC4 can be addressed as cues, but their bank is refused. The seven missing bank files in the range 6189..6368 correspond to v = 158..164. Some of these IDs still appear in the unit table. Entry 32 item 0 field 2 references voice set 160 seven times, 161 six times and 162 once. Examples include rows 1586, 1775 and 1902 respectively. No unit row references 158, 159, 163 or 164. Check other cue sources before repurposing any of these IDs.

Spoken lines: Voice_FindTable 0x49DD60 and Voice_Play 0x49E1D0 walk the tables; 0x84CA is only a guard and the stock "no line" value. The per-officer line id is officer x 65 + slot (0x2E7AC0), and officers at 150 or more overflow into table 1. The stock id space is full (33,994 entries), so new lines need their own range through a hook rather than a raised immediate. 0x84CA appears at 74 sites in 36 functions: the voice manager (0x49D850, 0x49DD60, 0x49DDC0, 0x49E1D0, 0x48E440), three init routines that store it as "no line" (0x19C9E0, 0x19DEA0, 0x19E220), twelve functions of the customize dialogue editor, the message log (0x394310, 0x3951F0), the Gallery voice pages (0x3C4A60, 0x3C5260, 0x3C6230), CFairyMessageWindow and nine others.

## Hard limits

| Limit | Value | Address | Past it |
|-------|-------|---------|---------|
| voice sets per bank | 64 | SndBank_Create 0x6C62D0 | bank refused |
| channels per voice set | 16 | 0x6C62D0 | bank refused |
| voice pool (A, B, A + B) | 240 | 0x6C62D0 | bank refused |
| source voices per bank | 128 | 0x6C62D0 | bank refused |
| free voice | pool size | 0x6C4FA0 / 0x6E1450 | sound dropped silently |
| renderer graph nodes | 16 | 0x6C0200 | refused |
| KWB2 variation sound index | < 128 | SndVoice_ReserveForRequest 0x705160 | writes past the cue record; 0x87+ overwrites the next cue's bank pointer |
| KWB2 loop points | loop end > loop start | SndVoice_StartFromBank 0x705720 | divide by zero |
| bank / stream header size | >= header length, true | 0x6544B0 / 0x6545D0 / 0x654CB0 | read length wraps |
| MS-ADPCM channels | 2 | 0x72BC60 | stack overwrite |
| MS-ADPCM samples per block | 2 to 512 | 0x6E7A30 / 0x72C180 | heap and stack overflow; 1 hangs |
| MS-ADPCM coefficients | 15 | 0x6E9CC0 | silent voice; the RIFF parser refuses more than 16 (0x709A31) |
| RIFF stream channels | 8 | ImsTrack_Update 0x6CBBD0 | stack overrun |
| Ogg / KOVS channels | 6 | 0x708400 | refused |
| KOVS loop-segment table | 5 entries | seek callback 0x70B740 | count and reader pointer overwritten, wild call |
| KTAC frame size | 0x1200 bytes | 0x732B70 | ring descriptor overwritten |
| KTAC channels | 6 | KtacHdr_Parse 0x731083 on the decode thread | stream stops in its error state, no sound |
| KWB2 sounds per bank | 128 in practice | play path 0x7051D3 (u8 index < count) | no loader cap; stock maximum 128 |
| SE instances | 32 2D + 96 3D | Sound_PlayCue 0x4907D0 / 0x490A80 | new cue dropped silently, unless flagged (then a slot is stopped) |
| Voice-set ids | 0 to 0xB3 | CharSound_Request 0x491A20 | refused |
| PCM sample width | 16-bit or float | 0x6F9180 | 24-bit gives distortion |
| output channels | 8 | 0x6EBBE0 | not supported |
| voice ids | 0x84CA | Voice_Play 0x49E1D0 | refused |
| voice index tables | 32 | VoiceMgr_Init 0x49D5C0 | fixed in code |
| sound banks | 450 | SoundBank_LoadForSlot 0x491630 | falls back to archive 0x182D |
| bank slot groups / slots | 9 / 15 | 0x491630, 0x655B90 | uninitialised release |
| BGM tracks in the G1L | 226 | BGM_OpenG1L 0x48AD80 | header read too short |
| BGM ids | 0 to 0x11C | BGM_Play 0x48B2B0 | used as an unbounded entry index |
| IMS tracks per descriptor | 1 to 16 | 0x70EC70 | refused (-5) |
| stream players per set | 4 | stream set | - |

## Format rules for new audio

1. Encode Ogg / KOVS only with a standard Vorbis encoder (libvorbis, oggenc). Never hand-build or patch Vorbis packets: the decoder carries CVE-2018-5146.
2. Keep Ogg / KOVS streams at 6 channels or fewer, and all streams at 8 or fewer. Prefer KOVS or Ogg for streams, since that path refuses more than 6.
3. Encode MS-ADPCM at 1 or 2 channels, 2 to 512 samples per block, and the standard 7 coefficients. Set the block size by hand; encoder defaults crash the game.
4. Use 16-bit or float PCM. Never 24-bit.
5. In KWB2 banks keep every variation sound index below 128 and every loop end above its loop start.
6. Keep bank descriptors within 64 sets, 16 channels per set, 240 pool voices and 128 source voices.
7. Write true header sizes in KWB2, wave-bank and G1L headers.
8. Keep KTAC frames at 0x1200 bytes or less, at most 6 channels, and never a loop range made only of empty frames.
9. Avoid long looping KOVS streams with a late loop point unless the stream is preloaded.
10. Expect a full voice pool to drop sounds without any error. Leave headroom under the bank's instance and group caps.

## Unknown / unproven

- **Settled:** sound output is always the WASAPI output object (0x6EABB0). XAudio2 2.7 is loaded only for its AudioReverb effect.
- **Settled:** the two ducking flags are independent. +0x29410 (BGM ducked) is set only by 0x48D6F0, which halves the BGM factor (+0x29E28 = 0.5) and mutes voices of kind above 0x1F; 0x48D7E0 clears it, as do 0x457E30, 0x45BAD0 and the sound settings window (CSoundSettingWin vf13 0x31AED0). +0x29411 (event-scene silence) is set only by 0x48D8F0 (from 0x1C9830 and 0x2D3C10), which sends command 0x1E to voices of kind above 0x14 and resets the cue tables, and cleared only by 0x48DB40 (from 0x1C9830, 0x1CB730, 0x2D5820 and EventMainRoutine vf1 0x2D5B20). While it is set, 13 sound-effect and cue functions return early. Both start at 0 at audio set-up (0x48C640). These flags are separate from the mixer's DuckingTrig and DuckingComp nodes (0x6D7260 / 0x6D7200), which SndMix_ApplyFlagsB (0x702C30) builds into the mixer graph only when its config byte 6 is set; the game sets it: device set-up 0x278100 writes 1 to config +0x18 (uint index 6) at 0x2783C5, so DuckingTrig, DuckingReverb and one DuckingComp are always built. The routine at 0x6546F0 calls 0x6BAE80 at 0x6547FC and 0x6BAD80 at 0x654870 on different paths. Both call 0x6C3370, which calls 0x703000 at 0x6C337D. That routine calls 0x702C30 at 0x70304B. A separate path runs 0x6C35F0 -> 0x702B70 -> 0x702C30. The graph (0x702C30, configured by 0x278100 with flags 0x4180000 at 0x2783B1) has nodes 0 Movie, 1 Reverb, 2 DuckingTrig, 3 DuckingReverb, 4 DuckingComp, 5 MasterFx and 6 Mastering; Movie, Reverb and DuckingComp feed MasterFx, DuckingReverb feeds DuckingComp, and MasterFx feeds Mastering. The system targets (0x703300) are +0x2D0 dry (MasterFx), +0x2D4 Reverb, +0x2D8 DuckingTrig, +0x2DC..+0x2E8 comps 1-4, +0x2EC DuckingReverb and +0x2F0 / +0x2F4 the send levels. A bank voice (0x705720) takes its send mode from request +0x7C when it is 1..6, else from KWB2 byte +0x10 (default 1), and a mode whose node is missing falls back to 1: mode 1 sends dry to MasterFx and wet to Reverb, mode 2 adds a key send to DuckingTrig, mode 3 sends dry to DuckingComp and wet to DuckingReverb, and modes 4-6 fall back to 1. Request +0x7C comes from play-params +0x18 (0x6C82A0), whose only callers 0x4907D0 / 0x490A80 set 1 for cues below 0x15 or in 900..942 and 3 otherwise, so the KWB2 byte is never used in stock (206 banks hold 1, banks 6075, 6089 and 6114 hold 0). Every sound-effect cue of 0x15 or above outside 900..942 therefore goes through DuckingComp and DuckingReverb, and the bank path never keys DuckingTrig. DuckingComp (graph kind 5; 0x1B8 bytes, created by 0x6D7FC0, vtable 0xA3EC58) is the plain compressor (0x6D7BE0) with its own pull slot 0x6DE390, which mixes every input except DuckingTrig inputs; a DuckingTrig input only sets the key flag +0x1B1 (0x6DE490) while the trigger's +0x148 is set. Its parameters (command 0x8002) are +0x158 flags (bit 0 bypass, bit 1 RMS detector, else peak), +0x15C threshold, +0x160 slope, +0x164 knee in dB, +0x168 / +0x16C attack / release and +0x170 output gain. With no key, the callback forces slope 1.0 for the DSP 0x71A3F0 and restores it, so only the output gain applies; with a key, the DSP reduces by (threshold dB - level dB) x (1 - slope) above threshold with a soft knee, smoothed by attack / release. In stock, 0x703300 sends flags 0 and output gain = user value +0x3A0 x 0.5 and sets each comp's output-link volume to 2.0 (vf +0x18 0x6DEDF0, applied by the mixer 0x6DCDF0), and the sound manager init 0x49BEE0 calls SetDuckingComp 0x6C3E80 with slope 1/3, threshold -29 dB, attack 0.2, release 1.0 and gain 2.0. So with no key, mode-3 sends come out at x 2.0 (+6 dB): the node is not neutral. With a key it adds a 3:1 compressor above -29 dB. DuckingTrig (0x160 bytes, create 0x6D83B0, callbacks 0x6DCA50 / 0x6DCA80) holds +0x148 (key active) while the time below threshold is shorter than hold x rate; command 0x8003 sets threshold and hold, and 0x49BEE0 calls SetDuckingTrig 0x6C3FF0 with -18 dB and hold 0.1. Only send mode 2 keys DuckingTrig. Statically, the known source modes are: a source's mode (+0x1A4, copied by 0x6CE480 from a block filled by 0x70E670 / 0x70E770 from caller byte +0x1C) comes only from the event sound 0x2CB9A8 (mode 1) and the voice lines 0x49D850 (on the normal path (record +0x14 != 0) + 1, on the matrix path selected for P1 by 0x49DE80 (record +0x14 == 0) + 2). Ducking does fire in stock, and live runs show it is keyed by a sound source, not a stream: during battle dialogue SndSrc_StateStep (0x6CFDB2 -> 0x6CFEEA) sends mode 2 about every 7 s from one source object, with the system targets set to DuckingTrig (+0x2D8 = 2), DuckingComp (+0x2DC = 4) and DuckingReverb (+0x2EC = 3), and the DuckingComp key (0x6DE490) fires only in the span after those sends. Streams used mode 3 and never reached the stream key send (0x6D62BF). The source is a voice line: 0x49D850 on its normal path (0x49DC9A -> 0x6BB280) plays voice record 0 (manager +0x128), sound index 6, about every 7 s from battle start, and its mode is (record +0x14 != 0) + 1, where record +0x14 (manager +0x13C) is non-zero in battle. The missed writer is VoiceMgr_SetPlayParams 0x49DEF0, which stores a duck byte (its 7th argument) at record +0x14 through a lea-based pointer (0x49DF06, 0x49DF63), alongside volume (+0x134), +0x150, +0x138 and the +0x140 flags. All its callers pass 0 except the play-on-player-0 path 0x49E460, whose only non-zero caller is the battle message-window voice queue 0x19DF60 (duck byte 1 set at 0x19E070, volume 1.0). That queue's entries (0x23C bytes, state +0, voice id +0x14) set the portrait (0x2E9200), play the line on player 0, then wait and show the text (0x2E9340); it is fed from 0x19E660 / 0x19D7E0 (from 0x225E30 and 0x1C0A2B). With the byte at 1, 0x49D850 picks mode 2 on both paths, so the line plays dry to MasterFx, sends to Reverb and keys DuckingTrig; it stays 1 until the next call for player 0.

In stock, then: while a battle message-window voice line plays, plus 0.1 s after it falls below -18 dB, DuckingComp compresses every mode-3 send 3:1 above -29 dB (attack 0.2 s, release 1.0 s). Mode-3 sends are sound-effect cues of 0x15 and up outside 900..942 and player-1 matrix voice lines; the rest of the time they pass at x 2.0 (+6 dB). Event sounds use mode 1. The roughly 7-second spacing seen live is the opening dialogue, not a timer: trigger action 1390 (0x186E10; args +4 slot, +8 ping, +0xC flag, +0x10 line) looks up voice id [D28 + 0x9CB30 + line x 4] and queues it (0x1863F0), and Trig_Run 0x197E50 calls the gate 0x19DDE0 before every action of a trigger below id 6000, which waits while a window, a queue entry, the event-scene mode bits or the player-0 voice is busy. The queue then runs state 1 (play with duck byte 1, at 0x19E092), state 2 -> 3 once loaded or after 0xB4 frames (opens the window, 0x2E9340) and state 3 -> 0 when player 0 stops; the window step 0x2EA000 holds at least 0x80 frames (0x100 for voice ids 65000-65099). In Free Mode scenario 347 (entry 5448) the lines are voices 31666-31671 (bank 14737 sub-files 2575-2580, KOVS at 48 kHz, 6.6-8.5 s each), and the live spacing equals each line's length plus about 0.3 s. A full live run played five of them through 0x19E092: 31666, then 31668-31671 (gaps 7.0 / 8.8 / 7.1 / 7.0 s). 31667 (trigger 10, line 1) did not play, so the third line heard is trigger 11's line 3 (31669). The logged "sound index 6" is a play-flags dword, not an index: 4 + 2 x (record +0x140 bit 4) (0x49DB01..0x49DB09), always 6 here; 0x6CF8F0 reads its bits 14-15 as the start-offset unit and copies bit 1 for mono sources. Trigger 10 needs character 51 in neither team, and the test team (89, 136, 51) has him, so it cannot fire there (condition layouts in 15-scripts-and-events.md).
- **Settled:** D28 +0x1770D0 is written at 0x22DA2F and 0x22DE59. D28 +0x176BD0 is a battle-result object (two 0x268 side records, state +0x4D0, winner +0x4D8, flag +0x504, saved BGM +0x500). States 0xD / 0xE of 0x22BA40 save the current BGM ([0xBC8270] +0x148), and 0x1BF870 restores it.
- **Settled:** the Vorbis file layer is Tremor's vorbisfile, not libvorbisfile: its ov_read (0x72E9F0) has Tremor's four-argument, integer-only form (see Codecs). CVE-2018-5146 is unpatched.
- **Settled:** the archive 0x182D fallback for banks of 450 or more is dead code. SoundBank_LoadForSlot refuses bank 450 and up at 0x4916B7 before the fallback is reached.
