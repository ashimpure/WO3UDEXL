# Sound: KTSL2, KWB2 banks, voices and streams

This file covers sound in Warriors Orochi 3 Ultimate: the KTSL2 sound library, KWB2 wave banks, voice pools, voice lines, music and other streams (Ogg, KOVS, RIFF, KTAC), the codecs, the mixer, submixes and reverb, and the format rules for replacement or new audio. Checked in WO3U PC (Steam, current build).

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

VoiceMgr_Init 0x49D5C0 loads archive entries 0 to 31 at start-up and keeps them in memory. Each one is an index table: u32 entry count, u32 0, then count x (u32 offset, u32 size). The offsets are 0x800-aligned and point into a separate stream file that holds the audio. Table t's clips live in archive 003, id 14718 + t. Together the 32 tables hold 33,994 entries, exactly the voice id cap.

### Per-character and shared banks

SoundBank_LoadForSlot 0x491630(manager, player < 9, category < 15, bank < 450) loads bank k from archive id 6075 + k, except banks 439 to 449, which come from 0x52D0 + k (the DLC block). A bank of 450 or more falls back to archive 0x182D. The 9 x 15 table at manager +0x18 remembers what each slot holds. Battle teardown unloads the bank ids it finds below 0x1C2. The library slot functions (SndLib_LoadBankSlot 0x655B90 and its clear functions) assume group < 9 and slot < 15 and a non-null bank; a failed lookup releases an uninitialised pointer pair.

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

The cue record is 0x98 bytes with a 0x80-byte array at +0x11. SndVoice_ReserveForRequest writes the chosen variation at +0x11 + sound index, bounded only by the bank's sound count. A sound index of 0x80 or more writes past the array; 0x87 or more overwrites the next cue's KWB2 pointer. SndVoice_StartFromBank 0x705720 divides by (loop end - loop start), so equal loop points divide by zero.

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

Sound_PlayCue 0x4907D0 is the common entry point for cues (221 callers). Cues 0x3AF to 0x149C get a different default gain in the 3D play path. The SE manager masks the channel cue with 0xFFF, so cues 0x1000 to 0x149C collide with low cue numbers in its lookups. Effects can carry their own sound (see the effects file: sound id = 0x331 + a byte from the effect definition table).

The IMS player (voice lines and event-scene sound) uses 1 to 4 voices per player. A play request takes a free voice from the caller's mask or steals the oldest track. IMS bank descriptors accept 1 to 16 tracks (0x70EC70).

## Voice lines

Voice_Play 0x49E1D0(manager, player 0 or 1, voice id) refuses a player above 1 and a voice id above 0x84C9. The 32 index tables form one voice id space. A missing clip falls back to archive id 14750. Each voice played sets a bit in the gallery's "heard" bitset. New voices need an index-table entry and data appended to the matching stream file; the table count of 32 and the 0x84CA cap are fixed in code.

## Streams

### Music: bgm\BGMLink.g1l

BGM_OpenG1L 0x48AD80 opens the loose file `bgm\BGMLink.g1l` and reads a fixed 0x3A0-byte header: `_L1G0000`, u32 file size, u32 header size 0x3A0, u32 codec (10 = KOVS), u32 track count (226), then 226 u32 offsets. Every track is a KOVS stream. More than 226 tracks needs a larger header read in BGM_OpenG1L.

BGM_Play 0x48B2B0 takes ids 0 to 0x11C (285 ids) and hands the id unchanged to the stream player as the G1L entry index, with no bound. Ids 0x4F to 0xB2 and 0xEB to 0x11C are DLC tracks and play only when the DLC is owned.

ATStream_Create 0x497320 builds the music player and starts the "ATStreamPlayer" thread (64 KB stack) on ATStream_ThreadMain 0x498060. The thread's state field: 0 quit, 1 idle, 2 starting, 3 playing, 4 stopping. Request flags carry play, stop, volume ramps, six per-channel ramps and loop on / off.

