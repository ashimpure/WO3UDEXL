# Engine, boot order, threads and memory

This file covers the layout of the WO3U executable, what runs from process start to the first menu, the main loop and its frame timing, the threads the engine starts, its heaps and fixed arenas, and the C runtime behaviour that decides how the game dies. Reference version: WO3U PC (Steam, 11 December 2026 capture, app id 1879330).

Every address here is an RVA (offset from the start of the loaded exe). Add the module base the game was loaded at; with the usual image base that is 0x140000000 + RVA, but ASLR (Windows loading the exe at a random base) moves it. On disk the code section is encrypted by SteamStub (see 03-copy-protection.md), so all of this was read from a memory image of the running game, taken after the stub had decrypted the code. The `.data` section records the state at capture. In the first 0x34400 bytes at RVA 0xB8B000, 195,016 bytes match the disk section and 19,000 differ. A difference can reflect relocation or initialization as well as gameplay.

## The executable

The game is a 64-bit MSVC build on Koei Tecmo's own engine library, ktgl (Koei Tecmo Game Library), drawing through Direct3D 11. The clean image contains 1,136 virtual tables associated with 1,129 distinct MSVC run-time type descriptors. The count uses self-referencing x64 complete object locators and aligned pointers to them immediately before the tables. Walking consecutive pointers into `.text` gives 3,664 distinct target addresses. Shared implementations count once and separate adjustment thunks can count separately from the methods they call.

The PE header reports linker version 14.16. The executable contains C runtime startup code and an inflate 1.2.3 identification string (version at 0xA4F1D9). The sound chapter covers the integer Vorbis decoder and KTSL2.

The PE imports D3D11CreateDevice through 0x7826E8 and Media Foundation functions from MF.dll, MFPlat.dll and MFReadWrite.dll. XAudio uses a runtime load. At 0x6C01A8 the code takes the address of the UTF-16 name `XAudio2_7.DLL` at 0xA3D9A8 and calls LoadLibraryExW through 0x7822C8.

| Region | RVA | Notes |
|---|---|---|
| `.text` (code) | 0x1000, virtual size 0x7803D8, on-disk raw size 0x780400 | Encrypted on disk. Exit callbacks include 0x780740 (registered at 0x4C70F) and 0x7813CC (registration tail jump at 0xB0E7). The latter ends at the final byte of the section, 0x7813D7 |
| Import address table | 0x782000, directory size 0x7E8 | e.g. GetModuleHandleA 0x782140, GetProcAddress 0x782228, LoadLibraryA 0x782230, GetModuleHandleW 0x7822E0 |
| C initializers | 8 pointers at 0x782AD0..0x782B08 | 0x741CCE calls 0x75B2A0 first. A nonzero result stops the walk and the startup path returns 255. |
| C++ initializers | 88 pointers at 0x782800..0x782AB8 | 0x741CEF calls 0x75B228 after the C initializers succeed. The walker skips null entries and ignores callback results. |
| TLS directory | 0xAEDBB0 | The first pointer in the callback array at RVA 0x782B20 is null in the reference image |
| `.pdata` (unwind table) | 0xEFE000, size 0x4F464 | 27,059 RUNTIME_FUNCTION entries |
| `.bind` (SteamStub) | 0xFAC000, size 0x32718 | Copy protection stub. The PE entry point 0xFAC310 is here |

`.pdata` holds one RUNTIME_FUNCTION entry (start, end, unwind info) per function or function part. Of the 27,059 entries, 12,297 have UNW_FLAG_CHAININFO set. Each chained record points to a triple present in the same runtime function table. Following every chain to its end gives 14,762 distinct root entries. A chain can represent a separate portion of a function, so the entry count is not a function count. Simple leaf functions can omit unwind entries, so a walk of `.pdata` can miss them. Thirteen entries cover switch jump tables and index bytes that MSVC placed inside a function's range.

The compiler also generates two kinds of tiny code that show up between functions:

