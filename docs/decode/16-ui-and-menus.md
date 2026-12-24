# UI, menus, HUD and input

This file covers the 2D UI framework (frames, windows, prims, lists and their item arena), UI placement (the virtual canvas, window origins, the shared menu-button table, non-16:9 scaling bugs), the scene and front-end flow, the battle HUD, the main menus (camp, weapon shop, alchemy, gallery, Duel, Gauntlet), the fixed list sizes, and controller and keyboard input. Reference version: WO3U PC (Steam, 11 December 2026 capture).

Addresses are RVAs (offsets from the start of the loaded exe); they match a dumped image only, since SteamStub encrypts the code section on disk. GD is the game-data block (pointer at RVA 0xBC4D48). A "section" is a playable character's row number (0-144 stock; the character master table has 150 rows, with identical nonzero templates at 145..149. The costume table has only 145).

## Scenes

The scene manager (0x2E08C0) creates the top-level scene object by id and runs its vf1:

| Id | Class | Role |
|---|---|---|
| 0 | COpening | startup logos, opening movie, attract demo |
| 1 | CTitle (vf1 0x424D20) | title screen and mode select |
| 2 | CStory (vf1 0x415660) | story mode |
| 3 | CFree (vf1 0x3B96A0) | free mode, 15-state loop; a lost battle (outcome other than 2, victory) goes to state 6 at 0x3B9851 and returns to mode select with no result screen |
| 4 | CCustomize | Musou Battlefields |
| 5 | CGallery (vf1 0x3C3020) | gallery |
| 6 | none | no case: creates nothing and returns false (see below) |
| 7 | COption (vf1 0x3E2530) | options |
| 8 | CDuel (vf1 0x39A010) | Duel, 17-state loop |
| 9 | CUnlimited (vf1 0x42C040) | Gauntlet, 22-state loop |
| 10 | CMixJOY | waits for the BGM player to stop, then returns to mode select |
| 0xB | | exit code |

Each finished scene names the next one in its object +8. For a battle, CMainRoutine +8 is the exit code returned by 0x2E0EE0, not a scene id. Exit 6 is Duel endless, next stage: Duel state 0xF (0x22E030) sets Mode bit 63 at 0x22E0C1 and 0x1C1335 writes 6 (other writers of the exit code: 0x1C3A4F, 0x1C410D, 0x1C5664 with the briefing result 0xD from 0x33A99A, and 0x1C40C3). Mode bit 62 (endless) comes only from the Duel menu row 1 (0x3B4C00). The mode frames handle it: CDuel 0x39B7E0 case 6 reloads the battle in place (teams 0x35B510, cards 0x35B51C, stage 0x35B52C), CFree 0x3BA420 goes to state 0xC, Story 0x417090 to 0x15, Musou Battlefields 0x36D2C0 to 0xB, and Gauntlet 0x42D360 / 0x42DE90 treat it like exit 3. CTitle vf1, the only scene that picks a mode, writes 0, 2, 3, 4, 5, 7, 8, 9 and 0xB; Gallery, Options and CMixJOY write 1.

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
| +0x24 | transition style 0-5 (see Transitions below), 6 none |
| +0x28 / +0x2C | transition timer / length in frames |
| +0x30 / +0x60 | "transform on" / "transform off" CPrimVSTrans2D blocks |
| +0x90 / +0x94 | fade counter 0-8 / fade mode (0 in, 1 out, 2 half, 3 none) |
| +0x98 | the concrete window's own members |

