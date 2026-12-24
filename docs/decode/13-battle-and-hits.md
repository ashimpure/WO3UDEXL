# Battle and hits

This file covers what happens when units fight: melee hit detection, damage, bullets (projectiles), hit reactions, grabs and paired attacks, musou costs, kill rewards and EXP, item and weapon drops, and the battle camera. Reference version: WO3U PC (Steam, 11 December 2026 capture). Every address is an RVA (offset from the start of the loaded exe), read from the unpacked image. Global names (world, battle data, game data, team block, AI manager) are the same as in file 12.

## How it works

Motion_GetAttackRecord (0xD960) returns null outside actions 128..383. Actions 128..319 use the bank at +8 with index action − 128. Actions 320..383 use +0x10 with index action − 320. The bank count at +0x50 bounds the index into the u16 map at +0x38. An index past the count or a map entry of 0x1FF selects the shared default record at 0xBC9D20. An isolated x64 emulation of the lookup checked actions −1 through 512 with synthetic banks, including a 0x1FF entry in each. Otherwise the address is the pointer at +0x20 plus 96 times the mapped row.

An attack record has two hit channels, k = 0 and k = 1. A channel either names a bullet id or holds 5999, which means "melee hitbox". Motion_FrameEvents 0xD2AF0 runs every frame for each unit's current motion. It fires the motion's self-effects at their event frame, runs the melee pass for melee channels, and tests weapon sweeps against map objects. Bullets run in their own pool and reach the same damage code through the bullet hit test.

Every hit, from any source, ends in a CReceivedAttack object (vtable at RVA 0xAB7200, 0xB0 bytes, built on the stack). Its vf1 0xC72D0 dispatches on a kind field and runs damage, guard, reaction and skill hooks.

## Melee hit detection

Call chain:

1. Motion_FrameEvents 0xD2AF0
2. Attack_HitOfficers 0xD3A60 walks the scene's officer list (scene +0x127688 .. +0x127698, next pointer +0x278, unit +0x280)
3. Attack_TestTarget 0xD3F70 per candidate
4. HitShape_Overlap 0x1E390 (inner box test HitShape_BoxTest 0x1D890)
5. Attack_ApplyHit 0xD4C60 on overlap

Attack_HitOfficers skips a target when:

- its slot (+0x60) is 0xB4 or more, it is dead (+0x32D bit 0), or it is the attacker;
- its state (+0x1D8) is 5, 0x17, 0x1A, 0x1B, 0x1C or 0x1F, or it is carried (+0x398);
- its AI entry is inactive (+0xF8 bit 0) or its model flags say "no hits";
- it has status 15 or 25 (cannot be hit), or it plays motion 0x6C;
- the coarse distance |dx| + |dy| + |dz| exceeds a constant, or the line between the two is blocked.

Attack_TestTarget keeps a hit memory per channel of 0xD8 bytes: a 192-bit "already hit" set indexed by target slot, then one re-hit timer byte per slot at +0x18 + slot. The timer loads from attack record +0x16 (k = 0) or +0x26 (k = 1); 0xFF means "never re-hit". Attack record flag 0x1000000 (+0 bit 24, test 0xC3710) makes the two channels share hits: after a melee hit on channel k, Attack_TestTarget also marks the target in the other channel's hit set and loads that channel's re-hit timer, so two overlapping channels cannot hit the same target twice. Hitboxes come from the hit context (count +0x1C, shape records from +0x54), scaled by the unit's rate and placed on bones from ctx +0x1C0. When a hitbox moved since the last frame a second, swept volume is tested too.

Height rule: when the attacker's motion record has flag bit 18 and the target's motion record has bit 20, the target is hit only if the hitbox's low point is at or below the target's height times a constant. Airborne and downed targets dodge low sweeps this way.

Shapes:

| Helper | RVA | Test |
|---|---|---|
| HitCyl_SegmentEntry | 0x1E080 | where a segment enters an upright cylinder (base +0, height +0x10, radius +0x14) |
| HitEllipse_RadiusAt | 0xB2F0 | radius of a flat ellipse (a +0x14, b +0x18, yaw +0x1C) toward a direction |
| Hit_InCone | 0x1D5D0 | xz distance in [min, max] and angle within a cone of given full width |
| Body_OverlapPush | 0x1E950 | body-to-body push-out using actor radius, height and position vfuncs |

## Applying a hit

Attack_ApplyHit 0xD4C60 does nothing when:

- an earlier absorb check returns true;
- the target's next motion is 0x15, 0x21..0x22, 0xB9, 0x140 or 0x1BA..0x1BB;
- the target's motion record has bit 19, unless the two units are paired.