- Exception cleanup code varies. At 0x780260 the helper loads RCX from [RDX+0x40], adds 0x40 and jumps to 0x6E49F0. At 0x780250 it loads the pointer without an add, and at 0x7801E0 it takes the address of [RDX+0x50] instead. Within [0x770000, 0x780740), a byte scan for these three forms with an E9 jump finds 1,007, 686 and 261 matches respectively (8- or 32-bit displacements and add immediates). These are pattern counts. They cannot by themselves establish the number of unwind handlers.
- Exit-time destructors registered with `atexit` include callbacks in the final part of `.text` (0x780740..0x7813D7 inclusive). Normal exit processes registrations in reverse order. The last stub begins at 0x7813CC.

## Boot order

1. Windows maps the exe and runs the `DllMain` of every statically imported DLL. A DLL that the exe imports (or that a loader places in its import path) runs here, before any game code and while `.text` is still encrypted.
2. The PE entry point 0xFAC310 calls the SteamStub thunk at 0xFAC315, which runs the unpacker at 0xFAC3D0. The unpacker decrypts `.text`, fills the import table and jumps to the original entry point. Details in 03-copy-protection.md.
3. The original entry point is `mainCRTStartup` at 0x741DEC. It calls `__security_init_cookie` (0x74257C, which seeds the stack-guard value) and then tail-jumps at 0x741DF9 to `__scrt_common_main_seh` (0x741C78).
4. The C runtime runs the static initializers. The two walks use half-open ranges [0x782AC8, 0x782B10) and [0x7827F8, 0x782AC0), each beginning with a null slot. Many of them build a global object and register its destructor with `atexit` (0x741B38).
5. `__scrt_common_main_seh` calls App_Main (0x277980) at 0x741D79. App_Main calls 0x2E1A80 at 0x277D3B. That routine calls App_Boot at 0x2E1C69.
6. App_Boot (0x2DF210) calls `GetSystemTime` at 0x2DF280 with a buffer at RSP+0x50, then `GetSystemTimeAsFileTime` at 0x2DF28B with a separate buffer at RSP+0x48. The RNG seed at 0xC0746C comes from the low **32 bits** of the second buffer (load at 0x2DF291, store at 0x2DF295). Next come the memory-block static (0x4E1670), the 40 MiB sub-allocator on the main heap (Heap_InitSub, 0x4E1900) and the input globals. In 0x4E2F40 the 0x918-byte pad allocation includes two sets of 60 entries at +0x180 and +0x540, each with stride 0x10.
7. File_MountAll (0x2DDF30) opens the archives, loads their indexes and starts the FileReader, FileWriter and BackRead threads (02-archives-and-files.md). It runs inside step 6: App_Boot calls it at 0x2DF2C4, after Heap_InitSub, the input globals and the copy of the language setting into scene manager +0x24, and before it allocates the global managers. If it returns false, App_Boot fails (0x2DF2CB).
8. The start-up station (0x2E1F30) builds the remaining globals and loads file 43, the battle notice templates (Boot_LoadFile43, 0x2E7390, called at 0x2E26EE). It runs later, as a background job: a frame method (0x2E4D20) queues the station with Job_Add at 0x2E4DC2 when frame +0x15628 is 1, waits under Scene_RunLoop for job state 3, then removes it.
9. The scene dispatcher (0x2E08C0, 11 scene slots; it has no case for scene 6, see 16-ui-and-menus.md) runs the title screen, and from then on every scene through Scene_RunLoop.

At exit, App_Main calls App_Shutdown (0x2E1D40) at 0x277DB5. It runs 0x2118F0, then App_FreeWorldGlobals (0x2E0290), then App_FreeGlobals (0x2DFB20), which waits for background jobs, calls into the DLC content registry (0x2739F0), frees the net system object and the global blocks, and ends on a job wait. App_Main calls the CRT `exit` (0x751AA0) with status zero at 0x277E19. The CRT then walks the onexit table (0x75AAE8) and runs the exit-time destructors. Those stop and join the file worker threads, free the eight archive readers, shut down the net system, release the main heap and its sub-allocator, stop the three save-data workers, unregister the four Steam stats callbacks and reset the post-effect creator singletons. None of them touches unit, character, weapon or costume tables.