Virtuals: vf1 update (timers, then vf10), vf3 draw (0x2E6410: applies the transition through 0x2E6510, calls the window's vf12, closes the transform), vf8 on-open. `0x2E6290` registers a window in the first free of the frame's 20 layer slots, so a window's layer depends on open order.

Most windows push one prim range `[+0x98, end)` in vf12, and the end of that range is usually the member that holds the window's origin (CFormationSettingWindow `[+0x98, +0x1198)`). A vf12 of 0xB120 (an empty function) means the window's children or buttons draw it. Several list windows share vf12 bodies: 0x307020, 0x323700, 0x324180, 0x35F320, and 0x434D00 for menus. Draw order is layer slot (0-19), then chain order in the layer, then chrome, screen fade, frame prims and Help boxes.

### Transitions

Open sets state +0x20 = 1, style +0x24, timer +0x28, length +0x2C and fade mode +0x94. The slide offsets come from .rdata floats at 0xAE0A28, 0xAE0A00, 0xADFCC8 and 0xADFC30, with a sine ease.

| Style | Effect |
|---|---|
| 0 | fade in |
| 1 | fade out |
| 2 / 4 | slide in from -64 / +64 px |
| 3 / 5 | slide out to -32 / +32 px |

The slide is applied in screen pixels by the CPrimVSTrans2D transform, after the virtual-to-pixel mapping, so the offsets stay 64 and 32 px at every resolution. The Formation Settings family opens with style 0 over 12 frames and closes with style 1 over 8 frames, so it fades with no slide.

### Frame loop

`Scene_RunLoop` (0x2E0EE0) runs one frame of the current CFrame: update (Help boxes, chrome, frame vf1, then every window in layers 0-19), a second pass of vf2, then render (frame vf4 backdrop, each window's draw in layer and chain order, chrome header and prompt bar, screen fade, frame prims, Help boxes) and the 2D flush (0x1E6D90). Some screens flush early, so one frame can have several flushes.

### Layout and coordinates

Positions are float constants in the exe, in a 1280 x 720 virtual canvas. The sprite draw (CPrimSprt vf2, 0x1FC460) maps them to pixels at draw time as x * W / 1280 and y * H / 720, with 1280 and 720 read from .rdata at 0xAE0754 and 0xAE0538. W comes from a 9-entry resolution table at 0xAC9D38 (640, 800, 1024, 1280, 1366, 1600, 1920, 2560, 3840; an index of 9 or more falls back to 1280), indexed by the settings object from 0x27A9F0 (+0x10). H comes from 0x27AB00. Some code scales a vertical value by W instead; those sites are listed under "Non-16:9 scaling bugs" below.

Sprite rectangles come from layout tables in the exe, 8 x u16 per record (texture index, sprite id, x, y, w, h, texture w, texture h). UVs are computed from the record's own texture size, so a replacement texture must keep the record's size. The common UI pack is archive file 37 (615 textures).

Prim flag word +8 picks how a prim's rect is mapped:

| Prim, flags | Mapping |
|---|---|
| CPrimSprt, bits 29 and 30 clear | both corners mapped by (W/1280, H/720) |
| CPrimSprt, bit 29 set | top-left mapped by (W/1280, H/720); the size stays in pixels (0x211460): x1' = x0 * s + (x1 - x0). Bit 31 scales about the centre instead |
| CPrimSprt, bit 30 set | already in pixels, no mapping (the CBriefingWin backdrop, the loading backdrop, HUD panels) |
| CPrimStretch9 (vf2 0x1FF180) | bit 30 clear: all 9 patch rects mapped by (W/1280, H/720); bit 29 has no effect |
| CPrimLine (vf2 0x1FDE10) | both axes mapped by W/1280 (a bug, see below) |

The CPrim constructor (0x1E4D60) sets bit 29 by default, so a prim keeps a pixel size unless its window clears the bit. Check the flag before treating a stored size as virtual.

CPrimSprt record (constructors 0x1FC3B0 / 0xBF4D60, draw vf2 0x1FC460):

| Offset | Field |
|---|---|
| +0x08 | u32 flags. Low byte: prim type, bit 7 hidden. Byte +0x09: layer. u16 +0x0A & 0x1F: sampler. Bits 21-24: blend mode (table 0x489E88). Bits 25-28: text effect, drawn as extra passes in colour +0x34 before the sprite: 1 drop shadow at (+1.5, +1.5), 2 outline of 8 passes at 1.5 (table 0x7FF7695B7150), 3 glow of 13 passes on a radius-5 ring (table 0x7FF7695B7190) at alpha 0x28 followed by the outline. Mode 3 falls back to 2 unless the language (0xCF0CA0() +0x24) is 0, 2 or 3. The offsets are virtual units, so they scale with the screen. Bits 29-31 as in the table above |
| +0x0C / +0x10 | cached scale, W/1280 and H/720; the atlas setters overwrite it with W/1920 and H/1080 |
| +0x18 | texture |
| +0x20..+0x2C | uv0 and uv1 (set by 0xC0CEF0) |
| +0x30 | RGBA colour, gamma 2.2 |
| +0x34 | second colour, for the outline pass |
| +0x38 | rect x0, y0, x1, y1 |
| +0x48 | vertex z (draw depth) for all four corners, default 0.0. 0x547DF0 writes opcode 0x49 with the rect, UVs, colour and this value into the command buffer (+0x2B58); the render thread's handler (table 0x78AAD0, entry 0x49 = 0x5460F0, then 0x54F050) emits the quad through 0x54F220 into the 2D batch (device +0x2A20 / +0x2A28), four 0x18-byte vertices (x, y, z, colour, u, v) and six indices. The status panel sets 0.1 on 13 of its sprites, and the Duel HUD on 22 (its gauge mask pass) |

CPrimQuad keeps four UVs at +0x20, four colours at +0x50 and four corners at +0x60. CPrimStretch3 and CPrimStretch9 keep their rect at +0x38. The Stretch3 draw (0x1FE5D0) hides the prim when +8 bit 7 is set; byte +0x60 picks the stretch direction (0 vertical, anything else horizontal); the caps +0x54 / +0x5C are atlas pixels divided by 1.5, and +0x58 is the middle texel width. With bits 29 and 30 clear, the stretched axis is scaled to the screen (W / 1280 or H / 720) while the cross axis stays in pixels (for a horizontal stretch, y1 becomes y1 - (1 - H / 720) x y0). Bit 29 sends each patch through the corner mapper 0x211460, and bit 30 maps nothing. The constructor 0x1FE4E0 clears both bits, so stock Stretch3 prims always take the first path.

The CBFFieldSelectNaviWin header (+0x98) is such a Stretch3, built by the host constructor 0x3FE9E0, and its flags are never changed. vf8 0x3F7710 sets the origin (62, 124); vf11 0x3F7780 sets the rect to (O.x + 1134, O.y + atlas height x W / 1920) and one store at 0x3F792A sets the caps 283.5 / 244.5 atlas px (189 / 163 virtual), middle 12, horizontal. It is drawn 1134 x W / 1280 wide, with its top at 124 x H / 720 and its height atlas height x W / 1920. That is correct only at 16:9: at 2560 x 1080 the header is 33 % too tall.

Atlas art is authored for 1920 x 1080. A sprite's size is its atlas size in pixels times (W/1920, H/1080); the two factors are cached in prim +0xC / +0x10 at setup (0x420770, 0x427280 and 0x426480 set them on the sprite set at 0xC074C0), while positions stay virtual. The cached factors go stale after a live resolution change until the window is rebuilt. A few helpers use W/1920 on both axes, which keeps the art's aspect and follows the width only: the CMenuButton spin icon, the HUD party portraits, the mode-select glows and arrows (0x423B50, 0x423E10) and 0x20C850. On a non-16:9 screen those are proportionally too large or too small for the height; min(W/1920, H/1080) would keep them inside it.

### Window placement

Windows have no anchor fields. Every position is an absolute virtual constant in code, written in one of two ways:
- the parent writes the child's origin field before opening it (CFormationSettingWindow +0x1198, CTacticsBonusInfoWindow +0xDD8, CBattleSkillInfoWindow +0x1A8, CCharacterInfoWin +0x108, Gauntlet keystone window +0x598, difficulty window +0x658, battlefield info window +0x1258, CWeaponInfoWin +0xB8 / +0xC8);
- or the window's own vf8 or constructor writes it.

vf11, called from vf2 every frame, lays out every element from that origin, so moving the origin field moves the whole window. A window's screen side is implied by its numbers only: the Select Stage panels all end at x 1190 (1280 - 90), and Formation Settings uses columns at x 96, 426, 886 and 970.

The origin field differs per class; read it from the class's own vf11.

| Class | Origin field |
|---|---|
| CGemWin, CWeaponLineupWin | +0x9C / +0xA0 |
| CWeaponSellLineupWin | +0x98 / +0x9C |
| CWeaponCatalogueWin, CMaterialInfoWin, CItemInfoWin, CWeaponFusionStepWin | +0xA0 / +0xA4 |
| the select-number windows, CCharaStllWin | +0xA4 / +0xA8 |
| COrbInfoWin, CNeedMaterialInfoWin, CAttributeExplainWin | +0xA8 / +0xAC |
| CWeaponChooseWin family | +0x98 / +0x9C, set through 0x350580 (win, x, y), which also lays out its 9 buttons |
| CCharacterInfoWin | +0x108 / +0x10C |
| CGetWeaponInfoWin | +0xB8 / +0xBC |
| CUnlimitedQuestInfoWindow, CBFLeaderSelectWindow, CBFFieldSelectWin, CBFFieldSelectNaviWin | +0x8F8, +0xF98, +0x3DAC0, +0x12760 |

Some windows lay out in vf10 and leave vf11 empty (CCustomizeWinComment, CNetPlatformSelectWin, CNetDifficultySelectWin). The options pages, the Duel and online windows (except COnlineAccountWin +0x119C) and CKeyboardWin have no usable origin field and draw at absolute constants. The castle wrappers CWeaponShopWin, CRestaurantWin, CInGameStoreWin and CAngelWin have no prims; each holds its real menu at +0xC0 and shares vf5 0x464A20.

A parent's write does not stick on windows that re-set their own origin every frame in vf11: CAllNeedMaterialInfoWin's four CMaterialInfoWin children (vf11 0x437990), CQuestRewardWindow (panel at (400,180), 344 x 236) and CBFLeaderSelectWindow. Moving these means changing the constants.

Layouts that depend on the language index:

| Window | Japanese, Chinese (0, 2, 3) | English (1) |
|---|---|---|
| CWeaponShopChooseWin, the lot chooser | x 234 | x 258 / 274 |
| Customize lists | 744 / 758 wide at x 261 / 268 | 1052 / 1066 wide at x 107 / 114 (both centred on 640) |
| CWeaponFusionStepWin | linked | not linked |

Pause history list x is 96 or 56, Gallery voice list x 76 or 60, and wallpaper icon x 910 or 914, by language. CNeedMaterialInfoWin rows also change with language. A placement table for these windows needs a language key.

Helpers: 0x20A2F0 (set, prim, &size, &pos, frame) draws a 9-slice frame; with frame 1 the drawn rect is pos + (-7, -2) and size + (14, 10). 0x1ED8A0 (box, &pos, &size) places a system dialog with a fixed inner padding of 24. 0x200F30 draws a 9-slice of pixel prims mapped by W/1280 and H/720. 0x20C470 draws a band of height atlasH * H/1080. 0x20CFA0 and 0x20D170 draw a column header (rect 28 high, 20 x 20 icon).

The per-character ASCII advance-width tables for text measuring are built by static initialisers before WinMain, scaled from the default resolution index 6 (1920). Non-ASCII glyphs are measured live.

### Lists and the item arena

A CListBase list holds item records in a per-frame arena and draws separate row objects.
- `UiItemPool_Alloc` (0x1F0450, CListBase vf1) hands out n x 0x28 bytes from the arena, or null when it is full. It never frees; the memory comes back when the frame exits.
- Each frame supplies its own arena in its enter routine (vf12) and clears it in vf13. Capacities per frame: 0x960 units in battle, 0x3000 for character select, 0x2F9C4 for Musou Battlefields editing, 0x80 for Duel. Measured live: Free 12,288 units, Gallery 5,120 (0x1400), Options 2,048. Its only call site is the shared list init (0x1F1552 in 0x1F14B0, every list window's vf8), which stores the result at list +8 without a check, so a full arena means a near-null write on the first item loop (UiList_Clear 0x1F1570, for example). UiList_Clear zeroes +8 but returns nothing to the arena, so the 31 windows that clear in vf9 (shops, customize, alchemy, the battle result card list with 290 entries, the party result and bond check windows) allocate again on every reopen. In battle, the pause map's army and history lists take 164 entries once, so the 0x960 arena fills only if result or bond windows are reopened about eight times in one routine. The battle arena (2,400 units) is reset every battle and normal play stays under it. The Gauntlet camp arena (CWBCastleFrame +0x157D8, 12,288 units) is reset only when Battle Preparations opens (0x456400). The weapon shop does use this arena ([0xBC4CD0] = camp frame + 0x157D8), which holds about 6,800 units on reaching the blacksmith. Re-opening the purchase list does not grow it: nine re-opens measured live added nothing, because cancelling only hides the child windows (callbacks 0x411B00 / 0x411B70) and the lists are allocated once, when CWeaponPurchaseWin attaches. So the shop cannot fill the camp arena by reopening. Closing the shop and coming back also leaves the arena unchanged. The shop's help pages (Back, 0x401F80) set seen-flags in the save data at GD +0x34DB0.
- List init (0x1F14B0, called from the window's on-open) resets the list, stores the capacity at list +0x10 (0x1F152D) and calls vf1 for storage only when list +8 is null (0x1F1546), so it allocates once per frame visit. The arena state is three globals: used count 0xBC2D88, limit 0xBC2D54 and base 0xBC4CD0. The allocator hands out base + used x 0x28 when used + n fits under the limit and returns null otherwise. The camp frames that own the weapon shop and alchemy windows (CFreeFrame vf12 and 0x459870) set the limit to 0x3000.
- Record +0x20 is the item's data pointer and sort key. `0x1F0310` merge-sorts records through the list's comparator (+0x30) with a 1,000-entry scratch; longer lists stay unsorted.
- Visible rows are CListLineCtrl objects (0x110 bytes) embedded in the window and chained at list+0x40. `0x1F2100` lays them out; `0x1F1AC0` draws them between two clip prims.

Template lists (CListTmpl, used by the Promote and Upgrade Stone windows) and a few tab classes have their own vf1 and do not use the arena.

List placement. 0x1F3F70 (list, x, y) stores the CListBase origin at list+0x120 / +0x124. The drawn top-left is list+0x50 = x + left pad and +0x54 = y + top pad + header height. Row pitch is line height plus the spacing at +0x60, and each list clips to its own CPrimScissor members. 0x1F3AF0 draws the frame (the frame object sits at list+0x138).

| CListBase field | Meaning |
|---|---|
| +0x120 / +0x124 | origin (x, y) |
| +0x128 | top pad |
| +0x12C | left pad |
| +0x130 | right pad |
| +0x134 | bottom pad |
| +0x378 | fixed-frame flag: when non-zero the frame uses the size at +0x37C / +0x380 instead of content + pads |
| +0x368 / +0x36C | a second flag and point pair, used by CLevelUpWin, CBriBondPanelListWin and CMBPanelListWin |

Shop lists use pads 6 / 36 / 36 (officer lists) or 42 / 36 / 36 (item lists). The frame size (0x1F3AF0) is content width + left pad (+0x12C) + right pad (+0x130) by content height, header and footer + top pad (+0x128) + bottom pad (+0x134), stored at +0x388. When +0x378 is set the stored size at +0x37C / +0x380 is used as is. The constructor (0x1F3940) zeroes both; the owning window's setup sets the flag and writes the size: the Duel ranking list (0x3B2851 / 0x3B2858) 766 x 516, 0x3B3C01 613 x 516, 0x3D8C53 500 x 486 and 0x3CF0BB 238 x 486.

**Settled:** the +0x368 / +0x36C pair (window +0x410 / +0x414) has no reader. Its only writers are 0x3F18C0 (the word 0x101 at 0x3F1972, the floats 1165 / 173 at 0x3F197B) and the list reset 0x1F3A50 (0x1F3A79 / 0x1F3A80). A field trace over every CMBPanelListWin and CBriBondPanelListWin virtual, all 41 list-family vtables, the owners (CPartyMenuWin, CInviteCharaSelWin, CBriefingWin, CBriBondInfoWinSubMenu), the face panels and tab, plus an image-wide displacement scan, finds no read. An earlier scan had checked window +0x368, which is list +0x2C0 inside the sub-object at list +0x280, not this pair. The windows are the banquet invite list (button 4 opens it without a confirm) and the Bond info list in Battle Preparations, both filled by the same writer.

Template grid lists (0x21AF40) read a layout record L at list+8 and put the origin at list+0x40:

| L field | Meaning |
|---|---|
| +0x00 | frame size (output) |
| +0x08 | tab bar offset |
| +0x10 | pad left / top |
| +0x18 | cell w, h |
| +0x20 | gap x, y |
| +0x28 | pad right / bottom |
| +0x30 / +0x34 | columns / rows |

Frame width = cols x cellW + padL + (cols - 1) x gapX + padR, and the height likewise; row pitch = cell + gap. Example: the quest list (CQuestListWindow) uses tab (275, 22), pad (36, 74), cell (476, 44), gap (0, 6), pad (36, 12), 1 column x 8 rows, giving a 548 x 480 frame.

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

### HUD panel anchors

HUD panel positions are baked into each panel's setup code, in 1280 x 720 units. The panel objects are reached through pointers at the RVAs named below. "Split" is the two-player split screen, with p the player (0 or 1).

| Panel | Code | Anchor |
|---|---|---|
| Gauntlet party panel (0xBC2C48) | setup 0x184970 | member base table 0xAE3600: (92, 532) single player, (92, 226) split P1, (92, 538) split P2. Members are placed right to left at base.x + (4 - i) x pitch, pitch 72 single or 64 split. Team gauge base table 0xAE3630: (88, 644) / (88, 337) / (88, 649). The threshold marker x is scaled by 0.722, or 0.642 split |
| K.O. counter (0xBC2C60) | setup 0x165B50 / 0x165DC0, update 0x165FC0 (from 0x1E1A70; in Gauntlet player 0 only) | digits (prim +0x58): rightmost at (1134, 596) single player, pitch 40 to the left, drawn only while the count is above 0. Split: x 1003 (1134 in Gauntlet), y = 310p + 312 (310p + 322 in Gauntlet). Digit cell 48 x 64, scaled by W/1280 on both axes. Label (prim +0x08) at (1045, 644), or y = 310p + 332 split (+369 in Gauntlet), 216 x 44 pixels at 1080p |
| Combo counter (0xBC2C10; digits 64 x 48 and label 104 x 32, x W / 1280, drawn by 0x17E800) | | header (169, 272), or (169, 156) / (169, 466) split; lines from (213, 230), or y = 114 + 310p split. In Gauntlet the panel moves to the right side: header (1086, 565), lines (1134, 523) |
| HUD minimap (map object 0xBC2C78) | draw into target 0x16D0E0; screen rect 0x1691D0, called per player panel from 0x1693D0 | 0x16D0E0 draws the 208 x 208 map prim (+0x98, bit 30) and the markers (+0x15F8) into a render target (0xF56F70). 0.8 is the map zoom at map +0x40, set by 0x16C320 from a setting / 100. On screen: w = h = target size x zoom = 166; x = 1184 - w (constant 0xAE0740), or 1051 + 256 - w when w is over 512 (1056 in two-player); y = 84 (0xADFD18), or 310p + 54 split (355p + 54 in Gauntlet); stored at panel +0x430 / +0x434. The frame is a 3 x 3 slice at (x - 5, 84), size (w + 10, h + 10). At 1280 x 720 the map sits at about (1018, 84), 166 x 166 |
| Pause info map (CInfoMap, 0xBC2C88) | vf3 0x163600 (draw queue) | frame prim 416 x 416 at 0.8; runs only while the pause screen map is open |

Panel contents, from live dumps read with the CPrimSprt layout (1280 x 720 units; per-row data on the PC in research\decode\UI_PLACEMENT_HUD_30NOV.tsv):

| Panel | Contents |
|---|---|
| 0xBC2BF0 (story / free, one per player) | main officer card (layout 0x178E70) at (118, 497), 136 x 156; two sub cards at (79, 497) and (195, 497), 90 x 110; a four-slot icon row at x = 221 + 20i, y 599, 24 x 24 |
| 0xBC2C00 (all modes, one per player) | the attack target's name plate and health gauge, top left: a 0x1120-byte object (constructor 0x17FA60, update 0x17FC30, helpers 0x1807B0 / 0x180320 / 0x181320). Name frame at (75, 50), height 40, glyphs 24 x 24 from (99, 58); gauge at (90, 77), length min(max life, 500) x 28, drawn in 4 bar layers. It shows the player's current target (player +0x5C0, set by 0x243020 from the hit paths), so it is empty until the player hits something, and Gauntlet skips its update |
| 0xBC2C48 (Gauntlet) | three party cards (layout 0x1834F0) at x 392 / 320 / 248, y 532-697. Each has a name plate 88 x 36 at y 626, gauges 68 x 20 at y 609 and 68 x 12 at y 618, digits at y 628 and a portrait frame of 135 x 165 pixels. Card x is anchor + gauge length x 0.722, so it moves with data |

### Duel HUD

The Duel HUD lives in its own holder at 0xBC2C90 (0x7528 bytes). In a Duel the story, K.O., Gauntlet and minimap holders (0xBC2C00, 0xBC2C08, 0xBC2C60, 0xBC2C68, 0xBC2C78) are all null. A live dump holds 344 prims: a 170-prim block per player and 5 shared prims in the centre. Rects in 1280 x 720 units, checked against screenshots:

| Part | Rect |
|---|---|
| centre emblem (+0x7390) | (580, 40), 120 x 48 |
| time limit digits (+0x73E0) | M'SS at x 612 / 628 / 636 / 652, y 54; digits 16 x 20, the ' mark 8 x 20 |
| main officer card | top corners: P1 (128, 44), P2 (1084, 44) mirrored; 69.3 x 128. Anchors are x 84 / 1040, y 44 |
| sub cards | P1 (92, 64) and (184, 88), P2 (1140, 64) and (1048, 88); 48 x 88 |
| gauge row | frame P1 x 188-592, P2 x 688-1092, y 44-84. Health fill (200, 44) 364 x 28, musou fill (200, 59) 380 x 20 |
| status icons | P2 (968, 80) and (1004, 88), 40 x 40 |
| Duel card cross (bottom) | P1 cards at (147, 476), (203, 536), (147, 594), (92, 536), 58 x 78; P2 is P1 + 928 in x. Card counter 25 x 32 at (153, 557) / (1081, 557). The used-card shade is 58 x 72.4 |
| name slots | (316, 88) and (964, 88), 20 glyphs of 18 x 24; not drawn in offline Duel |

The officer cards do not use the story HUD's bottom-left path. They are written by 0x1718C0 (set up through 0x171750) and every frame by 0x171ED0: x = anchor x + 44 x W/1280, y = anchor y, with P2's x edges swapped. The anchor comes from the Duel block init 0x156CE0, and its y uses the width scale (see the aspect bug table).

Holder flags: +0x7524 = shown, +0x7525 = updated this frame (set by the update, cleared by the draw), +0x7520 = emblem and digit colour mode (2 when the value is below 0x709, 1 below 0x1519, else 0).

The 22 Duel sprites with vertex z 0.1 (flags 0x400C0300) are each paired with a CPrimQuad over the gauges. They are the gauge mask pass, which is what the 0.1 depth is for.

The 0xBC2BF0 block at +0x3180 is a dial gauge (a needle quad and 5 sprites, 184 x 80 at (85, 594) from the panel anchor). Its only filler is 0x17C830, called every frame at the end of the Free status update 0x17DFA0. Its value is player +0x5A4, 0 to 30000, which goes up 40 per K.O. (the K.O. handler 0xC8640 writes it). Its rects and values match this reading in a live capture at 1920 x 1080; the name True Triple Attack gauge is still an inference.

Player +0x5C8 holds the target when it is a breakable object rather than a unit. Its only non-null writer is Team_SetObjectTarget (entry 0x243220, pointer store at 0x243285), which fires when the player hits an intact, named breakable object; targeting an officer clears it (0x243211). The store is gated by the gimmick's vtable slot 13 (+0x68): Team_SetObjectTarget (0x243220) takes the map object's placement (+0x178), then its gimmick (+0x60), calls vf13 at 0x24327E and stores only when it returns true. For CGimmickBreak (0x4A0B90) that means placement +0x80 is not -1, max life is above 1.0 and the state is 0. Seen live: breaking the object at key 600 on map 40 on foot set +0x5C8 to the struck part through 0x243285. The target gauge's bar clip sprite is scaled twice by 0xB64620: at 1920 x 1080 it measures 639 x 63 ((length + 10) x 2.25 by 28 x 2.25) where 426 x 42 is correct, so it is drawn 1.5 times too large at any resolution above 1280 x 720 (live capture). The gauge also works for XL unit ids such as 470.

Pause info windows (CInfoMap set): history list at (96, 111) or (56, 111) by language, army list at (117, 111), win / lose panels at (852, 111 + 222i), 350 x 202.

## Main menus

### Base camp

CWBCastleFrame (0x212AF0 bytes, shared by Story and Gauntlet) is the "To camp" loading page shown on the way into camp, not the camp screen itself; a live Gauntlet run confirmed this. Its item arena holds 0x3000 records of 0x28 bytes. The conversation and event list is built from the camp tables (see file 15) and offers at most 5 entries. The officer lists of camp, battle prep and Gallery use the generic list widget with a 12-label tab strip: the 9 faction tabs, an unused slot, Favourite and Team. CTabBase has 28 label slots and the PC variant uses 20.

A character's tab is the character master field at record +0x26 (GD+0x51766 + section x 0x628), value 0-8. Every reader treats 9 or more as "no tab"; character select drops that character entirely, and the Musou Battlefields officer list (0x37E5C0 builder, 0x1F00E0 add) turns -1 into a write far outside the list.

### Battle Preparations and shared windows

Formation Settings and the equipment screens live inside CBriefingWin (global pointer at 0xBC8118), not in CWBCastleFrame. Three callers build CBriefingWin: the CWBCastleFrame helper 0x456400 (Gauntlet camp), CFreeFrame vf12 (Free Mode) and 0x1BCEF0 (the pre-battle menu). The same window objects, at the same positions, serve all three. CTacticsSetWindow sits at CBriefingWin +0xEAB50 and again in CArmoryWin (constructor 0x360110).

The castle shops are shared the same way. CWBCastleFrame (constructor 0x4558C0) holds CWeaponShopWin at +0x8D7D8, whose +0xC0 is CWeaponShopMenuWin; CFreeFrame holds the same CWeaponShopMenuWin at +0xB0298 with no wrapper, and the same vf8 runs, so every shop position applies in Free Mode too.

| CWBCastleFrame offset | Window |
|---|---|
| +0x8D7D8 | CWeaponShopWin (menu at +0xC0) |
| +0xDEB38 | CInGameStoreWin |
| +0x14B640 | CRestaurantWin (CPartyMenuWin at +0xC0) |
| +0x177128 / +0x177220 | CWBCastleEventWin / CWBCastleEnlivenWin |
| +0x1772F8 | CAngelWin |
| +0x180858 | CUnlimitedAutoSaveWin |
| +0x18A7A8 | CBFFieldSelectMainWindow (Select Battlefield) |
| +0x1DF510 | Select Stage |
| +0x20D000 | CModelViewWindow |

CMessageWindow (0xBC9CB0, constructor 0x4E3450) is the menu and story talk window, not the battle one. Its open routine (vf1 0x4E3C00) has four modes (+0x1014C): modes 0 and 1 draw the frame at (228, 501)-(1085, 649) with a 224 x 72 name plate at (456, 458) and text at (492, 563), or (492, 547); mode 2 narrows the frame to (287, 501)-(993, 649); mode 3 uses (180, 486)-(1100, 682) with text at (280, 532). It scales correctly at any aspect.

CWBCastleEventWin draws through this global CMessageWindow and the castle help box. CWBCastleEnlivenWin draws no 2D UI: it reloads castle character models, so its effect is the 3D camp scene. CResumeWin belongs to the front-end mode select, not the battle pause menu.

Sub-menu vf8 functions write the CCharacterInfoWin origin: (356, 146) in team and character select, (629, 146) in equip, (832, 105) in weapon, (725, 145) in item, (761, 243) in level-up, (656, 121) in tactics, (831, 243) in weapon fusion and (464, 146) in reset growth. Shop columns are fixed: officer list at x 62 (buy / sell) or 88 (fusion), item lists at x 49-80, centre panels at x 352-392, CGemWin top right near (947-997, 119-128), and the screen title at (87, 101) on every menu that has one.

The Battle Preparations "Action" page (CBriActionWinPart1) reads its move descriptions from the names table; the three row bases and the section clamp are in [18-game-data-tables.md](18-game-data-tables.md#move-list-text).

### Menu buttons and the shared slot table

CMenuButton (vtable 0xAC2268, 0x230 bytes, constructor 0x1E5DD0) is linked into a CButtonManager (0x1E5650, add 0x1E5860) or a CMultiButtonManager (add 0x1E5BB0). The managers never position anything. A button's origin is +0x30 / +0x34 in virtual units. Its draw (vf3 0x1E5F30) puts the idle label at (x + 2, y); when focused, the glow sprite 0x1A2 at (x - 50, y - 28), the spinner at (x - 49, y - 20) and the label at (x, y - 9); a value text at (x + 395, y + 7), or two lines at (x + 395, y - 6 + 24i). The sprite records are at +0x48 (idle) and +0x50 (alt), sheet rows at +0x58, frame at +0x5C. Button size is (rec w - 4, rec h / rows) atlas pixels times (W/1920, H/1080), so the art scales in pixels while the origin stays virtual.

Every menu that positions buttons from a table reads one .data table at 0xBA7200: 10 slots of (x, y) on a slight arc at a 49-50 unit pitch.

| Slot | 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 |
|---|---|---|---|---|---|---|---|---|---|---|
| x | 117 | 120 | 121 | 122 | 123 | 122 | 121 | 121 | 118 | 115 |
| y | 127 | 177 | 227 | 277 | 326 | 376 | 426 | 476 | 526 | 575 |

Readers include the CBriefingWin menu, the shop (5 buttons), sell (3), alchemy (2), store (4) and fairy (2) menus, the options menu (8) and its pages, the Gallery menus, CFreeOnlineSelectWindow, CCustomizeWinEditDialogueMenu, CArmoryMenuWin, CBriOptionWin, CPadSelectWin, CSaveLoadWin and CResetGrowWin (2 each), and the Duel frames 0x3B4460 (5) and 0x3B5330 (2). The owner writes button +0x30 = slot at build time:

| Owner | Buttons | Rule |
|---|---|---|
| CBriefingWin (buttons at +0x460, page builder 0x336CB0 from vf5) | 32 | visible buttons are compacted: the k-th visible button gets slot k. When the mode is not 8, the last visible button gets slot 9 (115, 575) |
| CArmoryMenuWin (vf8 0x35FCD0) | 7 | same compaction, no last-slot rule |
| CBriOptionWin (vf8 0x3221A0) | 5 | fixed slots 0-4, no compaction; button 4 shows only in modes 7, 8 and 15 |

CBriefingWin button visibility is the byte at state 0xBC8120 +0x14 + i, filled by 0x3340F0 from the per-mode table at 0xACD5FC [mode x 32 + i], then adjusted by flag and save overrides; the mode is state +8. Each mode shows 1 to 11 buttons before the overrides. Button frame ids come from the table at 0xA90650. A menu has no origin field of its own, so moving one means changing the 10 slots (which moves every menu that reads them) or the owner's write.

0xBA7200 is initialised data in the .data section (file offset 0xBA5200 in WO3U.exe), with the same values on disk and in memory; the character-select table at 0xBAEEA8 ((485, 0), (700, 216), (400, 216)) is too. A placement fix can patch either table in the file or in memory.

CTacticsSettingMenuWindow (vtable 0xAD7120, built inline by 0x444940) has 3 CMenuButtons at +0xF8 and a manager at +0x98, but its vf6 / vf7 / vf8 are empty and no code adds the buttons or writes their +0x30: there is no caller, thunk, data pointer or vtable route to either add function. Its select handler 0x445B40 reads a focused index (0 tactics list, 1 edit formation, 2 skill settings) that can never be set. A live check agrees: the window never opens in the Gauntlet or pre-battle flow, and its button list head (+0xB0) is null.

### Character select

The camp START menu is a CBriefingWin of type 7 (Story) or 0xF (Gauntlet); the menu-fill code (0x33413D) reads the enable table at 0xACD610, and both camp rows enable items 0, 3, 6, 20, 26 and 31. The camp's officer and team pick is item 3, CBriCharaSelWinSubMenu holding CBriBushouSelWin (vtable 0xACD3E8). Measured live: its frame sits at (88, 119), 236 wide, with a height that follows the entry count (192 for 3 officers); 11 list lines start at (123, 173) at a 42 pitch; pads 6 / 14 / 14 / 18; the officer card anchors at (356, 146) and the relations panel at (728, 160). Item 1, the route to the full-screen Officer Select (CCharaselWindow), is disabled in every briefing type; that screen opens on Gauntlet entry instead. Other item ids: 0 Armory, 2 Tactics, 4 / 12 Equipment, 6 Bonds, 7 Team info, 9 Missions, 23 Save, 31 Field select. The spinning emblem beside "Select Officer" is two quads with the same corners (the second is the glow), centred on the constant (120, 497), 192 x 192 in 1280 x 720 layout units, turned by the window counter +0x9D9C x 2 pi / 420 (constant 0xADF628; 0x341940 advances it mod 0x1A4, so one turn is 420 frames). The corners are built by 0x347200 / 0x348A80 as half the atlas size, then 0x210E60 applies R x p + T with T = (120, 497) from 0xAB70D0. The draw (0x1FD470 -> 0x211580) maps only corner 0, so away from 1280 x 720 the centre circles by (scale - 1) x the half-diagonal (static reading; one capture would confirm it). The draw adds a fixed corner offset of (1.5, 1.5), a constant in .data that nothing writes.

`charasel_CCharaselWindow` keeps 9 fixed tab lists of 30 section ids each (count +0x9AC[9], cursor +0x9D0[9], members +0x9F4[9][30]). `0x342FF0` fills them from sections 0-144. `CharaSel_DrawPortrait` (0x346CE0) returns at once for an index above 0x95. `Char_IdUsable` (0x4470B0), used by the tactics and Gauntlet dungeon lists, accepts ids below 0x80, 0x80-0x84 only for created officers that exist, 0x88-0x91 only when the DLC record allows, and nothing above 0x91.

### Weapon shop

`WeaponShopWin_Open` (0x4016C0) opens the shop. Each officer's weapon store is at GD+0x1DAD90 + officer x 0x6C0 (27 slots of 0x40: 16 owned, 11 more). When buying into a full store, `WeaponChooseWin_OnReplaceSlot` (0x3515D0) writes the chosen slot. The purchase and sell lists (0x4103C0, 0x419090) cap at 1400 rows.

### Alchemy

Weapon alchemy is recipe-driven. `0x438A10` walks recipe rows 0..144 of file 14119 (see file 18). A row is listed when its weapon row is at most 0x577, its owner officer is at most 0x95 and unlocked, and each of its first-type materials is known (`0x257C50`). `Alchemy_MakeWeapon` (0x439360) computes recipe = id - 1250 and accepts 0..0x90; any other id leaves a null recipe that is then read (a latent null read; no stock path reaches it). Item alchemy (CItemAlchemyWin) uses the 26-row second sheet through `AlchemyRecipe_ListAvailable` (0x257650).

CWeaponAlchemyWin is embedded in CMaterialAlchemyMenuWin. Its vf8 (0x438270) initialises the recipe list at window +0x1548 with capacity 0x91 and adds 8 visible line widgets. The builder 0x438A10 collects rows into a stack array of 148 ints, stores the count at window +0x5548 and writes the line data into 0x91 inline structs of 0x40 bytes at window +0x3108. The capacity is used only to clear storage entries; the count never exceeds 0x91 whatever the capacity, so a larger capacity alone lists no more recipes and only takes more arena entries. The cursor reader 0x438070 checks `cursor < capacity`.

### Gallery

The Gallery menus open the officer menu, Move Test, model change, voice list, face view, wallpapers, events and movies. Event ids are 0..0x56 (87 scenes) and movie ids 0..0x29. `GalleryEvent_Start` (0x2D6050) replays a scene by rewriting the story progress record with a fixed party (characters 30, 101, 47). The model change list holds 41 rows (`0x3C8980`), the voice list 0xB3. Closing the character panel commits the save.

### Duel

`CDuel` vf1 (0x39A010) runs a 17-state loop over these frames: main menu, offline, preset, rule set (`0x39AEC0`, CDuelRuleSetFrame, which is the stage select screen), character select (`0x39B1F0`, CDuelCharaSelectFrame), card select (`0x39B500`, CDuelCardSelectFrame), loading, and the card reward window. The shared duel setup object is at 0xBC8150. A team is 3 officers per side and a deck is 4 cards bound to the D-pad. The card table is game-data item 19 (1000 x 0x3E). The card change window picks a random free card among the first 290 and loops forever when none is free. The preset list holds 0x10 rows.

Small faces come from the small-face manager, a 0x60-byte object whose pointer is at 0xBC2D80. +0 is a mode. +0x48..+0x58 are five ints, a stand-in map for the template sections 0x91..0x95: each is set to -1 when the manager is allocated and again by the Duel windows (0x332F3E, 0x333166). The only writer is 0x353632 in 0x353550. When a descriptor's section is 0x91..0x95 and a mode flag is set (mode bit 32 and [0xBC8200] +0x28 = 1), it stores the real officer of the stand-in, field +0xFC of team member s - 0x91 on that side. The Duel officer preset line (CBushouPresetSelectLine vf3 0x3A9E00) reads the map at 0x3A9F4F for a record whose +0x368 is 0x91..0x95 and accepts the mapped value when it is 0x90 or less (0x3A9F57), otherwise it uses the record's own section or -1; 0x3AE4F0 repeats the same sequence at 0x3AE671..0x3AE6C6. The face draw 0x211E50 draws a small face for a section below 0x98 and returns without drawing for anything else.

### Gauntlet

Gauntlet ("Unlimited") screens include the dungeon select, formation setting, tactics set and tactics list, keystones, summon and fairy menus. The tactics windows list tactic ids 0..0xFF (0xFD..0xFF are user tactics); `TacticsSet_AssignTactic` (0x4457B0) writes one of 3 saved slots at GD+0x36939E. Unlock state and party come from the Gauntlet progress block (see file 17).

Key placements in 1280 x 720 units:

| Screen | Placement |
|---|---|
| Select Stage | map centred on (640, 360), node pitch 100, scrolled every frame from map data (nodes leave the screen by design); the keystone, difficulty and battlefield info panels all end at x 1190 |
| Formation Settings | CSetTacticsSkillWindow 268 x 164 at (86, 135); CTacticsSkillListWindow 601 x 416 at (361, 135); grid columns x 96 / 426 / 886 / 970 |
| Officer lists | CMusouBushouListWin at (88, 119), frame 238 x 486; CBriBushouSelWin at (104, 160), frame 206 x 156 or 206 x 240, in party mode and (88, 119) in all-officers mode (picked by the parent's vf13) |
| Loading page | progress bar (264, 572), 752 wide; scenario panel (109, 213), 440 x 217; officer panel (619, 213), 540 x 318; BGM list origin (176, 89); info panel (584, 415), 520 x 124; the embedded battlefield info window at (304, 100); backdrop in pixels (bit 30) |
| Results | list origins (102, 136) items, (288, 150) field parts, (200, 124) missions, (236, 119) cards; voice panel (206, 219), 862 x 110; dialogs through 0x1ED8A0: bonus weapon (369, 288) 542 x 166, got weapon (634, 443) 542 x 142, bond list (495, 329) 542 x 112 |
| Gauntlet relation list | origin (216, 144) |

CUnlimitedMenu, CUnlimitedInterMission and CUnlimitedLoadMenu are development menus built from CTxtButton with fixed Shift-JIS labels; only CUnlimitedMenu sets positions, at (300, 100 + 50i).

### DLC store

The in-game DLC list rows are CDLCListLine objects; their constructor is at 0x3E92B0.

## Non-16:9 scaling bugs

These sites scale a vertical quantity (a y position, a height or a dim rect) by the screen width. They show correctly at 16:9 only; at any other aspect they are misplaced or mis-sized. The correct vertical factor is H/720 for virtual units and H/1080 for atlas pixels.

| Site (RVA) | Owner / caller | Scaled wrong | Correct |
|---|---|---|---|
| CPrimLine vf2 0x1FDE10 | every line prim, engine-wide | with bit 30 clear, x0, y0, x1, y1 all times W/1280, so line y and length are off | y x H/720 |
| CAllNeedMaterialInfoWin vf11 0x437990, prim +0x8E8 | castle and Free alchemy "all needed materials" overlay | screen dim W x (W/1280) x 720, short of the full height on taller screens | W x H |
| 0x441430, prim +0xA0 (rect +0xD8 / +0xE0) | CFormationSettingWindow vf11 0x4409F0, cell portrait | size (64 x W/1280, 40 x W/1280) | height 40 x H/720 |
| CUnlimitedBtlTutorialWindow vf11 0x4524C0 | Gauntlet tutorial picture | size (512, 292) x W/1280 | height 292 x H/720 |
| CBushouChangeWin vf11 0x3A68F0, band +0x14D0 | Duel preset officer change | band height atlasH x W/1280 | atlasH x H/1080 |
| 0x1CD940 | HUD helper, from the per-panel HUD update 0x1E1A70 | pixel branch: centre y 330 x W/1280, half-size (128, 192) x W/1280 / 2, gauge y 40 x W/1280 (the other branch, 310n + 256, is unscaled) | x H/720 |
| 0x1CE300 | HUD helper, from 0x1E2D40 / 0x1E3D60 | y 330 x W/1280; height 32 x W/1280 (and 32 x 0.75 x W/1280) | x H/720 |
| 0x1CCA80 | HUD helper, called 4 times from `HelpPrompt_Draw` 0x1CC2A0 | y = input y x W/1280, plus 56 x W/1280 | x H/720 |
| 0x1807B0 | target name plate (0xBC2C00), from 0x1E1A70 | name y, height and split offset 50 x W/1280 and 310n x W/1280 | x H/720 |
| 0x1693D0 | battle HUD element, from 0x1678F0 | vertical offset 48 x W/1280 | x H/720 |
| CInfoMapArmyListWin vf10 0x15EE40, prim +0x1AA0 | pause map army-list popup | size (321, rows x 42 + 183) x W/1280; position is the selected army's map point times W/1280 on both axes | height x H/720 |
| battle message window frame (0x2EA5D0) | 3 x 3 frame band, full width, y 443-499 at 720p | band height x W/1280 | x H/720 |
| Duel card setup (block init 0x156CE0) | Duel HUD player cards, their art and sub cards | anchor y 44 x W/1280 (anchor x 84 / 1040 x W/1280 is correct); the cards are drawn from the anchor by 0x1718C0 / 0x171ED0. At 2560 x 1080 the cards sit at y 88 px instead of 66 | x H/720 |
| K.O. counter 0x165FC0, digits prim +0x58 | battle K.O. digits | digit cell 48 x 64, both times W/1280 | height x H/720 |

The backgrounds of the select-number windows (orb and material count) are sized W x (W x 720 / 1280) like the CAllNeedMaterialInfoWin dim. Whether the army-list position is also wrong depends on whether the pause-map image is width-scaled too; its size is wrong either way. These sites were found by scanning every function that reads the width table with 1280 or 1920 and never calls the height getter (44 functions), then tracing each W-derived value into y slots.

Checked and correct: COrochiWorldSubWin +0xB0 and CEditColorPartsSelectWindow +0x1E28 are CPrimStretch9 panels, which ignore bit 29 and scale. The CCardCheckLoadingWin and CCardCheckWin card views are bit-29 sprites whose stored pixel size, (280 x W/1280, 380 x H/720), is correct.

Not a bug: 0x33F0 fills the .data table at 0xC06AD0 (18, 7, 12, 20, 24, 23, 8, 13, 22, ...) with values times W/1280, but it is the proportional font's advance widths, indexed by character - 0x20 in the text measure and draw functions (0x1E8330, 0x1E8DD0, 0x1E9D40, 0x1EC740, 0x1EC820, 0x1ECA10), so the width scale is right.

**Settled:** the other scan hits. 0x2280-0xA230 are boot-time initialisers that always run at resolution index 6 (W / 1280 = 1.5): the ASCII advance tables (0x2280 / 0x56F0 / 0x6860 / 0x33F0 fill 0xBA6CD0 / 0xBA6E50 / 0xBA6FD0 / 0xC06AD0, read by 0x1E8330, 0x1E8DD0, 0x1E9D40, 0x1EC740), the icon-glyph widths (0x79D0 / 0x7DB0 / 0x90E0 fill 0xC06DD0 / 0xC06E30 / 0xC06FE8) and the character-select render target, int(W / 1280) x (320 by 180) (0xA1E0 / 0xA230). Because the text measure uses these fixed tables, text widths are measured at 1.5x at every resolution. The battle HUD hits in 0x156CE0-0x1CE300 all scale by W / 1280 on both axes: the pause map radius 21 (0x15BBE0), the K.O. flash 64 by 48 (0x1664E0, its height also scaled by width), the minimap quad radius 128 (0x169ED0), the arrows radius 21 (0x16A100) and the combo counter (0x17E800).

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

The 32 button ids: 0-3 D-pad, 4 Start, 5 Back, 6/7 L3/R3, 8/9 LB/RB, 10/11 A/B, 12/13 X/Y, 14/15 LT/RT, 16-19 left stick, 20-23 right stick, 24 special, 25-31 Duel / Gauntlet extras. `Input_SetLogical` passes ids 25-28 to the extra button word only in Duel (Mode byte +7 bit 0, mode bit 56) and ids 29-31 only in Gauntlet (mode bit 32), and drops them otherwise; mode bits 24 and 25 play no part. The digital stick deadzone is 7864. Menus swap A and B when option bit 5 at GD+0x5136C is set (see below).

Battle and menus use different confirm / cancel handling. The pad block (pointer at 0xBC9C98, 0x918 bytes, allocated at boot) holds the menu confirm and cancel masks at +0x908 (default 0x200000) and +0x90C (default 0x400000), and a menu-input byte at +0x915 (default 1). Map mode 2 (input +0x54658) picks its map from that byte through 0x283DA0. The main routine's state switch (0x1BFBF0) sets +0x915 = 1 when it moves from state 0 to state 1, 2, 3 or 6. The event main routine's state switch (0x2D3ED0) sets it to 0 when it starts the battle runtime (state 2 to 0) and on 1 to 0, and back to 1 on 0 to 1. The event-scene skip prompt and the camp view reset (0x45A6C0) clear it; the Gallery move test clears it while open and sets it on close.

The option-bit-5 swap does not go through those masks: +0x908 / +0x90C are written only at boot (0x4E2F40). The pad readers (0x283940 / 0x283B00, from 0x2833B0) swap button ids 10 and 11 (A and B) when bit 5 is set and either the pad kind is 1 (0xC93DA0) or mode flag bit 24 or 25 is set. A few screens also test bit 5 themselves: the battle result (0x22DDE0) picks its mask from it and the button prompt (0x1E7900) picks glyph 0x15 or 0x16. Other bits of the same option byte: bit 1 (0x16E750, 0x2872A0), bit 2 (0x188240 suppresses previously seen movie requests from actions 60 and 80), bit 4 (0x1AE330) and bit 6, movie skip (CMovieWindow vf2).

In battle the pad goes through a separate command layer. The pad builder (0x4E1C90) turns XInput into a mask: Back 0x1, L3 0x2, R3 0x4, Start 0x8, D-pad up / right / down / left 0x10 / 0x20 / 0x40 / 0x80, LT / RT 0x10000 / 0x20000, LB / RB 0x40000 / 0x80000, Y / B / A / X 0x100000 / 0x200000 / 0x400000 / 0x800000. Config slot k reads mask table 0x4E1B00[k] (slots 0-7 are bits 0-7, slots 8-23 bits 16-31). The default slot-to-command table (0x269A10, copied to the save's controller block at GD+0x51374, which the player can remap):

| Button | Back | R3 | Start | Up | Down | LT | RT | LB | RB | Y | B | A | X |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Command | 9 | 0x17 | 8 | 10 | 0x15 | 6 | 7 | 5 | 4 | 1 | 3 | 2 | 0 |

Unit +0x100 is the per-unit command word: bit c is command c pressed, bit 27 + c held.

The fixed keyboard map: Arrows D-pad, Space Start, Delete Back, Q / E LB / RB, Esc id 10, Enter id 11, J / K X / Y, WASD left stick, G / H and Y / B right stick. Mouse movement drives the right stick with gain (sens x 0x400 + 0x200) / 16. In Duel and Gauntlet menus a click is B. The custom maps are saved in inputmap0.dat and inputmap1.dat (0xC0 bytes each; reset to defaults when the size differs). inputmapN.dat is player slot N's map (writer 0x282A50, reader 0x282970, buffer input +0x18 + N x 8). The keyboard binding readers (0x281A20, 0x281B90, 0x282260, 0x2823E0) always use slot 0, so inputmap0.dat also holds the keyboard layout.

Key prompts: Messages 0x9C-0xA5 carry button prompts. With a keyboard, `HelpPrompt_Draw` (0x1CC2A0) maps each bound key to an icon through a 256-pair table; with a pad it reads the player's controller block at GD+0x51374 + p x 0x68. The tab-switch icons use textures 499 / 500 with a pad.

## Unknown / unproven

- **Settled:** the Duel HUD layout (live capture, 5 Dec; see Duel HUD above). The card anchor y uses the width scale, confirmed by a live capture at 2560 x 1080 (PlayMode read as 3): all six card anchors sit at y 88 px while the gauge row stays at 66, so on ultrawide the officer cards sit 22 px below their gauges.
- **Settled:** the battle message window's text is centred near the frame band at x 231; for non-CJK text the band grows with the text height, and the second style is outlined.
- Placement gaps: the CWeaponFusionStepWin origin is settled: vf8 0x404270 writes (0, 0), and the real writer is 0x40C0C5 in CWeaponShopFusionBushouSelWin (0x40BFC0), (399, 51) from 0xAE01D8 / 0xADFC88, for languages 0 / 2 / 3 only. The 18 further rows are now read: CEXBFDifficultyWin's frame prims [+0xB0, +0x3D0) are never laid out (vf11 is the no-op 0xB120), with buttons at x 419 / 527 / 637 / 746, y 413 (table 0xAE3670, vf8 0x3FC3B0); the CCharaselWindow overlay +0x390 sits at (0, 0) (anchor 0xC07458, zero and only read) and its sprites +0x900 / +0x950 at (1, 410) (anchor 0xBAEF30, only read); the Customize data lists (select, upload, confirm, ranking) never set flag +0x378 (constructor 0x1F37E0), so their stored 910 x 516 is dead and 0x1F3AF0 sizes them from content (width 816 + 47 + 47 = 910, height n x (148 + spacing) - 8 + header, footer and pads); CStageSelectWin is at (81, 132) (0x1F3F70 at 0x3B8351), 236 x 466 with flag +0x378 set at 0x3B8379; in CEquipInfoWin (vf8 0x327B20) the parent overrides its children after their own vf8: CCharacterInfoWin (629, 146), CWeaponInfoWin (631, 160) 456 x 236 and CItemInfoWin (631, 160) with a 324 x 140 panel; the CEditColorWindow colour map is at (160, 136) (constructor 0x367640, read only by 0x366A12); CSetTacticsSkillWindow +0xFE0 (86, 135) is a dead copy, and the real placement is the grid origin at child +0xD8; each CCharacterInfoWin stat row (0x205E60) spans y -2 to +22 (label cell 20 px, gauge 168 x 16 at +(60, 5), digits 24 tall at +(228, -2)), so the block ends at origin y + 366; the menu table 0xBA7200 is fixed data; and the CUnlimitedInterMission / CUnlimitedLoadMenu labels sit at (0, 0), because CTxtButton +0x30 has no writer. The K.O. pop-up (0x1664E0, 25 sprites at block +0x828, up to 5 digits x 5 zoom layers, atlas 0xA5E724 + language x 0x560 with 96 x 72 cells) is centred at (640 + c - 100k, 360), c = 50 / 100 / 150, half-size (80, 60) x W / 1280, or in split screen y = 201.5 + 310 x player with pitch 60 and half-size (48, 36). It has two scaling faults by static reading: the height is scaled by W, and a pixel half-size is subtracted from a virtual centre, so above 720p the digits shift up and left (40 / 30 px at 1080p). Two online screens stay unproven by design (no online runs): the CSelNetPartWin buttons (+0x30 zeroed at 0x35BE0F / 0x35BEEF, no other writer) and the CDuelInfoRoomListWin list origin (embedded at CSelNetPartWin +0x5CC0, only writer the reset 0x1F3A60). Settled since: the Gauntlet result bond grid sits at (165, 143), 950 x 452, and the material grid at (202, 136), 898 x 430; the CCheckBondListWin list and the CBriWeaponSelWin / CBriItemSelWin pads are read; the CSlotList2 footer sits 10 below the slot panel; the result-flow notices (PreNotice, Notice, Lot, Bond) have no prims of their own and print through the frame's system message window (0x2E3B90); CCustomizeWinCost draws nothing (its vf11 hides all three prims every frame). Some sizes depend on data and have no fixed value: the CSlotList2 slot panel height (slot count), the CTacticsInfoWindow rows (tactic id) and the Select Stage nodes (map data).
- **Settled:** the battle message window at 1280 x 720. MsgWin_Layout 0x2EA5D0 places the frame band (prims +0x9118, also written by 0x2E87F0 for UVs and the constructor 0x2EA230) at rows 443 / 463 / 479 / 499 around the centre H / 720 x 471 and columns 0 / 360 / 920 / 1280; in English the band grows with the text height (+0x93EC). MsgWin_SetText 0x2E87F0 sends the text to the shared renderer 0xBC4D10 (measure 0x1F8330, place 0x1F8C30, anchor 7). Languages 0 / 2 / 3 use a 24 x W / 1280 by 24 x H / 720 box, maximum width 1920, x = (W - text width) / 2 and y = H / 720 x 471 - 12 x H / 720 (467 instead of 471 in Gauntlet, H / 2 when window byte 0 is set). English wraps at W x 0.75 (renderer +0x14D18) and centres vertically on the band. At 1280 x 720 every factor is 1, so x = (1280 - w) / 2 and y = 459.
- **Settled:** HUD bit 8 is the button-mash meter, and message 0xA4 draws the beam prompt.
- **Settled (correction):** "scene 6" is battle exit code 6, Duel endless next stage, and every mode frame handles it (see How it works). The earlier "Gauntlet step, no dispatcher case" reading was wrong.
- **Settled:** file 14286 is the camp narration and 14287 the Gauntlet tutorial.
