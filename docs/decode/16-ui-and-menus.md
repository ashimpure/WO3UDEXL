# UI, menus, HUD and input

This file covers the 2D UI framework (frames, windows, prims, lists and their item arena), the scene and front-end flow, the battle HUD, the main menus (camp, weapon shop, alchemy, gallery, Duel, Gauntlet), the fixed list sizes, and controller and keyboard input. Checked in WO3U PC (Steam, current build).

Addresses are RVAs (offsets from the start of the loaded exe); they match a dumped image only, since SteamStub encrypts the code section on disk. GD is the game-data block (pointer at RVA 0xBC4D48). A "section" is a playable character's row number (0-144 stock; the per-character tables have 150 rows, 145-149 blank).

## Scenes

The scene manager (0x2E08C0) creates the top-level scene object by id and runs its vf1:

| Id | Class | Role |
|---|---|---|
| 0 | COpening | startup logos, opening movie, attract demo |
| 1 | CTitle (vf1 0x424D20) | title screen and mode select |
| 2 | CStory (vf1 0x415660) | story mode |
| 3 | CFree (vf1 0x3B96A0) | free mode, 15-state loop |
| 4 | CCustomize | Musou Battlefields |
| 5 | CGallery (vf1 0x3C3020) | gallery |
| 6 | none | no case: creates nothing and returns false (see below) |
| 7 | COption (vf1 0x3E2530) | options |
| 8 | CDuel (vf1 0x39A010) | Duel, 17-state loop |
| 9 | CUnlimited (vf1 0x42C040) | Gauntlet, 22-state loop |
| 10 | CMixJOY | waits for the BGM player to stop, then returns to mode select |
| 0xB | | exit code |

Each finished scene names the next one in its object +8. Scene 6 is requested: 0x1C08E0 (the CMainRoutine ThreadUpdate job) writes +8 = 6 when Mode bit 63 is set (and 1 when Mode bit 4 is set), and bit 63 is set only at 0x22E0C1, by the Gauntlet step 0x22E030 on a step count that is a multiple of 30. The scene manager has no case 6, so it creates nothing and returns false, and the main loop 0x277980 calls it again until the quit flag (+0x21). CTitle vf1, the only scene that picks a mode, writes 0, 2, 3, 4, 5, 7, 8, 9 and 0xB, never 6; Gallery, Options and CMixJOY write 1.

The recurring sub-scenes are recognisable by allocation size: 0x2D538 battle, 0x212AF0 the "To camp" loading page (CWBCastleFrame), 0x9CE78 character select, 0x80950 battle result, 0x15630 save, 0x15700 online error, 0x15720 DLC check.

### Title and mode select

`CTitle` vf1 alternates CTitleFrame ("press any key", times out after 3600 frames) and CModeSelFrame. Menu ids equal the label cell index: 0 Story, 1 Free, 2 Musou Battlefields, 3 Duel, 4 Gauntlet, 5 Gallery, 6 Options, 7 Resume, 8 Quit. `ModeSelWin_Open` (0x422660) builds the list from a hard-coded order (0, 1, 2, 3, 4, 5, 6, 8) and inserts 7 (Resume) after the mode that owns the suspend save. The ids live in an int array with room for 9 entries, and stock already uses all 9. Resume copies the suspend snapshot back into the working game data before the mode starts.

The startup logos are still images in archive files 14753 (Japanese notice), 14751 (Koei Tecmo) and 14752 (Omega Force), shown by a CCompanyLogo frame. The title art is file 6036 and the main-menu art 6048 (both per language); the backgrounds are SV1G movies 6041 and 6043 (an SV1G header around an H.264 / AAC MP4, decoded with Media Foundation).

## Framework

### Classes

| Class | Vtable (RVA) | Notes |
|---|---|---|
| CWindow | 0xACAA20 | root |
| CPartWindow | 0xACA938 | base of 287 concrete windows; ctor 0x2E6120 inlined into each |
| CFrame | 0xACAD38 | one per scene screen; ctor 0x2E2C00 |
| CPrim | 0xAC03C8 | base of drawables: CPrimSprt, CPrimQuad, CPrimFont, CPrimStretch3 / 9, CPrimScissor, CPrimLine, CPrimVSTrans2D |
| CListBase | 0xAC1928 | ctor 0x1F37E0; about 40 list classes derive from it |
| CTabBase | 0xAC19D0 | tab strip |

CSystemWin, CResumeWin, CMessageWindow and the screen chrome object are not CPartWindows and do not follow the field table below.

### CPartWindow fields