## Main loop and frame timing

Scene_RunLoop (0x2E0EE0) takes a scene manager and a frame. Frame size varies by scene. Four examples exceed 0x16FC8 bytes.

| Scene | Allocation size | Allocator call | Scene_RunLoop call |
|---|---|---|---|
| Battle | 0x2D538 | 0x36D41A | 0x36D47C |
| Character select | 0x9CE78 | 0x36C8C4 | 0x36C909 |
| Battle result | 0x80950 | 0x36C9FA | 0x36CA42 |
| To camp | 0x212AF0 | 0x416A60 | 0x416AD6 |

If manager +0x21 is already nonzero, the routine writes 5 to frame +8 and returns 5 before registration or entry. Isolated emulation confirmed this for all 255 nonzero byte values. With the flag clear it stores the frame pointer at manager +0x18, clears frame +8 and calls the enter method at 0x2E0F9C (vtable +0x60). It checks the flag again immediately after the call. The tick loop continues while the frame result remains zero.

| Result (frame +8) | Meaning |
|---|---|
| 0 | Still running |
| 1 | Next / OK |
| 2 | Back / cancel |
| 4 | Quit to title |
| 5 | Application closing (set at once when scene manager +0x21 is set) |

Selected Scene_RunLoop calls in code order (some depend on the path taken):

1. Input_UpdateAll (0x4E1C90): DirectInput keyboard and mouse, and XInput pads.
2. The scene's update, the 20 window lists, the 2D draw and the sound update. The frame indicator (0x1FF730, a pulsing icon with text, most likely the save / load indicator) and the background job pump also run every tick.
3. `SteamAPI_RunCallbacks` through its import slot at 0x2E168C.
4. Render and present (call at 0x2E16A3 to 0x6550E0).
5. The frame limiter.

The limiter reads the frequency from [0xBBF7E0] + 0x18. For ordinary positive steps its deadline in counter ticks is `min(previous, now) + floor(frequency × step / 60.0)` (0x2E16B3..0x2E1712). The initial comparison accepts equality. While early, it calls Sleep(0) and reads the clock again. The wait also exits if the clock goes backwards below the saved baseline. Clock_Now (0x566F10) uses QueryPerformanceCounter if the byte at engine globals +0x12 is nonzero, otherwise it calls 0x758A38. This loop alone cannot establish CPU utilization or how long Present blocks.

| Variable | RVA | Meaning |
|---|---|---|
| Requested frame step | 0xBA5368 | Written by code that wants a new rate |
| Current frame step | 0xBA536C | Compared with the request at 0x2E13F9 and updated on change at 0x2E1404. 1 = 60 fps, 2 = 30 fps |
| fps (int) | 0xBA5374 | 60 / step |
| fps (float) | 0xBA5370 | Integer quotient converted to float (0x2E1413..0x2E142A). Step 7 gives 8.0. |
| Scene time scale | 0xB906C0 | Multiplies the step in the scene clock (0x9C2E0) |

After updating the step, Scene_RunLoop calls 0x5443F0 at 0x2E143A if the renderer exists. It stores the step at renderer +0x308C, clamping negative signed values to zero. Isolated tests covered nine step updates, 162 deadline calculations and eight interval stores. Gameplay timers subtract the frame step every tick (the scene clock adds step x time scale). Changing the 60.0 in the limiter alone therefore speeds the whole game up; the step and every timer move together.