A clash happens when the target's motion has flag 0x200000000 and the attacker's motion has flag 4. The attacker recoils with motion 0x55 (0x54 when it is not riding). Otherwise the engine fills a CReceivedAttack with attacker, target, both records, channel, hit position, yaw and attacker position, and runs vf1.

| Kind | Built by | Path |
|---|---|---|
| 0 | Attack_ApplyHit | normal melee hit: damage 0xC7C00, switch roll, hit handler 0xC8640, kind-0 hit effects 0xCA240 |
| 1 | 0xA6A90, from the bullet hit test 0xA4E40 | bullet hit on the Hydra (see below) |
| 2 | 0xC6B40, from the body-contact test 0x21440 | ram by a ridden mount (classes 0x13..0x15 and 0x1F): damage, drop roll, forced reaction 0x180 + direction index (reaction byte 7, or 8 for elephants), knockback from attacker +0x4E8 |
| 3 | 0xC6D70, from the body-contact test 0x21440 | ram by any other actor (reaction byte 6, see below) |
| 4 | 0xC6F50, from Motion_FrameEvents 0xD2AF0 | motion-event hit against the Duel actors (world +0x18 +0x1050 + side x 0xF60); drop roll and reaction pick when the victim is alive |
| 5 | 0xC7090, from 0x1BE40 (fall), 0x6A620, 0xC8640, 0x230320 | fall-off damage: 33.3 % of max life |
| 6 and any other value | 0xC7150, from 0xC7C00 (secondary damage, flag 1) and the group code 0x93080 (flag 0) | plain damage (0xC7A10, see below) |

Kind 1 (0xC7560) exists only for the Hydra (CActYouja, actor kind 0x1B, unit type 0x33A, an 8-slot pool at world +0x18 object +0x8E3F0, spawned by 0x3B820). Melee skips actor kind 0x1B, so bullets are the only way to hurt it. When victim +0x148 bit 47 is clear and the damage is non-zero, 0xA3BB90 applies it. On defeat the handler sets bit 47, sets +0x19C to min(+0x198, 2.0) and plays action 0x19 or 0x1E. Otherwise it plays a flinch (action 0xF, or 0xA when actor +0x498 is set) each time life crosses 80, 60, 40 or 20 % (float table 0xAE31F0), unless the current action is 10, 15, 20 or 21.

Kinds 2 and 3 come from body contact: the attacker's vtable slot 0x270 returns true when its current action record has +4 bit 11 (animals also need a rider), and it rams the target. Kind 3 (0xC7830) gives the directional reaction 0x180 + direction (knock 15 / 12) when the attacker's class is 8, 9, 10, 0x16 or 0x1F. Otherwise it knocks the target down (action 0x54, knock 100), unless the target's action has +0 bit 13 or +4 bit 17, in which case it plays 0x180 + direction (knock 20 / 15).

Kind 6 runs 0xC7A10. With damage above 0 it does nothing when victim +0x148 bit 33 is set, when a mount action has bit 10, when +0x148 bits 40-42 are set, when status 0x10 is on, or when the target is riding with timer +0x53C below 15. Otherwise 0xADA6C0 applies the damage, and when +0xA6 is set it also spawns the hit effect and plays action 0x47 (0x180 when the action has bit 13).

## Damage

RecvAtk_ComputeDamage 0xC7C00 writes the damage to the object (+0x84). For kind 0 it calls Hit_BaseDamage 0x21E70 unless a bullet is linked.

Hit_BaseDamage:

- Bullets whose data has +0x60 bit 30 deal (byte +0x17 / 100) x victim max life.
- Fixed bullet ids: 0xDB5 = 30 % of max life, 0xDBB / 0xDEB = 5 %, 0xDB4 = 300, 0xDBA = 100, 0xDEA = 50.
- With no attacker: power byte (record +0x17, or +0x27 for channel 1) x 10 x 0.5.
- Non-party attacker: share = 100, or 1000 when the attacker is alive with type below 0x60E. Subtract 950 when the victim's type is below 0x60E, then clamp to at least 1. Damage = share x victim max life / 10,000. With types below 0x60E counted as officers this gives: soldier to soldier 1 %, officer to soldier 10 %, officer to officer 0.5 %, soldier to officer 0.01 % of max life. Each attacker status-6 record multiplies the result.
- Party attacker: Unit_GetAttack 0x2BF00 x power byte x 10 / Unit_GetDefense 0x2BFC0 (victim). Status 54 on the attacker sets defence to 100.
- Friendly fire: when the battle flag at RVA 0xBC2BB0 is set, attacks with record flag bit 10 or ids 2, 0xC, 0xCC, 0xCD do 0 unless the attacker's side mask includes the victim's team.