Other KOVS streams sit in the archives (archive 000 holds 85, archive 003 holds 33, ids 6514 onward) for jingles and event audio. EventSound_LoadStream 0x2C86A0 reads archive 6514 + id into memory and wraps it in a stub `_L1G0000` header; the streaming voice players use the same stub-header trick.

### Stream players

A KTSL2 stream set is a worker thread and up to 4 players (selected by a 4-bit mask). Each player has a 3-buffer ring, 6 sends and 2 matrices. A file cacher with its own worker feeds them. The stream decoders behind them:

| Format | Decoder vtable | Channel limit | Notes |
|--------|----------------|---------------|-------|
| RIFF PCM / float | 0xA403F8 | none in the parser (0x709DD0 only checks non-zero) | more than 8 channels overruns the send matrix in ImsTrack_Update 0x6CBBD0 |
| RIFF MS-ADPCM | 0xA404A8 | none in the parser (0x709780) | the decoder itself is sized for 2 channels |
| KOVS / Ogg | 0xA40558 | 6: SndStream_DetectFormat 0x708400 refuses more (-0x22); the opener passes 6 | the stream object allows 6 planes of up to 8 channels |
| KTAC (AAC) | 0xA417E0 | header check 0x730920 accepts 1 to 8; the openers build the decoder for 6 | frame buffer 0x1200 bytes |

ImsTrack_Update 0x6CBBD0 copies a send matrix of channels x outputs x 4 bytes into 65-float stack slots. The channel count comes from the file header and is not capped on this path. SndMix_BuildPanMatrix 0x70EE20 limits the output count to 1 to 8 but not the input count, and any input x output product above 64 writes past a 64-float matrix. The renderer voice rejects more than 8 channels later, after the overrun has happened.

### KOVS

KOVS is Ogg Vorbis with a 0x20-byte header: magic `KOVS` (0x53564F4B), u32 data length, flags, and a key length of 0x100; the first 0x100 bytes of the Ogg data are XORed by position. A plain Ogg file (`OggS` at offset 0) is also accepted, with no key. SndOggStream_ThreadBody 0x70CC80 runs the decode.

The KOVS seek callback 0x70B740 records loop-start seeks in a table of 5 entries (+0x3D8 / +0x3EC / +0x400, count at +0x428). Each seek during loop-start handling adds an entry with no bound. A sixth merged region overwrites the count, and a seventh overwrites the reader pointer at +0x430, which the thread then calls. The trigger is a looping KOVS stream that is not fully preloaded and whose loop-start seek reads 6 or more separate regions (a long file with a late loop point).

### KTAC

KTAC is Koei Tecmo's AAC container, decoded through Media Foundation's AAC decoder. KtacHdr_Parse 0x730FD0 checks the `KTAC` magic and header fields. SndKtacDec_ThreadLoop 0x732B70 copies each frame into a 0x1200-byte input buffer using the frame size from the file's table, unchecked; a frame above 4,608 bytes overwrites the ring descriptor next to it. If every frame in the loop range has size 0, the buffered-ahead query spins forever.

## Codecs

### Vorbis

The Vorbis decoder is Tremor (the integer, fixed-point Vorbis decoder) with libogg 1.3.x framing. The file layer above it also runs on Tremor; it is not stock libvorbisfile. It carries no version string; its code dates it between about 2010 and March 2018.

CVE-2018-5146 is not patched. vorbis_book_decodevv_add 0x7392A0 checks only j < dim in its inner loop and misses the i < offset + n bound; vorbis_book_decodev_add 0x738580 has the same gap. A hand-built or malformed stream whose codebook dimension does not divide the residue partition writes past the per-channel PCM buffers. Streams from a standard Vorbis encoder (libvorbis, oggenc) never trigger it.

### MS-ADPCM

Format code 0x1000 is MS-ADPCM. SndAdpcm_DecodeBlock 0x72BC60, SndAdpcm_DecodeNibbles 0x72BFC0 and SndAdpcm_DecodeToMix 0x72C180 decode it.