FrameRate_SetMode (0x27B810) accepts only 0 and 1 as unsigned inputs. It saves the option at VideoSettings +0x38. Mode 1 or a nonzero byte at +0x78 requests step 2 (30 fps), otherwise it requests step 1 (60 fps). The store at 0x27B85B updates 0xBA5368. When a renderer exists this routine passes **1** to 0x5443F0 at 0x27B886 in both modes. The scene loop can later pass the changed step. Ten emulated cases covered both override states, both valid options and three rejected values. The battle loader (0x1C4E90) skips the step write at 0x1C51E9 when byte 0xBED97C is clear. The battle main routine tests that byte at 0x1BF31C and mode bit 56 at 0x1BF32A before it can force step 2. With that byte clear, both paths preserved the incoming request in isolated tests. The movie path at 0x2ECE21..0x2ECE48 instead writes step 1 or 2 from the graphics option and override. The tests covered both starting steps and all four combinations of option and override for those three branches. Other writes occur at 0x1C0BCB, 0x2CB906 and 0x485764.

The input timer uses QueryPerformanceFrequency (init 0x27C510) and QueryPerformanceCounter. Init stores the frequency at +0, the initial count at +8, a single-precision reciprocal at +0x2C and the ready flag at +0x39. The delta function (0x27C570) takes a new reading at +0x10, writes the difference in ticks at +0x20 and advances +8. It promotes the reciprocal to double before multiplying by the tick difference. It stores seconds at +0x30 even when byte +0x38 makes it return 0.0. This was checked with 24 emulated deltas using controlled counter readings. The four direct call sites are 0x275971 and 0x276DEC for init, 0x275E48 and 0x27705E for delta.

At the end of every CMainRoutine tick (17 tail jumps, 0x1C5544..0x1C592C) the game calls 0x33C940. It acts only while the online flag 0xBED97C is set and the battle object 0xBC8118 exists with +0x3E0 set or state +0x20 not 0 or 6. While Mode bit 9, 23 or 26 is set (mask 0x4800200), it sets battle +0x388, moves +0x08 into +0x129A90 and clears 0xBC4D00 +0x2BC0; when all three are clear it restores them. Bit 23 marks online play, bit 26 a short event (set by CShortEvCommon vf3 0x1A1E30), and bit 9 an in-battle movie.

The Mode object (getter 0x1BBC30, pointer at 0xBC2D18 to 0xC75340 in the clean capture) holds the current flags (u64 at +0), a pending set mask (+8), a pending clear mask (+0x10) and the previous flags (+0x18). The commit paths at 0x1C5794, 0x2D3E56 and 0x45A9E5 save the old flags at +0x18, write `(old | set) & ~clear` at +0 and zero both masks. **Clear wins** when both masks request the same bit. Isolated emulation checked all eight combinations of old, set and clear for each of 64 bit positions on all three paths.

The movie bits work as a chain. Action 60 (0x188330) reads the movie id directly from action +4. Action 80 (0x18C610) looks up an event. Its movie branch requires an event index in 0..86, kind 3 and an id in 0..41. Both handlers skip the request with mode bit 1 set. Action 80 also checks mode bit 18 and excludes scenario values 356 and 357 at mode +0x24.

For these offline paths, 0x188240 suppresses a request when the movie's bit at GD+0x33B68 and option bit 2 at GD+0x5136C are both set. Otherwise the handlers can write the id to [0xBC80E0]+8, set pending mode bit 10 and write 15 to both fade counters (+0xA4 and +0xA8). Isolated tests covered 144 combinations of action, movie id, seen state, option and mode flags using synthetic event rows. The ThreadUpdate job 0x1C08E0 waits for the fade and the back-read thread, then queues a clear of bit 10 at 0x1C13B1 and a set of bit 9 at 0x1C13BE. CMainRoutine vf1 case 4 runs the movie, and when it ends queues a clear of bit 9 (0x1C5703) and a set of bit 11 (0x1C5710) and calls 0x2F8A90; 0x1C08E0 clears bit 11 after the fade.

The GPU timer at 0x5429A0 also spins on `Sleep(0)`, but only when the GPU is a full ring of timestamp queries behind.

## Threads