Unit_GetAttack reads actor +0x1B0, or for unit class byte +0x189 other than 0 and 4 a computed value times a per-class float table, capped. In Gauntlet it adds the +0xC values of status-0 records. Unit_GetDefense is the same with status-1 records. Every branch with an attacker then runs Hit_DamageScale and Hit_ElementBonus (element bonus cooldown is status 40).

DamageCalc_Init 0x22370 builds a second damage object: attack record byte +0x17 x attacker +0x1D0 / defence, with extra multipliers when the victim's life is below two fractions of its max.

The victim's life is +0x19C and its max +0x198. Actor +0x78 / +0x7C hold the current and end motion frame.

## Reactions

RecvAtk_PickReaction 0xCBC60 picks the victim's reaction from its state (+0x1D8) and its action record bits. States 8, 9, 10, 22 and 31 (with action bit 15 clear) play a reaction from 0xCD8E0. Action bit 16 plays action 0x1A8. Attack record bit 16 (bit 17 on the alternate hit) switches to the alternate pick 0xCDA40. Officer-class victims (type below 0x60E, or a player) are kept off the alternate pick when attack-record flag bit 3 is set. In Gauntlet, player victims of a flagged hit skip the pick.

An updater method at 0x705C0 picks the directional hit motion from the hit angle: |angle| <= pi/4 gives 0xD (front), >= 3 pi/4 gives 0xE (back), and the sides give 0xF and 0x10. Unit kinds 5 and 0x50 always get 0. Riding victims use the mounted reaction set (0x1BE / 0x25, 0x1C3 / 0x2A and others).

RecvAtk_CheckGroundReaction 0xCCEB0 handles grounded victims (height at or below a constant). It reads the reaction motion from attack record u16 +0x1A (or +0x2A) and excludes 0x1E6.

## Grabs and paired attacks

Hit_TryGrab 0x80890 runs when the hit record's byte +6 bit 0 is set. It refuses dead units, targets in states above 6 or equal to 5, targets riding or already grabbed, targets of weight class above 15, and targets out of reach or not in front. On success the target moves to the grabbing piece. Attacker +0x148 bit 16 marks "grabbing" and target bit 17 "grabbed". The target's slot goes into the attacker's 16-byte list +0x30C.

Hit_TryPairedAttack 0x7FD00 starts a throw or lock-in follow-up. The target must be within 90 degrees of the attacker's heading, on the other side, and reachable in a straight line. When the attacker's side has a free field partner within 150 units of the target, the partner becomes the paired target. Paired_Start 0x80240 links both units through +0x2E8 and sets attacker +0x148 bit 5.

HitList_AddVictim 0x64E30 records hit units in an owner's 60-entry list (owner +0x18 .. +0x1E0). Character ids below 150 go to the front, ids 150..1549 after them, others at the end; a full list takes nothing.

## Bullets

BulletData_Get (0x58580) reads 0xB0-byte records. The loader at 0x2E28E4 assigns files 6729, 6730 and 6731 to +0x778, +0x780 and +0x788 on the world +0x10 object. Their sizes are 352,000, 352,000 and 351,824 bytes, giving 2,000, 2,000 and **1,999** records for ids 0..1999, 2000..3999 and 4000..5998. Out-of-range lookup falls back to record 0. With the three stock files mapped into an isolated emulator, the routine returned the expected address for every id from 0 through 65535 and for −1. Callers use 5999 for "no bullet".

| Offset | Field |
|---|---|
| +0x15 | lifetime multiplier (0xFF = 10,000) |
| +0x60 bit 0 | snap spawn height to the ground; in the hit test 0xA4E40 it also skips the target-height test when the shooter flag is set |
| +0x60 bit 2 | gravity arc: velocity y drops each step and the bullet pitches to its velocity unless +0xA0 bit 7 (0xA0490..0xA04F7) |
| +0x60 bit 5 | piercing: the bullet survives hits until the count at +0x7A runs out |
| +0x60 bit 6 | skip the line-of-sight ray (0xA5E76, ray 0x4CFC90) when the target unit's +0x148 bits 0-1 are set |
| +0x60 bit 8 | no initial velocity |
| +0x60 bit 16 | second gravity constant (0xA04A6) |
| +0x60 bit 17 | chain: spawn the bullet at +0x72 when this one ends |
| +0x60 bit 18 | follow the owner (+0x160 / +0x180) instead of the normal pool move |
| +0x60 bit 26 | at most 6 live per owner; the oldest is ended first |
| +0x60 bit 27 | detonate the owner's planted bullets (spawns bullet 0x13 at them) |
| +0x60 bit 30 | damage as a share of max life |
| +0x64 bit 4 | range to player (Bullet_SetRangeToPlayer) |
| +0x64 bit 13 | clear the second link at slot +0x1B8 when it is the target hit (0xA6780) |
| +0x64 bit 18 | force a single shot |
| +0x64 bit 19 | hit a target only when its unit +0x4D4 float is at or below the computed limit (0xA4E40) |
| +0x64 bit 27 | look up hub entry +0x72 (0x68580) at the hit |
| +0x68 | s16 radius / height offset for ground-following kinds |
| +0x6D | speed |
| +0x72 | follow-up bullet id for the chain (only when 5998 or less) |
| +0x76 | hit sound (used when below 0x365) |
| +0x7A | hit count of a piercing bullet (copied to slot +0x186) |
| +0x82 / +0x84 / +0x86 | spawn offset forward / up / side |
| +0x88 | chain count (copied to slot +0x19E) |
| +0x89 | shot count (0xFF = 1) |
| +0x8A | spread angle step |
| +0xA0 bit 2 | id can be offset by status 76 |