| Rule | Why |
|------|-----|
| at most 2 channels | the per-channel decode state is sized for 2; 3 to 8 channels overwrite the stack cookie |
| 2 to 512 samples per block | SndVoice_Render 0x6E7A30 does not bound wSamplesPerBlock; one block overflows the heap scratch, and with 2 or more tracks the 512-sample stack buffer in 0x72C180; 1 sample per block makes the nibble loop run about 2^31 times |
| at most 15 coefficients | the voice parameter block (SndVoice_SetParams 0x6E9CC0) refuses more; 16, which the RIFF parser allows, gives a silent voice |
| predictor byte below 7 | in-memory voices use the built-in 7-coefficient table, indexed unchecked (wrong audio only) |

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

The software reverb (SndReverb_CreateInstance 0x6DA700) takes an I3DL2 parameter set (11 parameters, levels in millibels) for 1 to 8 channels. Its mode field (+0x1228) selects early reflections plus late reverb (0), early reflections only (1) or late reverb only (2). It runs 8-tap early-reflection lines, two pre-delay lines, 12 comb lines and 3 diffusion stages per channel. Audio_SetReverbPreset 0x491390 stores a preset number and applies a parameter set for presets below 5. Send levels run from -100 to 0 dB.

The compressor parameter record is +4 threshold, +8 slope above the knee (1 / ratio), +0xC knee width, +0x18 make-up gain, flag bit 0 bypass. Level-to-dB conversion goes through log10f at 0x7568F0. The integer-sample compressor variants ignore the side-chain key input.

Channel conversion kernels handle 1, 2, 6 or 8 source channels into 1, 2, 4, 6 or 8 output channels; any other pair mixes nothing. Output is capped at 8 channels (the output thread at 0x6EBBE0 accepts 2, 4, 6 or 8). Three stock quirks:

- stereo to mono (0x6F3200) writes only the first output sample;
- mono to 8 channels (0x6F37B0) uses a 6-wide stride and leaves part of the buffer unfilled;
- a mono voice on a 5.1 or 7.1 bus overwrites the centre channel where it should add to it.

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
| MS-ADPCM coefficients | 15 | 0x6E9CC0 | silent voice |
| RIFF stream channels | 8 | ImsTrack_Update 0x6CBBD0 | stack overrun |
| Ogg / KOVS channels | 6 | 0x708400 | refused |
| KOVS loop-segment table | 5 entries | seek callback 0x70B740 | count and reader pointer overwritten, wild call |
| KTAC frame size | 0x1200 bytes | 0x732B70 | ring descriptor overwritten |
| KTAC channels | 6 | decoder openers | not proven safe above 6 |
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

## Settled since first publication

- The three MS-ADPCM coefficient copies are safe. The count only comes from SndHdr_ParseB, which refuses more than 16 (0x709A31), and the voice path refuses 16, so 15 is the usable maximum.
- KTAC with 7 or 8 channels is refused (decoder limit 6, constructor 0x730400, rejected at 0x731083) and plays silence.
- The SE pool is 32 2D instances (cap at 0x490905) plus 96 3D instances (cap at 0x490C9E). When the pool is full a new cue is dropped, unless it is flagged or looping; those steal a slot.
- The KWB2 loader does not cap a bank's sound count. The largest stock bank has 128.
- CharSound_Request accepts voice-set ids 0 to 0xB3 (bank = id + 0x72). Id 0xB4 maps to bank 450, which is refused.
- A looping KOVS stream can have at most 5 seek regions; a sixth corrupts +0x428. Stock looping tracks use at most 3. The seek routine 0x72D9E0 is ov_pcm_seek and matches libvorbis 1.3.x.
- The battle BGM is D28+0x160FF0. It is set from scenario +0xBA (at most 0x11C) by 0x2616F0, by trigger action 70 or by event scripts, and reset to 0x11D. D28+0x1770D0 is never written.

## Unknown / unproven

- **Unproven:** whether the XAudio2 path or the WASAPI output object plays on a given machine. Settle by tracing which output object the renderer creates at start-up.
- **Unproven:** the contents of the five reverb presets, and the pairing of the two ducking flags used by the game's enter-duck and leave-duck functions.