Several workers use ktgl_CreateThread (0x566BA0), which calls the CRT thread routine at 0x758060 with creation flag 4 at 0x566C69 and calls ResumeThread at 0x566D0D. The movie clock calls 0x758060 directly at 0x6A8B20. For the ktgl path, thread names are set by the thread entry trampoline (0x568290) with the debugger name exception 0x406D1388, under an `__except` filter at 0x77FB20.

| Thread | Created or run by | Job |
|---|---|---|
| FileReader, FileWriter | File_MountAll calls 0x566BA0 at 0x2DE148 and 0x2DE1AE, requesting 0x8000 bytes each | Archive reads and writes |
| BackRead | File_MountAll at 0x2DE36C, requested stack 0x8000 | Runs the 8-slot job table at 0xC07040: unit models, weapon packs, event-scene motions (02-archives-and-files.md) |
| ktgl file system worker | 0x561290 | Queued async file requests and the disk read cache |
| Save workers | Three save-data objects at 0xBD4808, 0xBD4888, 0xBD4908 | SAVEDATA.BIN load, save and check |
| ATStreamEngine | 0x4958C0 at 0x495B4A, requested stack 0x10000 | Streamed sound and BGM |
| KtslImsUpdate | 0x6CD800 | Sound stream player for BGM, voice lines and event-scene sound (1 to 4 tracks) |
| KTSL2_Render | sound renderer code near 0x6BC530 | Mixes the sound graph into a PCM ring for the WASAPI output (XAudio2 only supplies reverb) |
| WASAPI output | 0x6EBBE0 | Audio output, 2 / 4 / 6 / 8 channels |
| Priority 15 (time critical) | Started by 0x6A8A80, body 0x6A8D30, stack 0x10000 | The movie player's 30 ms clock: a waitable timer ticks every 30 ms, storing QPC at +0x60 and counting ticks at +0x68. Reader 0x6A84D0 returns zero while byte +0x71 is clear. Otherwise it returns `ticks × 300000 + min(elapsed, 299999)` in 100 ns units. It computes elapsed by multiplying the counter difference by 10,000,000 and dividing by the frequency at +0x58 with signed integer division. Isolated tests with a controlled counter covered 210 cases, including the 30 ms boundary. Started from 0x6A43E0, 0x6A5C00 and 0x6A6130 |
| Movie decode | Media Foundation / DXVA2 player | Movie frames |
| bCheckDLC | 0x45B7F0 at 0x45B98D, requested stack 0x8000 | DLC check at start-up; fills the DLC content registry |
| CheckBundle | 0x273710 | Resets the DLC content registry and loads file 6733 into it |
| ThreadUpdate, ThreadRegister | Created on worker body 0x4E3160 by every main routine that runs a battle (0x1BEBF0, 0x2D3C10, 0x457330) | Battle workers. ThreadUpdate (stack 0x10000, priority 3) runs the world, unit and action-manager update; ThreadRegister (0x8000, priority 2) runs camera, draw-list and effect registration |
| Render thread | 0x548EE0 passes 0x549CE0 to the thread creator at 0x5491AF. That entry jumps to 0x549B50 | Runs the render command ring (see below) |
| Cloth workers (4) | 0xBADF0 | Cloth simulation steps |
| Pose queues (4) | double-buffered queues at scene +0x68..+0x80 | Per-model pose records ("OM00" command queues) |
| Effect workers (3) | 0x2D28E0 | Effect contexts, 0x80-command ring each |
| Shadow-caster cull worker | coordinator built at 0x4673E0 | Shadow-caster culling per view |

The main thread runs the scene update. In battle the main routine hands the world, unit and action-manager update to ThreadUpdate and the camera and draw registration to ThreadRegister. The shared worker body calls the pointer at job +0x10 at 0x4E3176. Each wrapper gets the active frame from scene manager +0x18 and tail-jumps to its work routine.

