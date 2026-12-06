# Copy protection (SteamStub)

This file describes the SteamStub copy protection on the WO3U exe: where it sits, what it does before any game code runs, why the code section on disk is encrypted, and what makes it kill the process. It is here so modders know which bytes never to touch and when their own patches may run. It gives no way around the protection. Checked in WO3U PC (Steam, current build, app id 1879330).

Addresses are RVAs (offsets from the start of the loaded exe).

## Where it sits

The exe has an extra section, `.bind`, at RVA 0xFAC000 (virtual size 0x32718, execute + read). It holds Valve's SteamStub loader, variant 3.1 for x64, in its stock unoptimized form.

| Item | RVA | Notes |
|---|---|---|
| `.bind` start | 0xFAC000 | Begins with an encoded payload of 0x220 bytes (strings the stub needs) |
| Stub header | 0xFAC220 | 0xF0 bytes, stored encoded, directly before the entry point |
| PE entry point | 0xFAC310 | `E8 00000000`: a call to the next instruction |
| Entry thunk | 0xFAC315 | Saves all registers and calls the unpacker |
| Unpacker | 0xFAC3D0 | The stub proper |
| Embedded DLL | `.bind` + 0x39B0, 0x2ED68 bytes | Encrypted; the stub maps it at run time |
| Original entry point | 0x741DEC | `mainCRTStartup`, the game's real start |

The header records, among other things, the original entry point, the Steam app id (1879330), the code section to decrypt (RVA 0x1000, 0x780400 bytes), the keys for that decryption, a checksum, and the import table slots the stub fills (GetModuleHandleA 0x782140, GetModuleHandleW 0x7822E0, LoadLibraryA 0x782230, GetProcAddress 0x782228). Its flags word is 0, which leaves every check on: debugger check, error dialog, encryption and ownership check.

The exe has no TLS callbacks (its TLS callback array is empty), so the entry thunk is the first code of the exe that runs.

## What runs before game code

1. Windows maps the exe and runs the `DllMain` of every statically imported DLL. At this point `.text` is still encrypted.
2. The entry point calls the thunk at 0xFAC315. It pushes all 15 general registers, aligns the stack and calls the unpacker with the entry address.
3. The unpacker decodes its header and payload, resolves the few kernel32, msvcrt and user32 functions it needs by itself, and checks the process for a debugger (the `BeingDebugged` byte of the PEB). A debugger fails the boot with code `T`.
4. It decrypts the embedded DLL into a heap copy and computes a checksum over the payload, the header, the stub's own code (0x36A0 bytes from the entry point) and the decrypted DLL. A mismatch fails the boot with code `Q`. Any changed byte in the stub, its header or its payload therefore stops the game from starting.
5. It maps the DLL into memory by hand (sections, relocations, imports, protections) and calls its `DllMain`.
6. It calls the DLL's export named `steam`. That routine, which lives in the DLL and not in the exe, does the Steam ownership check, decrypts `.text`, restores the bytes the protection took out of the original code, and fills the exe's import table. While it works, `.text` is copy-on-write; it is decrypted from low to high addresses and then set back to execute + read. On one test machine this step took about 387 ms.
7. On success the stub unloads the DLL, frees it, clears its stack copies and jumps to the original entry point (0x741DEC) with the loader's registers restored. From here the C runtime and the game start (01-engine-and-threads.md).

The stub reads only its own `.bind` bytes, the TEB / PEB, the exports of three system DLLs and the import table slots listed above. It writes only its stack and the DLL copy, and through the DLL's `steam` routine the game's `.text` and import table. It touches no game data.

## Why the exe on disk is encrypted

The code section in the file on disk is encrypted, and some of its original bytes are stored away in the stub header. A disassembler pointed at `WO3U.exe` on disk sees noise in `.text`. Readable code only exists in memory after step 6 above. Every address in this documentation was read from a memory image of the running game taken after that point.

## What kills the process

| Cause | Stub step | Result |
|---|---|---|
| A debugger attached at process start | 3 | Code `T`, process terminated |
| Any byte changed in `.bind`, the header or the payload, including a software breakpoint (`int3`) placed there | 4 | Code `Q`, process terminated |
| Allocation or DLL mapping failure | 4, 5 | Codes `W`, `B`, `C` |
| Ownership or decryption failure inside the `steam` routine | 6 | Error code from the DLL |

On failure the stub formats "Application load error <code>:<10 digits>", tries to hand the details to the Steam client through the shared memory block `Local\SteamStart_SharedMemFile` (waiting up to 5 s for the client), otherwise shows a "Steam Error" message box, and ends with `TerminateProcess`.

## Rules for modders

- Never patch, hook or place a breakpoint anywhere in `.bind` (RVA 0xFAC000 to 0xFDE718) or in the stub header. The checksum covers all of it.
- Never attach a debugger at process start. To watch values while the game runs, a small DLL that only reads memory after start-up is the safer tool.
- A DLL loaded through the import table runs before `.text` is decrypted. Any patch to game code must wait until decryption is done: the first and last `.text` pages back to execute + read, and a known stock byte sequence reading back as expected. Reading or writing `.text` earlier sees encrypted bytes, and a write there would be overwritten or would corrupt the decryption.
- The stub runs before every C runtime initializer, so no static object of the game exists yet while it runs.

## Unknown / unproven

- **Settled:** what the `steam` routine in the embedded DLL checks, read statically. In order: a debugger check (load error 'T'); it hides the main thread from debuggers (ThreadHideFromDebugger); a timing baseline; an integrity checksum of the exe file on disk (error '3', separate from the stub-header checksum, error 'Q'); Steam ownership through SteamClient014 / SteamUser017 (errors 'B' / 'C'); a relaunch through steam://run if needed (error '5'); then it decrypts .text (errors 'W' / '0'). The debugger and disk-checksum checks are switched by a flags byte in the stub header and are both on in this exe. For modding this means any change to WO3U.exe on disk inside the checked range fails with error '3', while patching in memory after start-up, as the mod's DLLs do, does not.
- **Settled:** the stub leaves nothing behind except two expected changes. The DLL creates no thread or hook and writes no registry or file (from its 92 imports), and its buffers are freed with it. What remains is the decrypted .text with resolved imports, by design, and the ThreadHideFromDebugger setting on the main thread.
- **Settled (static):** nothing in the game reacts to a debugger attached after start-up. The stub's own check runs only once, at start. A search of the game code found no reaction: IsDebuggerPresent (import 0x782348) is called only by C runtime and ATL error reporting (0x741049 in the ATL module init 0x740FD0, which only prints a message; 0x742297 in the CRT fail-fast 0x7421A0; 0x75A005 in the CRT report-fault 0x759F00), the only PEB read (0x751981) is the C runtime's application-verifier test at exit, and there is no CheckRemoteDebuggerPresent, NtQueryInformationProcess, NtSetInformationThread, debugger name string, `rdtsc` or `int 2d` in the game code. A check built from APIs resolved at run time without a name string would not show in that search; an API trace while the game runs would settle it. A full check finds no rdtsc, rdtscp or int 2D in game code (every byte match is misaligned when disassembled from the function starts); the only PEB read (gs:[0x60], 0x751981) and TEB reads (0x7418A9, 0x747847) are C runtime; and the image has no NtQueryInformationProcess, CheckRemoteDebuggerPresent or NtSetInformationThread strings. A timing check through QueryPerformanceCounter or GetTickCount cannot be ruled out statically. The main thread stays hidden from a debugger attached later (see above).