Bullet pool: world +0x28, 256 slots of 0x1F0. Byte +0x182 marks a live slot; live pointers are listed at pool +0x1F008. Bullet_AllocSlot 0xA4E00 returns the first free slot or null, and the spawn is dropped.

| Slot field | Meaning |
|---|---|
| +0x00 / +0x20 | position (current, start) |
| +0x10 | yaw / pitch |
| +0x30 | velocity |
| +0x138 | lifetime |
| +0x13C | age |
| +0x140 | data record |
| +0x148 | bullet id |
| +0x14C | owner slot |

Spawners:

| Function | RVA | Role |
|---|---|---|
| Bullet_Create | 0xA1510 | general spawn, 14 callers |
| Bullet_SpawnFull | 0xA99B0 | slot set-up, per-owner cap, detonation |
| Bullet_SpawnDir | 0xA2850 | N shots along a direction, spread by +0x8A |
| Bullet_SpawnAtTarget | 0xA2140 | aims each shot at a unit; Duel card effects only |
| Unit_FireBullet | 0x2AFE0 | unit wrapper; applies the status-76 id offset |
| Bullet_SpawnUnowned | 0x96C80 | unowned bullet with fake owner 0xB4 + rand % 0x7F4A |
| Unit_AimProjectile | 0x2E570 | aim solver (vf 0x56) for falcon and elephant: pitch -12 degrees in state 1, else clamped to +/-45 degrees with a ballistic solve under gravity |

BulletDef_HasFlag 0xD190 tests the flags as one 64-bit mask over +0x60 (low dword) and +0x64 (high dword). The spawners (0xA2140, 0xA2850, 0xA99B0) copy +0x7A to slot +0x186 and +0x88 to slot +0x19E. In the hit test 0xA4E40 a piercing bullet decrements +0x186 on every hit and ends at 0; any other bullet ends on its first hit. When a bullet with +0x60 bit 17 ends, the pool update spawns the follow-up id from +0x72 through 0xA3120, only while +0x19E is not 0; the child gets +0x19E - 1, or the parent data's +0x88 again when the counter is 0xFF (0xA3AB4..0xA3AE5).

Bullet_PoolUpdate 0xA1220 ticks the live list and frees finished bullets unless their data asks them to linger. Bullet_MoveCollide 0xA8850 snaps grounded bullets to the ground, tests walls and terrain, units and map objects, and ends the bullet. Ground-following kinds (ids 0xF5..0x107 by mask, plus 0x36D) are kept apart by Bullet_SeparateRolling 0xA45A0. Bullet_RemoveByOwner 0xA44F0 ends every bullet of an owner.

The shot-spread routine 0xD90F0 and its callers hold shots in 16-entry stack arrays, so a bullet record's shot count must be at most 16 (or 0xFF).

## Bit 25: weapon element and drain

Bit 25 of an attack row's flag word (row dword +0, byte +3 mask 0x02) has two readers, and no others: a sweep of every bit-25 test, the row's data flow and every caller of the flag testers 0xDE90, 0xC3710 and 0x109420 found none. Virtual calls and whole-row copies are the only blind spots.