| Main routine | Thread creation calls (update, register) | Update wrapper → body | Register wrapper → body |
|---|---|---|---|
| 0x1BEBF0 | 0x1BF262, 0x1BF2CC | 0x1C08A0 → 0x1C08E0 | 0x1C08C0 → 0x1C1940 |
| 0x2D3C10 | 0x2D3D43, 0x2D3DAC | 0x2D40F0 → 0x2D4110 | 0x2D4100 → 0x2D48B0 |
| 0x457330 | 0x457799, 0x457802 | 0x4584F0 → 0x458530 | 0x458510 → 0x458990 |

Background jobs on the main thread go through an 8-slot job table at 0xC07040, guarded by the critical section at offset +0x10 of the object pointed to by 0xC07020. Each slot is 0x20 bytes:

| Offset | Field |
|---|---|
| +0x00 | State: 0 empty, 1 queued, 2 running, 3 completed |
| +0x08 | Job pointer |
| +0x10 | Per-frame callback |
| +0x18 | Priority (0x20 on add, 0x100 for empty; sort key) |
| +0x1C | Time accumulated from the frame step while queued or running |

Job_Add (0x2DC8F0) scans until it sees the same pointer or an empty slot, whichever comes first. It inserts only in the latter case. A completed entry beyond the first gap can therefore coexist with a new request for the same pointer. With all eight slots occupied, a ninth request leaves the existing jobs in place. Job_Remove (0x2DC980) leaves a running job alone and clears a matching queued or completed slot.

Job_Sort (0x2DC3B0) places running jobs first, then queued jobs by ascending numeric priority, then empty slots and finally completed jobs. In 720 emulated permutations of a running job, two queued jobs, two completed jobs and a gap, the completed jobs kept their relative order.

Job_Pump (0x2DCA00) calls 0x2DC260 for a non-null queued job in slot 0 and changes its state to 2. It checks both the job and callback pointers before calling the callback with (state, time) at 0x2DCB15. Only states 1 and 2 accrue time, and the increment at 0x2DCB11 is inside those pointer checks. Voice playback, gallery models, DLC reads and battle set-up use the queue.

Worker threads use a small signal pair: Job_Signal (0x4E3280) clears the done byte at +0x18 under the job's critical section and sets its event, and Job_Wait (0x4E32C0) spins on `Sleep(0)` until the done flag is set. Worker_Stop (0x4E31E0) waits for the job, sets the quit byte +0x19, signals, joins the thread and releases the objects at +0 and +8. It zeroes those pointers at 0x4E321A and 0x4E322F. A second sequential stop skips both releases. Isolated tests covered an already finished job and a job completing after one yield, with simulated synchronization and release calls. They do not test concurrent shutdown.

0x2739F0 is the getter (thread-safe static init) of the DLC content registry, a 0x183A00-byte object at 0xC7E040 used from about 85 call sites (the DLC frames, bCheckDLC, App_Boot, App_FreeGlobals, Stage_NameMsgId 0x2E8170 and more). It holds 6,129 (0x17F1) records of 0xF4 bytes at +0x20 and a u16 key map of 15,317 (0x3BD5) slots at +0x16D1D4, filled with 0xFFFF. The low 16 bits of a record's first dword are its own index; a DLC item counts as present when bits 30 and 31 are both set (readers 0x274180, 0x2E8170). Keys must stay below 0x3BD5 and records below 0x17F1.

### Render command ring

The main thread writes render commands into a ring that the render thread body (0x549B50) reads. The device values come from a 0x30-byte descriptor:

| Device field | Value | Meaning |
|---|---|---|
| +0x54 | 0x800000 | 8 MiB command buffer |
| +0x58 | 0x40000 | 256 KiB headroom |
| +0x5C | 0x20 | Submit every 32 commands |
| +0x60 | 0x80 | 128-entry ring |

Only the producer (0x5487E0) checks capacity. The consumer indexes a 106-entry handler table at 0x78AAD0 with the raw 16-bit opcode and no bound. Only draw commands count down the submit counter, so more draws only cause more submits; an overflow needs more than 256 KiB of non-draw commands (large constant uploads, for example) between two submits.