| Offset | Meaning |
|---|---|
| +0x08 | next window in the same frame layer |
| +0x20 | state: 6 not registered, 0 hidden, 1 opening, 2 open, 3 closing |
| +0x24 | transition style 0-5 (fade with slide or zoom), 6 none |
| +0x28 / +0x2C | transition timer / length in frames |
| +0x30 / +0x60 | "transform on" / "transform off" CPrimVSTrans2D blocks |
| +0x90 / +0x94 | fade counter 0-8 / fade mode (0 in, 1 out, 2 half, 3 none) |
| +0x98 | the concrete window's own members |

Virtuals: vf1 update (timers, then vf10), vf3 draw (0x2E6410: applies the transition through 0x2E6510, calls the window's vf12, closes the transform), vf8 on-open. `0x2E6290` registers a window in the first free of the frame's 20 layer slots. Opening and closing slide in from 64 px and out by 32 px with a sine ease.

### Frame loop

`Scene_RunLoop` (0x2E0EE0) runs one frame of the current CFrame: update (Help boxes, chrome, frame vf1, then every window in layers 0-19), a second pass of vf2, then render (frame vf4 backdrop, each window's draw in layer and chain order, chrome header and prompt bar, screen fade, frame prims, Help boxes) and the 2D flush (0x1E6D90). Some screens flush early, so one frame can have several flushes.

### Layout and coordinates

Positions are float constants in the exe, in 1280 x 720 virtual units. Every draw multiplies by W / 1280 and H / 720 at draw time; the width comes from a 9-entry resolution table at 0xAC9D38 (640 to 3840; an index of 9 or more falls back to 1280). Sprite rectangles come from layout tables in the exe, 8 x u16 per record (texture index, sprite id, x, y, w, h, texture w, texture h). UVs are computed from the record's own texture size, so a replacement texture must keep the record's size. The common UI pack is archive file 37 (615 textures).

The per-character ASCII advance-width tables for text measuring are built by static initialisers before WinMain, scaled from the default resolution index 6 (1920). Non-ASCII glyphs are measured live.

### Lists and the item arena

A CListBase list holds item records in a per-frame arena and draws separate row objects.
- `UiItemPool_Alloc` (0x1F0450, CListBase vf1) hands out n x 0x28 bytes from the arena, or null when it is full. It never frees; the memory comes back when the frame exits.
- Each frame supplies its own arena in its enter routine (vf12) and clears it in vf13. Capacities per frame: 0x960 units in battle, 0x3000 for character select, 0x2F9C4 for Musou Battlefields editing, 0x80 for Duel. Measured live: Free 12,288 units, Gallery 5,120 (0x1400), Options 2,048. Callers that ignore a null return fault.
- List init (0x1F14B0, called from the window's on-open) allocates once per frame visit.
- Record +0x20 is the item's data pointer and sort key. `0x1F0310` merge-sorts records through the list's comparator (+0x30) with a 1,000-entry scratch; longer lists stay unsorted.
- Visible rows are CListLineCtrl objects (0x110 bytes) embedded in the window and chained at list+0x40. `0x1F2100` lays them out; `0x1F1AC0` draws them between two clip prims.

Template lists (CListTmpl, used by the Promote and Upgrade Stone windows) and a few tab classes have their own vf1 and do not use the arena.

## Battle HUD

`Hud_Draw` (0x1E22E0) draws panels selected by a u16 mask at 0xBEE1B8. `Hud_IsOn` (0x1E3FC0) tests a bit, `Hud_SetGroup` (0x1E4000) sets a group. Short events and event scenes hide the HUD and bring it back.

| Bit | Panel |
|---|---|
| 0, 1 | message windows (dialogue / log) |
| 3 | ally officer panels |
| 4 | KO counter; flashes for 24 frames each time it passes a multiple of 50 (`KoHud_Draw` 0x1664E0) |
| 6 | enemy target panel, shown while a target slot below 180 exists |
| 7 | combo counter, up to four digits (`ComboHud_Draw` 0x17E800) |
| 8 | per-player timed gauge 0-100 |
| 9 | one-shot pop-up, ids 156-165 |
| 10 | LEVEL UP banner |
| 11 | shared panel |
| 13-15 | extra per-player layers |

Battle setup (0x1BD100) builds the HUD set by mode: one 0x3410-byte object per player in story / free, a two-duelist set in Duel, and a Gauntlet set with 3 party sub-panels. All HUD layouts read the live resolution every frame. While a digit changes, the combo counter draws the old and new digit split by the fractional part of a roll timer (taken with `modff`, 0x747D78), which makes the digits scroll. The battle timer (`BattleTimer_Draw`, 0x20CB10) takes the remaining frames, shows mm:ss, and switches style below 5 minutes and again at 1 minute.

The two message windows (0x9BD8 bytes each) are laid out every frame from the live resolution, with three text layouts by language. Overhead and target name labels hold at most 12 two-byte glyphs or 21 Latin bytes.

## Main menus

### Base camp

CWBCastleFrame (0x212AF0 bytes, shared by Story and Gauntlet) is the "To camp" loading page shown on the way into camp, not the camp screen itself; a live Gauntlet run confirmed this. Its item arena holds 0x3000 records of 0x28 bytes. The conversation and event list is built from the camp tables (see file 15) and offers at most 5 entries. The officer lists of camp, battle prep and Gallery use the generic list widget with a 12-label tab strip: the 9 faction tabs, an unused slot, Favourite and Team. CTabBase has 28 label slots and the PC variant uses 20.

A character's tab is the character master field at record +0x26 (GD+0x51766 + section x 0x628), value 0-8. Every reader treats 9 or more as "no tab"; character select drops that character entirely, and the Musou Battlefields officer list (0x37E5C0 builder, 0x1F00E0 add) turns -1 into a write far outside the list.

### Character select

`charasel_CCharaselWindow` keeps 9 fixed tab lists of 30 section ids each (count +0x9AC[9], cursor +0x9D0[9], members +0x9F4[9][30]). `0x342FF0` fills them from sections 0-144. `CharaSel_DrawPortrait` (0x346CE0) returns at once for an index above 0x95. `Char_IdUsable` (0x4470B0), used by the tactics and Gauntlet dungeon lists, accepts ids below 0x80, 0x80-0x84 only for created officers that exist, 0x88-0x91 only when the DLC record allows, and nothing above 0x91.

### Weapon shop

`WeaponShopWin_Open` (0x4016C0) opens the shop. Each officer's weapon store is at GD+0x1DAD90 + officer x 0x6C0 (27 slots of 0x40: 16 owned, 11 more). When buying into a full store, `WeaponChooseWin_OnReplaceSlot` (0x3515D0) writes the chosen slot. The purchase and sell lists (0x4103C0, 0x419090) cap at 1400 rows.

### Alchemy

Weapon alchemy is recipe-driven. `0x438A10` walks recipe rows 0..144 of file 14119 (see file 18). A row is listed when its weapon row is at most 0x577, its owner officer is at most 0x95 and unlocked, and each of its first-type materials is known (`0x257C50`). `Alchemy_MakeWeapon` (0x439360) computes recipe = id - 1250 and accepts 0..0x90; any other id leaves a null recipe that is then read (a latent null read; no stock path reaches it). Item alchemy (CItemAlchemyWin) uses the 26-row second sheet through `AlchemyRecipe_ListAvailable` (0x257650).

### Gallery

The Gallery menus open the officer menu, Move Test, model change, voice list, face view, wallpapers, events and movies. Event ids are 0..0x56 (87 scenes) and movie ids 0..0x29. `GalleryEvent_Start` (0x2D6050) replays a scene by rewriting the story progress record with a fixed party (characters 30, 101, 47). The model change list holds 41 rows (`0x3C8980`), the voice list 0xB3. Closing the character panel commits the save.

### Duel

`CDuel` vf1 (0x39A010) runs a 17-state loop over these frames: main menu, offline, preset, rule set (`0x39AEC0`, CDuelRuleSetFrame, which is the stage select screen), character select (`0x39B1F0`, CDuelCharaSelectFrame), card select (`0x39B500`, CDuelCardSelectFrame), loading, and the card reward window. The shared duel setup object is at 0xBC8150. A team is 3 officers per side and a deck is 4 cards bound to the D-pad. The card table is game-data item 19 (1000 x 0x3E). The card change window picks a random free card among the first 290 and loops forever when none is free. The preset list holds 0x10 rows.

### Gauntlet

Gauntlet ("Unlimited") screens include the dungeon select, formation setting, tactics set and tactics list, keystones, summon and fairy menus. The tactics windows list tactic ids 0..0xFF (0xFD..0xFF are user tactics); `TacticsSet_AssignTactic` (0x4457B0) writes one of 3 saved slots at GD+0x36939E. Unlock state and party come from the Gauntlet progress block (see file 17).

### DLC store

The in-game DLC list rows are CDLCListLine objects; their constructor is at 0x3E92B0.

## Fixed list sizes

| List | Capacity | Bound (stock) | Past it |
|---|---|---|---|
| Main menu ids | 9 | int array, all 9 used | a tenth entry overwrites the next window fields |
| Character select tab | 30 per tab, 9 tabs | stop at 30 | extra characters dropped from that tab |
| Portrait index | 0..0x95 (150) | `CMP 0x95` at 0x346CE0 | portrait not drawn |
| Bonds / panel list, array 1 | 270 (9 tabs x 30) | 30 per tab | dropped |
| Bonds / panel list, array 2 | 290 (2 halves x 145) | 0x91 per half | dropped |
| Battle-result bond list | 150 x 0x10 | count < 0x91 at 0x2FDB2F | 145 used of 150 |
| Loading-screen character order | 0x91 ints | none | 146-148 entries overwrite a vtable pointer |
| Weapon-get list | T x 50 (T = 1, or 2 in two-player) | `BattleResult_ListWeapons` 0x3006C0; buffers 50 and 51 | a two-player edge case with more than 50 of 100 slots owned by one officer overflows |
| Weapon purchase / sell | 1400 | | |
| Gallery model change | 41 | 0x3C8980 | costume rows dropped |
| Gallery voice list | 0xB3 | | |
| Party result / Gauntlet relation | 29 rows x 5 | `CMP 0x1D` | |
| Musou Battlefields army list | 1560 | | |
| BGM test list | 240 rows | 0x780-byte buffer | |
| Suspended teams on the Resume card | 2 | none | 3-13 overwrite the window's own fields |
| Message window text | 0xA0 / 0x200 bytes | strncpy_s | truncated |
| System popup text | 0x400 bytes | none | overflow |
| Sort scratch | 1000 entries | | list left unsorted |

## Input

`Input_ReadPlayer` (0x2833B0) builds one XInput-shaped state per player (players 0-1), so game logic never knows the device. Each frame it reads the pad (XInput 0x283940 or DirectInput 0x283B00), then the keyboard, then the mouse (0x283DC0), all OR-ed together through `Input_SetLogical` (0x283810).

| Input object offset | Meaning |
|---|---|
| +0x00 | 256 keyboard DIK bytes |
| +0x18 + p x 8 | player p's remap table, 6 rows x 32 bytes |
| +0x30 + p x 4 | device: 0/1 XInput pad, 2/3 DirectInput pad |
| +0x54644 | player that owns keyboard and mouse |
| +0x54654 | last device used (0 keyboard, 1 XInput, 2 / 3 DirectInput); picks the prompt icons |
| +0x54658 | map mode: 0 custom remap, 1 fixed, 2 from a menu flag |

The 32 button ids: 0-3 D-pad, 4 Start, 5 Back, 6/7 L3/R3, 8/9 LB/RB, 10/11 A/B, 12/13 X/Y, 14/15 LT/RT, 16-19 left stick, 20-23 right stick, 24 special, 25-31 Duel / Gauntlet extras. `Input_SetLogical` passes ids 25-28 to the extra button word only in Duel (Mode byte +7 bit 0, mode bit 56) and ids 29-31 only in Gauntlet (mode bit 32), and drops them otherwise; mode bits 24 and 25 play no part. The digital stick deadzone is 7864. Menus swap A and B when option bit 5 at GD+0x5136C is set.

The fixed keyboard map: Arrows D-pad, Space Start, Delete Back, Q / E LB / RB, Esc id 10, Enter id 11, J / K X / Y, WASD left stick, G / H and Y / B right stick. Mouse movement drives the right stick with gain (sens x 0x400 + 0x200) / 16. In Duel and Gauntlet menus a click is B. The custom maps are saved in inputmap0.dat and inputmap1.dat (0xC0 bytes each; reset to defaults when the size differs). inputmapN.dat is player slot N's map (writer 0x282A50, reader 0x282970, buffer input +0x18 + N x 8). The keyboard binding readers (0x281A20, 0x281B90, 0x282260, 0x2823E0) always use slot 0, so inputmap0.dat also holds the keyboard layout.

Key prompts: Messages 0x9C-0xA5 carry button prompts. With a keyboard, `HelpPrompt_Draw` (0x1CC2A0) maps each bound key to an icon through a 256-pair table; with a pad it reads the player's controller block at GD+0x51374 + p x 0x68. The tab-switch icons use textures 499 / 500 with a pad.

## Unknown / unproven

- Which screen element each Duel and Gauntlet HUD sub-panel draws. Settle with one screenshot per mode. Gauntlet is now seen live: the battle HUD shows the minimap, three tactic icons, five party portraits with tactic labels, the Miasma level and the K.O. count. Which sub-panel draws each part, and the Duel HUD, are still open. The pause screen map is a separate object: 0x163600 draws a CInfoMap held at [exe+0xBC2C88], 416 x 416. The battle minimap frame is 208 x 208 at 0.8 scale; its screen position is not found yet. The sub-panels at 2bf0, 2c00 and 2c48 have been dumped live and need the CPrimSprt field layout to read.
- **Partly settled:** a cold boot at 1280x720 scales the pre-battle text correctly. The battle message window was not captured.
- **Settled:** HUD bit 8 is the button-mash meter, and message 0xA4 draws the beam prompt.
- **Partly settled:** scene 6 was never requested in any check (CMainRoutine +8 seen as 0, 1, 3 and 0x200000000). A request would still have no dispatcher case.
- **Settled:** file 14286 is the camp narration and 14287 the Gauntlet tutorial.