- **Weapon element:** Attr_ElementActive 0x1A9F0 tests it at 0x1AB53. For a player-side attacker (+0x148 & 3), the weapon's element skill (item12[e] byte +1, ids 0x1A-0x1E, level from 0xC51230, capped at 10) counts only when the row has bit 25, or skill 0x3B with a full musou gauge, 0x5E with full life, 0x5F with low life, or the streak mode. Otherwise only the row's own element (+0x45) or a status buff applies. Callers: 0xCDDC0, 0xCDE80, 0xCE030, 0xC8320, 0xCD1D0, 0x1AE50, 0x23690.
- **Drain:** the hit handler 0xC8640 tests it at 0xC8F4F-0xC8F5B for a player-side attacker hitting a live victim. Life gain = skill 0x26 level / table value x damage (0x2BB90); musou gain = skill 0x27 level / table value x damage (0x2BE30). The base term is 0 (xmm10, cleared at 0xC8BAB), so an officer without the skill gains nothing. Online mode zeroes both.

**Bullet hits read the bullet's own record.** For most bullet hits, the hit record's row pointer (+0x28) is the bullet's data record (LINKFILE 6729-6731), not the action that fired it. The firing row is used only when that row has bit 22 set (0xA4E40, 0xA56C2-0xA56E0, constructor call 0xA60BD into 0xC68B0). The live bullet is hit +0x38 (0 for melee), its id is hit +0x8C (5999 for melee), and it keeps its firing row at +0x158 (written at 0xA9B90).

Not every bullet reaches the drain test:

- Bullet_PoolUpdate 0xA1220 runs the unit hit test 0xA4E40 only when bullet record +0x60 bit 4 is clear. Bullets with that bit never hit units.
- For a bullet id other than 5999 whose record has +0x60 bit 30 (damage as a share of max life), the CReceivedAttack constructor sets hit +0xA2 = 1 and 0xC8640 returns at once. Those bullets never drain.
- Bullets made by the bit-27 detonate path get +0x158 = 0. A follow-on bullet spawned on a hit copies its parent's +0x158 only when the parent's bullet record has bit 22; otherwise it gets 0.

**Stock pattern.** Counted by attack rows alone, the normal-string finisher carries bit 25 for 136 of 144 officers, and the C3-C6 finishers for 120/144, 120/143, 111/135 and 89/100. C1, C2, specials and the second move page rarely do. Counted by the record the drain test really reads (the bullet record for bullet hits unless the firing row has bit 22; a bullet counts only with +0x60 bits 4 and 30 clear and a damage byte above 0), the N block drains for 140 of the 145 officers:

| Actions | With a drain-capable hit | With any hit |
|---|---|---|
| N (128-143) | 408 | 1,421 |
| S (144-223) | 20 | 2,385 |
| C (224-319) | 863 | 2,365 |
| second page (320-383) | 53 | 1,746 |

For section s = 0..144, file 10102 maps rows 0..135 then 200..208 to Gallery packs 6792+s and 7115+s and battle packs 6937+s and 7260+s. In both sets the 18,432-byte item 1 matches byte for byte between Gallery and battle for all 145 sections. This comparison covers the attack rows only.

The table lists reported exceptions to the drain pattern. A row flag alone cannot establish the result of a hit. For example, Sun Wukong's row 142 has bit 25 set, while bullet 2022 has flags 0x00010000 at +0. For the six packs below, the set-1 item 1 rows with bit 25, numbered from 128, are respectively (242, 250), none, none, (227, 241, 259, 260), (142, 250, 254, 255, 264, 274) and (226, 236, 257).

| Section | Officer | Pack | Reported non-draining actions |
|---|---|---|---|
| 73 | Magoichi Saika | 6865 | N 132, 135, 137; C4 257, 258, 259; C5 264 |
| 93 | Motochika Chosokabe | 6885 | N 133, 137, 139; C3 246 |
| 102 | Motonari Mori | 6894 | C3 245, 246; C5 264, 265 |
| 106 | Musashi Miyamoto | 6898 | N 132, 137, 138; C3 247 |
| 112 | Sun Wukong | 6904 | N 131-134, 140-142 |
| 117 | Himiko | 6909 | N 132, 136, 137, 138 |

Motochika and Motonari have no attack row with bit 25 at all; they drain only through sub-attack bullets whose records carry it (for example Motochika's C4 / C5 bullets 2306 / 2297, Motonari's bullet 2465 on N 133 / 138 / 140). Sun Wukong's N finisher row 142 has bit 25, but its only hit is row bullet 2022, whose record lacks the bit, so it never drains. Himiko deals every normal and charge hit through sub-attack bullets (moveset pack item 2): her charge bullets carry bit 25, her normal-attack bullets do not, and the bit on her rows 226 / 236 / 257 is never read for those hits. Musashi has the bit only on C rows 227, 241, 259 and 260. Some actions mix both kinds of hit: Tadakatsu Honda's 254, 264 and 273 have a melee channel without bit 25 and a sub-attack bullet with it.