### Per-frame queues with fixed capacity

| Queue | Capacity | When full |
|---|---|---|
| Cloth job ring | 749 jobs, 4 threads, 64 KB scratch per thread | The sender waits |
| Pose command queues | 4 queues x 213 model records | Appender 0xB16F0 drops the record: that model gets no pose update this frame |
| Pose scratch per queue | 192 bone records (0x2400 bytes) | The pose runner 0x569D20 writes past the scratch: memory corruption |
| Effect command rings | 3 contexts x 0x80 commands | The sender spins |
| Render pass stack | 8 render targets per pass | 0x544C00 overruns its stack buffer |

## Heaps and arenas

The main game heap is a static object at 0xEFD7F0 (0x88 bytes), returned by Heap_Get (0x4E1860). The main allocation path calls Heap_Alloc(Heap_Get() + 0x28, align, size) and Heap_Free(Heap_Get() + 0x28, ptr). The offsets below are relative to the allocator argument unless marked as block fields.

Heap_Alloc (0x4E16F0) returns zero for a zero-size request. Otherwise it computes `rounded = (size + align + 0x36) & ~0xF` and checks the free total. It scans forward from the cursor at +0x18. A block qualifies only if it is free and its size **exceeds** rounded + 0x28. Equality is skipped. On success the allocator splits the block, advances the cursor to the remainder and returns the address at or after block +0x28 aligned to the requested boundary. There is no wraparound in the scan.

Heap_Free (0x4E17A0) starts with the predecessor of the block referenced by +0x20. It walks **backwards** through the previous links until it finds the user pointer. It restores the block size to the free total, merges with a free predecessor and then a free successor, and can move the cursor back. Isolated tests checked 150 size and alignment cases and all 120 orders of freeing five allocations. All release orders restored the initial single free block.

| Block header | Field |
|---|---|
| +0x00 | Previous block |
| +0x08 | Next block |
| +0x10 | User pointer (0 = free) |
| +0x18 | Block size |

| Heap field (from heap + 0x28) | Meaning |
|---|---|
| +0x18 | Forward scan cursor. A smaller free block can remain before it. |
| +0x20 | Upper search boundary for the reverse walk. Can move down on free. |
| +0x28 | Free bytes left |

Callers mostly null-check and skip construction, so an exhausted heap shows up as missing objects or a null dereference later, away from the allocation.

Other arenas:

| Arena | Size | Owner / RVA | Notes |
|---|---|---|---|
| Sub-allocator at heap +0x68 | 40 MiB (0x2800000) | Heap_InitSub 0x4E1900 | Behaviour trees, unit decision data, weapon textures, some menus. Alloc = vtable +0x28, free = vtable +0x58 |
| Engine globals block | 0x18100000 bytes (385 MiB) | 0x278100, flags 0x220007 at 0x2783D3, size passed to 0x566D40 at 0x2783FB | ktgl's own memory |
| Motion heap | 4 MiB (0x400000) | size loaded at 0xBA4C5, Heap_Alloc call at 0xBA4CF | Generic soldiers without a model stay hidden while it has 0x60000 bytes or less free |
| Stage object arena | 3 MiB (0x300000) | Stage_CreateSystems 0x4C4CC0 | Heap_Alloc call at 0x4C4F9B |
| Stage wind arena | 1 MiB (0x100000) | 0x4CD980 | Heap_Alloc call at 0x4CDA6F |
| Actor cull coordinator | 3 MiB (0x300000) | 0x4673E0 | Heap_Alloc call at 0x46743A |
| Movie decoder | 64 MiB (0x4000000) | movie setup 0x2EE2F0 | Allocated at 0x2EEF3E and passed to 0x567DE0 at 0x2EEFA5 |
| Memory-block static | three HGLOBAL slots | 0xEFD7C8, getter 0x4E1670 | Input, weapon textures, motion loading; freed with GlobalFree at exit |
| C runtime heap | process heap | handle at 0xBC27A8 | `malloc` / `free` |