**Finding the action for a hit (for a fix):** attacker = hit +0x18, moveset = 0x2C1B0(attacker) (it follows the partner link). The row is hit +0x28 when hit +0x38 is 0; otherwise it is the bullet's +0x158. Invert 0xD960 over the two tables [moveset+8] (actions from 0x80) and [moveset+0x10] (from 0x140): index = (row - [T+0x20]) / 0x60, then find slot s with u16 [[T+0x38]+2s] == index; action = base + s. The loader 0xC3D10 makes the match unique. Attacker +0x88 is wrong for bullet hits, because the bullet can land after the attacker has moved on. A row that matches neither table belongs to another unit's moveset (a linked actor firing for its owner); the static zero row 0xBC9D20 has bit 25 clear. Live, bullet hits from Magoichi's actions 137 and 257 reached the test at 0xC8F4F and resolved to those actions through the bullet's +0x158 row. A check keyed by action alone also covers every bullet of that action; to tell the melee and bullet hits of a mixed action apart it has to look at hit +0x38 or +0x8C as well.

## Musou

The musou gauge is actor +0x1A8 (max +0x1A4). Per-character cost getters are vf52..vf58 of the actor class (0x49460..0x499A0), scaled by skill effect 0x19:

| Slot | Cost | Used by |
|---|---|---|
| vf52 | 150 x factor | musou attack start (Musou_Begin 0x7F160) and the tree condition IntrMusouAttack |
| vf53 | 10 x factor per unit time | held musou: vf53(1) at start, then vf53(0) x frame time each frame |
| vf54 | class table x factor | class-dependent special action and four AI routines |
| vf55 / vf56 | 35 or 10 x factor | switch-in attack variants |
| vf57 | one-off | class-3 action |
| vf58 | - | partner / combined musou (Musou_StartDrain 0x36830) |

Switch-in attacks are picked by Player_AttackSwitch (0x74B10). A quick switch needs the gauge at or above vf55 (vtable +0x1B8) and plays action 210. The heavy switch needs the outgoing character to be in an attack with the charge bit set (flag tester 0x1DE90 with bit 8) and the gauge at or above vf56 (vtable +0x1C0). Checked in game.

The bond switch-in (0x35430, file 10105) uses the outgoing officer's row. At 0x354D5 it reads the active slot from team +0x5A0, then copies the dword at team + slot × 0xF0 + 0xFC into team +0x1960 at 0x354EE. The call to 0x48F50 follows immediately. This path uses the +0xFC id even when the member's +0xF8 section differs. Prior gameplay testing reported no gauge requirement.

Musou_Begin plays the musou motion and spends vf52 unless status 0x21 is on. For player sides it sets the true musou bit (+0x148 bit 20) when life is below 20 % of max or skill effect 0x35 is active. It releases the mount unless bit 54 is set.

Held musou: Musou_BeginHeld 0x7DAC0 (on foot, motions 0x14A normal / 0x14B true, finisher 0x151) and Musou_BeginHeldMounted 0x7D480 (motions 0xB9 / 0xBA) run only when actor +0x148 bit 39 is set. 0x3D460 writes that bit from a per-character u16 at world +0x10 object +0x4EBF4 + char x 0xE. +0x148 bit 40 = held musou active, bit 41 = true held musou, bit 42 = finisher (motions 0x150..0x155, 0xBC..0xBD).

## Kill rewards and EXP

Battle_OnKill_Rewards 0x1DDA30 runs for every KO (12 callers). A killer of 0xB4 means "none". When a player leader falls it queues scenario event 7000 and returns. Otherwise it marks the roster row (+0x19 |= 1), runs Ko_RollDrop, clears the row's member list and gives the killer's team EXP by the victim's roster type (+0x10):

| Class | Victim | EXP |
|---|---|---|
| 0 | group leader | 900 |
| 1 | type <= 0x95 | 600 |
| 2 | type 0x96..0x60D | 300 |
| 3 | unit-table model 0x9C..0xA5 | 100 |
| 4 | other | 3 |
| 5 | other with +0xC set | 2 |

It also updates the KO counters (team member +0x11C officers, capped at 100; +0x120 soldiers), the defeated-officer list and, in Gauntlet, the area danger level. Each character's total KO count is team member +0x118 (u32, capped at 999,999), raised by 0x23EEE0, which Battle_OnKill_Rewards calls at 0x1DE202. Each new hundred calls the 1000-KO comment 0x19AE00 (see "The KO count and the 1000-KO comment" in [12-units-and-ai.md](12-units-and-ai.md)). A type above the stock bands falls into class 4.

## Drops

Ko_RollDrop 0x1DC6A0 sets the KO drop on the roster row (+0x14 kind, +0x16 parameter, +0x19 flags). In normal play the killer team's skill effects roll first, then stock weights of 50 / 10 / 20 %. In Gauntlet the drop comes from the victim's type band (0..0x95 named officer, 0x96..0x60D soldier, 0x7D6..0x89D rows at game data +0x367A84), the area level and the Gauntlet floor. Unit_RollDropOnce 0x1DA310 rolls once per unit in Gauntlet. A named Gauntlet victim can drop its sworn-ally token (kind 0x13, parameter = its section, counted at team +0x1848) or its officer material (kind 0x26, material id 0x100 + section, counted at team +0x1648); 12-units-and-ai.md has the tables and their bounds.

Pickups: Item_ApplyPickup 0x45940 reads a 6-byte item table at game data +0x15A388 (type u16, value s16). Type 0xB is a weapon box, handled by Battle_WeaponBoxPickup 0x23D280:

- which < 3: that member gets weapon char + 0x44C (the fifth-weapon range) with no attributes;
- otherwise: every party member gets one weapon from Weapon_RollDrop 0x26D150, or from Weapon_RollGauntlet 0x26D6F0 in Gauntlet.

Weapon_RollDrop computes a rank R = {0, 0, 5, 10}[difficulty] + 5f + L + b, capped at 33, where L is the battle level (mode +0x30) and b the rare-drop bonus from Team_RareDropChances 0x242320. R picks the tier from the table at RVA 0xAC5D70, the slot count from 0xAC6020 plus a -2..+2 roll, and the attributes from 0xAC53E0 and 0xAC5570. The RNG is x = x x 0x41C64E6D + 0x3039, roll = (x >> 16) % 100, seeded from RVA 0xC0746C.

Battle weapons sit in the team block at team + 0x7F8 + k x 0x40: 50 slots, 47 normal and 3 reserved for special drops. Each record: +8 weapon id, +0xA slot count (0..8), +0xB weapon level (Gauntlet), +0xC eight attribute ids (0xFF empty), +0x14 eight attribute levels (max 10).

A dropped item moves by CActItem vf8 0x44A60. It rests on the floor and bobs, falls with its velocity, then after a random delay flies to the nearer player. An item on a ship is carried by the ship's matrix.

## Melee hit volumes

The only writer of hit context +0x54 is HitShape_Fill 0xDA0B0. Its source is archive 10108: 2,500 part records of 0x4C bytes, indexed by weapon piece +0x48. A record holds two s16 shapes (start x, y, z and delta x, y, z) at +0x00 and +0x0C, the hand at +0x18, a reach mode at +0x1A, 13 triplets (bone, to-next, shape) from +0x1B and an idle effect at +0x43..+0x4A; +0x42 overrides the attach bone for weapon trail cues (ids 6-15 and 0x1B, reader 0x2B20A0). At most 12 triplets and 2 shapes per part are used.

A shape is a swept segment with no radius. Start and start + delta are placed in the previous pose (0xB4460) and in the current pose, and the quad between them is tested against the target's upright cylinder. Older notes that call these boxes are wrong. The shape kind is attack record +0x10 for channel 0 and +0x21 for channel 1; kinds 8-25 are fixed body volumes from .data 0xB8F3A0, and kinds 4 and 5 use a stale shape and should be avoided.

For ports: a Samurai Warriors 4 box maps exactly (start = minimum corner, delta = maximum - minimum, in bind pose). Spheres, cylinders, separating-axis boxes and per-action shape sets have no equivalent and need a DLL hit-shape path.

## Camera in battle

The follow camera controller is at RVA 0xBC8248 +0x10, one 0x700 block per player: +0x34 mode, +0x38 previous mode, +0x50 mode timer, +0x48 flags. Cam_UpdatePlayer 0x474510 runs each frame and Cam_ApplyPreset 0x477F50 reads the preset table at RVA 0xAB5240 (6 x 0x20).

| Preset | Near | Far | Height | Pitch | Mode |
|---|---|---|---|---|---|
| 0 | 400 | 650 | 130 | -13.0 deg | 0, 3, 4, 6..9 (normal play) |
| 1 | 900 | 1100 | 800 | -41.0 deg | mode 1, frames 90..300 |
| 2 | 600 | 750 | 140 | -13.0 deg | mode 1, after frame 480 |
| 3 | 400 | 650 | 80 | -8.0 deg | mode 2 (low camera) |
| 4 | 950 | 1050 | 300 | -16.5 deg | mode 10 (Gauntlet, Cam_SetGauntlet 0x46A3B0) |
| 5 | 1400 | 1500 | 530 | -20.0 deg | mode 11 (Gauntlet zoomed out) |