The three ktgl heap tables share allocation slot +0x28 and release slot +0x58.

| Table | Allocate | Release |
|---|---|---|
| 0x78C938 | 0x568810 | 0x568BC0 |
| 0x78C6E0 | 0x5676A0 | 0x5679A0 |
| 0x78C788 | 0x567640 | 0x567950 |

The implementations are the heap class vtable 0x78C938 (free-list heap, 16-byte block tag, used bytes at +0x58, peak at +0x50), a global wrapper at vtable 0x78C6E0 that takes the engine lock (engine globals +0xB8) and a locked wrapper at 0x78C788 with its own mutex at +0x68. Every allocation returns NULL on failure. The pointer at 0xBBF7F0 is a failure notifier whose return value is ignored. The inner free at 0x568BC0 trusts the block header and has no double-free check.

## C runtime behaviour

- Stack guard: 1,782 functions call `__security_check_cookie` (0x741120). A stack buffer overrun that reaches the saved cookie ends in `__report_gsfailure` (0x7412EC), a fail-fast. The process dies on the spot; no exception handler or crash dialog of the game runs.
- `*_s` functions (`strcpy_s`, `wcsncpy_s`, `vsnprintf_s` and the rest) given a destination that is too small write an empty string and call `_invalid_parameter_noinfo` (0x75A10C, 123 callers), which ends in an immediate fail-fast. Long text into a fixed `*_s` buffer ends the process at once, before any byte past the buffer is written.
- RVA 0xB120 is a shared empty function, the 3 bytes `C2 00 00` (`ret 0`). The compiler points trivial destructors, the placement `operator delete(void*, void*)`, empty virtual functions and similar calls at it. Some disassemblers label it `_guard_check_icall`; that label is wrong, because the function returns at once and checks nothing.
- `abort` is at 0x75B538. The game installs no SIGABRT handler.
- `terminate` (0x75A214) calls the per-thread terminate handler when one is set, then `abort`. An uncaught C++ exception and a pure virtual call (`_purecall`, 0x7450B4) end here.
- Thread-safe statics: function-local statics use the MSVC guard; their destructors are the exit-time stubs listed above.
- When the direct counter flag is off, Clock_Now uses `clock()` at 0x758A38. This fallback still reads QueryPerformanceCounter. It measures milliseconds relative to the saved counter at 0xBC1CD0 using frequency 0xBC1CC8. It returns −1 for a failed reading, negative elapsed time or a result above 2,147,483,647 ms (about 24.8 days since the baseline). Controlled tests at three frequencies confirmed the last accepted millisecond and the first rejected one.
- A failed `inflate` inside the archive loader is not checked (02-archives-and-files.md).

## Evidence and remaining questions

- **Settled:** 0x2E1A80 calls GlobalAlloc for the 385 MiB engine block at 0x2E1B2C, the 40 MiB sub-allocator at 0x2E1B4E and the 768 MiB main heap at 0x2E1B6C; the heap fields are written through Heap_Get() (0x2E1B9C to 0x2E1C18).
- **Offline frame rate:** the two battle branches above do not force an offline rate. Step 2 can also be requested offline, including by the graphics setting. Establishing the achieved frame rate requires a timed gameplay capture.
- **Settled:** the render thread is always created (descriptor byte 1 at 0x278219) and replays the command ring on the immediate context; the deferred-context path is unused.
- **Settled:** the main thread waits on ThreadUpdate and ThreadRegister every tick. Measured CPU in a crowded battle (ms per second): main 1031-1047 (one full core), render 0x549CE0 141-203, ThreadUpdate 94, ThreadRegister 78, pose 31-47, workers 0x568290 31-47, file and audio 62. The main thread is the bottleneck.
- **Settled:** the main heap is 768 MiB and a crowded 1,000-unit battle peaks at about 237 MB. The 16 model-slot heaps peak at 0x7FD0 of 0x18FF0 each.