Mode 2 is set by Cam_CheckActionMode 0x480930 while the player's action has flag bit 12, and cleared by Cam_CheckMountMode 0x480190. Mode 3 is set when the current action has flag bit 10. A mode change re-blends from the current values, so a camera jump during play is a mode change. The battle FOV is 35 degrees, held per controller at +0x310 and copied to the view by Cam_ApplyToView 0x46D9E0.

Event and script control (Cam_SetSmoothOrLetterbox 0x46BBB0, short-event op 14): values 0 / 1 / 3 set follow smoothing 0.1 / 0.05 / 0.03, 4 fixes the camera, 5 / 6 turn the letterbox off / on with an 18-frame fade.

Stage collision keeps the camera out of walls. Cam_CollideWithStage 0x47C8C0 casts rays between target and eye and pulls the eye in front of the first hit; Cam_KeepAboveGround 0x47E220 and Cam_PitchForSlope 0x47B440 handle slopes. Cam_UpdateLockOn 0x47F560 follows a locked target. Cam_TrackUnitTarget 0x483000 aims at a unit during KO presentations (called from the kill-reward path). CamSeq_Update 0x486FA0 runs scripted look-at sequences (states 9, 0xB, 10). Its object is controller +0xE40 (state at +0xE9C), and it is called only from 0x9B8B0, only in Duel layouts (mode byte +7 bit 0). State 9 is the Duel KO camera: 0x4859C0 sets it (0x1E instead when +0xF28 is set), stores attacker and victim and focuses on the victim when a Duel fighter is defeated, from the kill paths 0x6A620, 0xC8640, 0xCA6C0 and 0x230320. Cam_InitViewProjection 0x468FB0 builds the viewport from the HUD width table at RVA 0xAC9D38 (9 entries, 640..3840; an index of 9 or more falls back to 1280).

## Hard limits

| Limit | Value | Where | Past it |
|---|---|---|---|
| Hittable officer slots | slot < 0xB4 | Attack_HitOfficers 0xD3A60 | targets at slot 180+ are skipped |
| Hit memory | 192 bits + 1 timer byte per slot | Attack_TestTarget 0xD3F70 | sized for 180 slots |
| Bullet ids | 0..5998 | BulletData_Get 0x58580 | returns record 0 silently |
| Bullet pool | 256 x 0x1F0 | world +0x28 | spawn dropped |
| Bullets per owner (flagged) | 6 | Bullet_SpawnFull 0xA99B0 | oldest ended |
| Shot count | <= 16 or 0xFF | shot-spread routine 0xD90F0 | stack overrun |
| Victim list | 60 | HitList_AddVictim 0x64E30 | entry not added |
| Officer test | type < 0x60E, id <= 0x95 | damage, EXP, drops, reactions | soldier treatment |
| Battle weapon slots | 50 (47 + 3) | team +0x7F8 | no slot |
| Officer KO counter | 100 | team member +0x11C | capped |
| Camera presets | 6 | RVA 0xAB5240 | fixed |
| HUD width table | 9 entries | RVA 0xAC9D38 | falls back to 1280 |

## Unknown / unproven

- **Open:** bit 25 bullet rule not yet checked live as a life gain (one charge and one normal bullet hit from Himiko with a drain weapon); the linger re-spawn 0xAB3120 not read, so the +0x158 a re-spawned bullet gets is unknown.
- **Unproven:** the drain census counts every row-bullet channel whether or not the motion ever enables it (motion events were not decoded per motion), and 23 row-bullet sources sit on rows without bit 19 (0xD6000 needs bit 19, 0xD8C20 does not). A per-motion read of the channel events would settle which row bullets fire.

- **Settled:** bit 43 (+0x64 bit 11, mask 0x80000000000) means never hit a target whose motion has flag bit 20. Bits 0x200 / 0x400 / 0x800 / 0x1000 in 0xD6000 / 0xD73E0 pick the launch direction. 0x8000 is bullet record +0x60 bit 15, tested through BulletDef_HasFlag (0xD190). When set, the knock (0xD6000 / 0xD73E0) pushes with the target's stored speed (unit +0x2F4); when clear, with frame step x the constant at 0x7FF7695A06C0 x bullet byte +0x6D (shot speed). It applies only to bullets whose effect id (+0x8C, remapped by 0xD1B0) is 0xB0 and reaction kind 0x1A. The result is negated along the attack direction before the launch-direction bits apply.
- **Settled:** camera mode 1 is unreachable. Live, the mode field +0x44 is written 3 then 0 every frame and never 1.
- **Settled:** in Weapon_RollDrop, f is the online flag and mode +0x30 is the battle level (file 50 column 1).
- **Settled:** attack kind 0x5F belongs to Katsuie Shibata (section 95): the grab in motion 0x109.
