.syntax unified
.arm
.arch armv7-a
.fpu vfpv3
.macro site address
.section .p\address,"ax"
.endm

@ Same 11 entries per piece as Z30. Only the points variant keeps signed GU scores.
@ The loop replaces GU's unrolled search, leaving its storage size unchanged.
site 0x0ddb88
piece:
    cmp r1,#0
.ifdef WORLD_POINTS
    ldrne r4,[r0,#40]
    cmpne r4,#0
.else
    popeq {r4,pc}
    cmp r1,#203
    cmpne r2,#1
    poplt {r4,pc}
    ldr r4,[r0,#40]
    cmp r4,#0
.endif
    popeq {r4,pc}
    mov ip,#11
1:  ldrh r3,[r4]
    cmp r3,r1
    ldrbeq r3,[r4,#2]
    addeq r2,r2,r3
.ifdef WORLD_POINTS
    cmpne r3,#0
.else
    beq 2f
    cmp r3,#0
.endif
    beq 2f
    add r4,r4,#4
    subs ip,ip,#1
    bne 1b
    pop {r4,pc}
2:
.ifndef WORLD_POINTS
.ifdef DUAL
@ Three sockets per piece. Only GU can have innate points.
    cmp r2,#3
    movgt r2,#3
.else
    cmp r2,#7
    movgt r2,#7
.endif
.endif
    strh r1,[r4]
    strb r2,[r4,#2]
    pop {r4,pc}

@ Only a row present in the compacted, filtered 30-skill list can affect battle.
actor_rank:
    cmp r0,#0
    bxeq lr
    movw r2,#5060
    ldr r0,[r0,r2]
    cmp r0,#0
    bxeq lr
    add r0,r0,#4
.ifdef DUAL
rank: b ice_rank
.else
rank:
    ldr r0,[r0,#392]
    cmp r0,#0
    bxeq lr
    add r2,r0,#928
    add ip,r2,#60
1:  ldrh r3,[r2],#2
    cmp r3,#0
    beq 3f
    ldrh r3,[r0,#6]
    cmp r3,r1
    beq 2f
    add r0,r0,#12
    cmp r2,ip
    blo 1b
3:  movs r0,#0
    bx lr
2:  ldrb r0,[r0,#15]
    cmp r0,#7
    movhi r0,#0
    cmp r0,#0
    bx lr

.endif
@ Keep +10/+15/+20/+25 locations for Lv1..4. Lv5..7 reuse the disabled
@ negative columns. IDs 384+ are display records, never bits in the GU bitmap.
.macro label_at result, ptr, level, scratch
    add \scratch,\ptr,\level,lsl #1
    cmp \level,#4
    subhi \scratch,\scratch,#14
    ldrh \result,[\scratch,#14]
.endm
resolve:
.ifdef WORLD_POINTS
    cmp r1,#0
    movle r0,#0
    cmp r0,#0
    bxeq lr
    ldrh r2,[r3,#6]
    cmp r2,#224
    ldrhlo r2,[r0,#18]
    blo gu_rank
    b ice_points
.else
    cmp r0,#0
    moveq r1,#0
.endif
limit_rank:
    cmp r1,#7
    movgt r1,#7
rank_loop:
1:  cmp r1,#1
    blt no_skill
    label_at r2,r0,r1,r2
    cmp r2,#0
    subeq r1,r1,#1
    beq 1b
.ifdef WORLD_POINTS
    @ Re-queries return the capped rank and display ID. Never overwrite the point total.
    cmp r3,#0
    moveq r0,r1
    bxeq lr
.else
    strb r1,[r3,#15]
.endif
.ifdef DUAL
    cmp r2,#356
    movlo r0,r2
    bxlo lr
    b native_id
.ifndef WORLD_POINTS
no_skill:
3:  mov r0,#0
    bx lr
.endif
.else
2:  cmp r2,#384
    movlo r0,r2
    bxlo lr
    subs r1,r1,#1
    beq 3f
    label_at r2,r0,r1,r2
    b 2b
no_skill:
3:  mov r0,#0
    strb r0,[r3,#15]
    bx lr

.endif
@ Resolve the name from the same detail row as the final effect. Retain Z30's
@ checked getter for absent or stale effects when changing gear in the UI.
menu_label:
    add r2,sl,sl,lsl #1
    add r2,r7,r2,lsl #2
    b label
preview_label:
    add r2,r7,r7,lsl #1
    add r2,r8,r2,lsl #2
    b label
selected_label:
    ldr r2,[sp,#8]
    ldr r2,[r2,#392]
    add r3,r5,r5,lsl #1
    add r2,r2,r3,lsl #2
    b label
peak:
    mov r7,r0
    mov r0,sb
    mov r1,#95
    bl rank
    vmov.f32 s0,#20.0
    cmp r0,#1
    vmoveq.f32 s0,#5.0
    cmp r0,#2
    vmoveq.f32 s0,#10.0
    b 0xe2878
.ifndef DUAL
@ Spread Shot compares the actual bonus, not the three legacy Attack IDs.
@ A tie goes to Attack to retain its Lv4+ affinity bonus.
attack_vs_spread:
    ldrb r2,[r8,#78]
    cmp r2,#0
    beq 0xdfe98
    ldrb r1,[r5,#11]
    add r1,r1,r1,lsl #1
    add r2,r2,r2,lsl #2
    sub r1,r1,#5
    cmp r1,r2
    blt 0xe041c
    mov r1,sl
    b 0xe040c
.endif
.if (. - piece) > 0x1c0
.error "piece block overflow"
.endif

@ Replace the eleven copies of the same cache reset. Preserve the padding bytes.
site 0x0ddd60
reset:
    mov r5,#0
    mov r1,#11
1:  strh r5,[r0]
    strb r5,[r0,#2]
    add r0,r0,#4
    subs r1,r1,#1
    bne 1b
    b 0xdde10
label:
    cmp r1,#0
    beq 2f
    ldrh r3,[r2,#4]
    cmp r1,r3
    bne 2f
.ifdef WORLD_POINTS
    @ A GU battle ID already is its display ID. Its score is not an Iceborne rank.
    ldrh r3,[r2,#6]
    cmp r3,#224
    blo 2f
    push {r0,r1,r4,lr}
    bl ice_info
    cmp r0,#0
    strne r2,[sp,#4]
    pop {r0,r1,r4,lr}
2:  b 0xdecdc
no_skill:
    mov r0,#0
    bx lr
@ Both battle and the three UI paths use the same score, tree bounds and tier cap.
ice_info:
.else
    ldrb ip,[r2,#15]
    sub r3,ip,#1
    cmp r3,#6
    bhi 2f
.endif
    ldr r3,manager
1:  add r3,pc,r3
    ldr r3,[r3]
    cmp r3,#0
    ldrne r3,[r3,#316]
    cmp r3,#0
.ifdef WORLD_POINTS
    beq no_skill
    ldrh r1,[r2,#6]
    ldr ip,[r3,#100]
    cmp r1,ip
    bhs no_skill
    ldr r0,[r3,#108]
    cmp r0,#0
    bxeq lr
    add r1,r1,r1,lsl #1
    add r0,r0,r1,lsl #3
    ldrsb r1,[r2,#15]
    mov r3,#0
    b ice_points
.else
    beq 2f
    push {r4,lr}
    ldrh r2,[r2,#6]
    ldr r4,[r3,#100]
    cmp r2,r4
    bhs 3f
    ldr r3,[r3,#108]
    cmp r3,#0
    beq 3f
    add r2,r2,r2,lsl #1
    add r3,r3,r2,lsl #3
    label_at r1,r3,ip,r2
3:  pop {r4,lr}
2:  b 0xdecdc
.endif
manager: .word (0x1896c20-0xddd60-8)-(1b-reset)
.if (. - reset) > 0xb0
.error "reset overflow"
.endif

@ All five passes, including Talisman Boost and Secret Arts. ip selects which
@ shared pass to resume; resolve preserves it.
site 0x0dfc34
    mov r3,sl
    bl resolve
    b 0xdfc64
site 0x0e0148
    mov r3,r4
    bl resolve
    b 0xe0178
site 0x0dfec8
    mov r3,r8
    bl resolve
    b 0xe0308
site 0x6308a8
    bl menu_label
site 0x630bd8
    bl selected_label
site 0x58028c
    bl preview_label
site 0x631efc
    mov r2,sb
    bl label
site 0x632308
    add r2,sp,#32
    mov r1,#7
1:  label_at r6,r5,r1,r0
    strb r1,[r2]
    strh r6,[r2,#2]
    add r2,r2,#4
    subs r1,r1,#1
    bne 1b
    ldrh r6,[sp,#34]
    b 0x632378

@ Attack: enter before hunter buffs, not as a post-hoc change to the panel.
@ Strong Attack Z and Unyielding subtract GU's tier in their existing NRO.
site 0x0e23fc
    b atk
site 0x0e2d1c
    bne 0xe2474
site 0x0e2d28
atk:
    mov r1,#18
    bl rank
    beq 1f
    mov r4,r0
.ifndef DUAL
    mov r0,sb
    mov r1,#230
    bl rank
    bne 1f
    mov r0,sb
    mov r1,#227
    bl rank
    bne 1f
.endif
    add r0,r4,r4,lsl #1
    vmov s0,r0
    vcvt.f32.s32 s0,s0
    b 0xe2470
1:  mov r0,sb
    mov r1,#29
    bl 0xe0da0
    b 0xe2400
.if (. - atk) > 0x58
.error "attack overflow"
.endif

site 0x0e405c
.ifdef DUAL
    b might
.else
    b eye
.endif
site 0x0e44e4
    bne 0xe40c8
site 0x0e44f0
eye:
    mov r0,r4
    mov r1,#18
    bl rank
    cmp r0,#4
    blo .Leye
.ifdef DUAL
    vmov.f32 s0,#5.0
    vadd.f32 s16,s16,s0
.else
    mov r0,r4
    mov r1,#230
    bl rank
    bne .Leye
    mov r0,r4
    mov r1,#227
    bl rank
    vmoveq.f32 s0,#5.0
    vaddeq.f32 s16,s16,s0
.endif
.Leye:
    mov r0,r4
    mov r1,#70
    bl rank
    beq 1f
    cmp r0,#7
    moveq r0,#8
    add r0,r0,r0,lsl #2
    vmov s0,r0
    vcvt.f32.s32 s0,s0
    b 0xe40c4
1:  mov r0,r4
    b 0xe4060
.if (. - eye) > 0x70
.error "affinity overflow"
.endif

site 0x0e1c8c
    mov r0,r4
    mov r1,#20
    bl rank
.ifdef DUAL
    beq gu_hp
.else
    mov r1,#100
.endif
    cmp r0,#1
    moveq r1,#115
    cmp r0,#2
    moveq r1,#130
    movhi r1,#150
    b 0xe1dbc

@ Defense and the five elemental resistance skills share their +defense step.
site 0x0e2f88
defense:
    mov r1,#19
    bl rank
.ifdef DUAL
    beq gu_def
def_rate:
.else
    bne 1f
    mov r0,r4
    movw r1,#315
    bl 0xe0da0
    cmp r0,#0
    movne r0,#8
.endif
1:  ldr r2,.Ldef_delta
2:  add r2,pc,r2
    add r2,r2,r0,lsl #3
    vldr s0,[r2]
    vldr s18,[r2,#4]
    vmla.f32 s18,s20,s0
.ifdef DUAL
    cmp r0,#9
    vaddlo.f32 s18,s18,s20
.else
    vadd.f32 s18,s18,s20
.endif
    b extra_def
.Ldef_delta: .word (0xe3a84-0xe2f88-8)-(2b-defense)+(def_values-resists)
.if (. - defense)>0x4c
.error "defense overflow"
.endif
site 0x0e3040
extra_def:
    mov r1,#21
1:  mov r0,r4
    bl rank
    cmp r0,#3
    vmoveq.f32 s0,#10.0
    vaddeq.f32 s18,s18,s0
    add r1,r1,#1
    cmp r1,#26
    blo 1b
    b 0xe2fd4
.if (. - extra_def)>0x38
.error "defense addition overflow"
.endif

@ Keep village and elder-dragon compound bonuses when no dedicated tree is active.
site 0x0e3a84
resists:
.macro resist tree, reg, village
    mov r1,#\tree
    movw r2,#\village
    bl resistance
    vadd.f32 \reg,\reg,s0
.endm
    mov r0,r4
    mov r1,#324
    bl 0xe0da0
    cmp r0,#0
    vmovne.f32 s0,#20.0
    vaddne.f32 s26,s26,s0
    bne .Lwater
    resist 21,s26,260
.Lwater:
    resist 22,s18,263
    resist 23,s30,261
    resist 24,s28,262
    resist 25,s16,264
    mov r0,r4
    mov r1,#19
    bl rank
    cmp r0,#4
    blo 2f
    vmov.f32 s0,#3.0
    cmp r0,#6
    vmovhs.f32 s0,#5.0
    vadd.f32 s16,s16,s0
    vadd.f32 s18,s18,s0
    vadd.f32 s26,s26,s0
    vadd.f32 s28,s28,s0
    vadd.f32 s30,s30,s0
2:  b 0xe3c80
resistance:
    push {r5,lr}
    mov r5,r2
    mov r0,r4
    bl rank
.ifdef DUAL
    beq gu_resist
.endif
    cmp r0,#3
    movhs r0,#20
    bhs 1f
    mov r1,r5
    add r5,r0,r0,lsl #1
    mov r0,r4
    bl 0xe0da0
    cmp r0,#0
    lsleq r0,r5,#1
    movne r0,#15
1:  vmov s0,r0
    vcvt.f32.s32 s0,s0
    pop {r5,pc}

def_values:
    .float 0,0, 0,5, 0,10, 0.05,10, 0.05,20, 0.08,20, 0.08,35, 0.10,35, 0.03,20
.ifdef DUAL
    .float 1.06,25, 1.03,20, 1,15
gu_resist:
    sub r1,r1,#21
    add r1,r1,r1,lsl #1
    add r1,r1,#45
    push {r1,lr}
    mov r0,r4
    bl 0xe0da0
    pop {r1,lr}
    cmp r0,#0
    movne r0,#20
    bne 1b
    mov r0,r4
    add r1,r1,#1
    bl 0xe0da0
    cmp r0,#0
    bne 2f
    mov r0,r4
    mov r1,r5
    bl 0xe0da0
    cmp r0,#0
2:  movne r0,#15
    b 1b
gu_def:
    push {r6,lr}
    adr r6,.Lguards
3:  ldrh r1,[r6],#4
    cmp r1,#0
    moveq r0,#0
    beq 4f
    mov r0,r4
    bl 0xe0da0
    cmp r0,#0
    beq 3b
    ldrb r0,[r6,#-2]
4:  pop {r6,lr}
    b def_rate
.Lguards: .hword 35,9,36,10,315,10,37,11,0,0
.else
@ Suppress weaker standalones only while their stronger GU compound is
@ present in the preceding pass. All referenced IDs fit GU's 352 bit map.
conflicts:
    sub ip,r3,#29
    cmp ip,#2
    bls attack_vs_spread
    cmp r3,#222
    bhi 0xdfe98
    adr r2,overlaps
1:  ldrb ip,[r2],#4
    cmp ip,#0
    beq 0xdfe98
    cmp ip,r3
    bne 1b
    ldrb r1,[r2,#-3]
    ldrb ip,[r5,#11]
    cmp ip,r1
    bhi 1b
    ldrh r1,[r2,#-2]
    add ip,r4,r1,lsr #3
    ldrb ip,[ip,#988]
    and r1,r1,#7
    lsr ip,ip,r1
    tst ip,#1
    beq 1b
    b 0xe041c
.macro beats effect, level, compound
    .byte \effect, \level
    .hword \compound
.endm
overlaps:
    beats 211,2,307
    beats 222,2,260
    beats 146,3,316
    beats 150,3,281
    beats 150,3,299
    beats 154,3,302
    beats 154,3,284
    beats 154,3,282
    beats 154,3,300
    beats 160,3,267
    beats 160,3,285
    beats 160,3,317
    beats 183,3,318
    beats 190,4,266
    beats 190,4,284
    beats 182,2,280
    beats 157,2,286
    beats 157,2,313
    beats 49,2,263
    beats 52,2,261
    beats 55,2,262
    beats 58,2,264
    beats 46,2,260
    .word 0
.endif
.if (. - resists)>0x1fc
.error "resistance overflow"
.endif

site 0x0e0408
.ifdef DUAL
    b load_up
.else
    b conflicts

.endif
@ GU stores true element, i.e. a tenth of World's displayed element. Its
@ element IDs 4 and 5 are Dragon and Ice, not the tree table's order.
site 0x0e6b2c
element:
    ldr r1,[r7]
    cmp r1,#4
    eorhs r1,r1,#1
    add r1,r1,#26
    mov r0,r5
    bl rank
.ifdef DUAL
    beq gu_element
elem_rate:
.endif
    adr r1,elem_values
.ifdef DUAL
    add r1,r1,r0,lsl #3
.else
    cmp r0,#6
    addls r1,r1,r0,lsl #3
.endif
    vldr s0,[r1]
    vldr s18,[r1,#4]
elem_mul:
    vmul.f32 s16,s16,s0
    b 0xe6bd0
elem_values:
    .float 1.0,0, 1.0,3, 1.0,6, 1.0,10, 1.05,10, 1.10,10, 1.20,10
.if (. - element)>0x6c
.error "element overflow"
.endif
@ No claw wounds in GU: keep the two native 45+ tests and the original
@ bonus for an independent compound skill, not a fictitious wound.
site 0x178914
    bl weak
site 0x17892c
    blhs weak
site 0x0e1cb4
weak:
    push {r0,lr}
    mov r0,r8
    mov r1,#71
    bl actor_rank
    moveq r2,#50
    movne r2,#30
    cmp r0,#1
    moveq r2,#10
    cmp r0,#2
    moveq r2,#15
    add r5,r5,r2
    pop {r0,pc}
.if (. - weak)>0x3c
.error "weak overflow"
.endif

site 0x178aa0
    bne boost
site 0x0e6b98
boost:
    mov r0,r8
    mov r1,#75
    bl actor_rank
    beq 0x178ae8
.ifndef DUAL
    bl boost_source
.endif
    cmp r0,#1
    vldreq s16,.Lboost1
    cmp r0,#2
    vldreq s16,.Lboost2
    b 0x178ae8
.Lboost1: .float 1.30
.Lboost2: .float 1.35
.if (. - boost)>0x38
.error "boost overflow"
.endif

@ The old +10/+15/+20 special cases below are unreachable on the Z30 base.
site 0x2b7c08
    bne draw
site 0x0e044c
draw:
    mov r0,r7
    mov r1,#40
    bl actor_rank
    mov r1,#100
    cmp r0,#1
    moveq r1,#30
    cmp r0,#2
    moveq r1,#60
    add r5,r5,r1
    b 0x2b7c0c
.if (. - draw)>0x34
.error "draw overflow"
.endif

@ The native test for monster rage already succeeded. Keep the original
@ compound branches when the standalone skill was not selected.
site 0x0e27f0
    b rage
site 0x0e4198
    b rage_crit
site 0x0e0048
rage:
    mov r0,sb
    mov r1,#94
    bl rank
    moveq r0,sb
    beq 0xe27f4
    lsl r0,r0,#2
    vmov s0,r0
    vcvt.f32.s32 s0,s0
    b 0xe2844
rage_crit:
    mov r0,r4
    mov r1,#94
    bl rank
    moveq r0,r5
    beq 0xe419c
    adr r1,.Lrage
    ldrb r0,[r1,r0]
    vmov s0,r0
    vcvt.f32.s32 s0,s0
    b 0xe41ec
.Lrage: .byte 0,5,5,7,7,10,15,20
.if (. - rage)>0x58
.error "rage overflow"
.endif

site 0x0e27b0
    b red_hp
site 0x0dfc40
red_hp:
    mov r0,sb
    mov r1,#100
    bl rank
    moveq r0,#4
    add r0,r0,r0,lsl #2
    vmov s0,r0
    vcvt.f32.s32 s0,s0
    b 0xe27b4
.if (. - red_hp)>0x24
.error "red hp overflow"
.endif
site 0x0e2870
    b peak

site 0x29de10
    bne stamina
site 0x0e0154
stamina:
    mov r0,r4
    mov r1,#80
    bl actor_rank
    movw r1,#(0xe3fc8-0xe0154-12-(.-stamina))
    add r1,pc,r1
    ldr r0,[r1,r0,lsl #2]
    vmov s0,r0
    vmul.f32 s16,s18,s0
    b 0x29de54
.if (. - stamina)>0x24
.error "stamina overflow"
.endif
site 0x0e3fc8
.Lstamina: .float 2.0,1.10,1.20,1.30

@ Unyielding and Flash supply full Critical Boost even with a Lv1 jewel.
site 0x0e1b44
    b 0xe1b9c
site 0x0e1b48
.ifdef DUAL
gu_element:
    sub r1,r1,#27
    add r1,r1,r1,lsl #1
    add r1,r1,#62
    push {r1,lr}
    mov r0,r5
    bl 0xe0da0
    pop {r1,lr}
    cmp r0,#0
    vldrne s0,.Lsmall
    vmovne.f32 s18,#4.0
    bne elem_mul
    mov r0,r5
    sub r1,r1,#1
    bl 0xe0da0
    cmp r0,#0
    beq elem_rate
    vldr s0,.Llarge
    vmov.f32 s18,#6.0
    b elem_mul
.Lsmall: .float 1.05
.Llarge: .float 1.10
.if (. - gu_element)>0x54
.error "element fallback overflow"
.endif
.else
boost_source:
    push {r0,lr}
    mov r0,r8
    mov r1,#227
    bl actor_rank
    bne 1f
    mov r0,r8
    mov r1,#231
    bl actor_rank
1:  pop {r0,lr}
    movne r0,#3
    bx lr
@ Stack scratch after the 77 eligibility flags and Z30's Unyielding flag.
clear_spread:
    strb r6,[r8,#78]
    mov r7,#1
    b 0xe0674
remember_spread:
    ldrh r1,[r5,#2]
    cmp r1,#222
    ldrbeq r1,[r5,#11]
    strbeq r1,[r8,#78]
    cmp r3,#352
    b 0xe0698
.if (. - boost_source)>0x54
.error "boost_source overflow"
.endif
.endif
site 0x0e0670
.ifdef DUAL
    mov r7,#1
.else
    b clear_spread
.endif
site 0x0e0694
.ifdef DUAL
    cmp r3,#352
.else
    b remember_spread

.endif
@ The recovery timer is 120 ticks on GU hunters. The cat path uses the
@ same final conditional move, with its own timer and flags; do not edit it.
site 0x2a3ab4
recovery:
    mov r0,r4
    mov r1,#118
    bl actor_rank
.ifdef DUAL
    beq gu_recovery
recovery_rate:
.endif
    add r0,r0,#1
    vmov s0,r0
    vcvt.f32.u32 s0,s0
    vldr s16,.Ltimer
    vdiv.f32 s16,s16,s0
    mov r0,#0
    b 0x2a3b18
.Ltimer: .float 120.0
ko_secondary:
    push {r0,lr}
    mov r0,r5
    b ko
ko_primary:
    push {r0,lr}
    mov r0,sb
ko:
    mov r1,#87
    b potency
exhaust:
    push {r0,lr}
    mov r0,sb
    mov r1,#88
    b potency
.if (. - recovery)>0x64
.error "recovery overflow"
.endif

@ Keep GU's stun and drain eligibility tests, ammo flags and caps. Don't
@ change the shared 1.1 literal also used by mount and weapon calculations.
site 0x177cf4
    bl ko_primary
site 0x177d18
.ifdef DUAL
    b ko_store
.else
    usat r3,#8,r7
.endif
site 0x177d6c
    bl exhaust
site 0x2b75fc
    bl ko_secondary
site 0x2b76a4
    bl ko_secondary
@ shortcut: bow-specific code lies beyond IPS24; use a Forge hook for it.
site 0x1776d4
    .float 1.30

@ Fixed stamina costs: use 5% units. Keep GU's 25% compound, bubble and
@ food increments and its 50% reduction limit. No negative skill levels.
site 0x2a5edc
constitution:
    mov r0,r4
    mov r1,#79
    bl actor_rank
    lsl r6,r0,#1
    bne 0x2a5f8c
.ifdef DUAL
    adr r6,.Lconstitution
1:  ldrh r1,[r6],#4
    cmp r1,#0
    beq 2f
    mov r0,r4
    bl 0x2864c4
    cmp r0,#0
    beq 1b
2:  ldrb r6,[r6,#-2]
    b 0x2a5f8c
.Lconstitution: .hword 156,10,275,10,293,10,157,5,286,5,313,5,0,0
.else
    mov r6,#10
    mov r0,r4
    movw r1,#275
    bl 0x2864c4
    cmp r0,#0
    bne 0x2a5f8c
    mov r0,r4
    movw r1,#293
    bl 0x2864c4
    cmp r0,#0
    bne 0x2a5f8c
    mov r6,#5
    mov r0,r4
    movw r1,#286
    bl 0x2864c4
    cmp r0,#0
    bne 0x2a5f8c
    mov r0,r4
    movw r1,#313
    bl 0x2864c4
    cmp r0,#0
    moveq r6,#0
    b 0x2a5f8c
.endif
potency:
    bl actor_rank
    bne 1f
    cmp r1,#88
    moveq r0,#1
1:  add r0,r0,#11
    vmov s0,r0
    vcvt.f32.u32 s0,s0
    vmov.f32 s6,#10.0
    vdiv.f32 s0,s0,s6
    pop {r0,pc}
.if (. - constitution)>0xb0
.error "constitution overflow"
.endif
site 0x2a5fd8
    add r6,r6,#5
site 0x2a6000
    addeq r6,r6,#5
site 0x2a6014
    addne r6,r6,#5
site 0x2a6030
    addne r6,r6,#5
site 0x2a6034
fixed_cost:
    cmp r6,#10
    movhi r6,#10
    rsb r6,r6,#20
    vmov s0,r6
    vcvt.f32.u32 s0,s0
    vmov.f32 s2,#20.0
    vdiv.f32 s0,s0,s2
    vmul.f32 s0,s16,s0
    b 0x2a6080
.if (. - fixed_cost)>0x4c
.error "cost overflow"
.endif

@ Both continuous drains use the same compound list and multipliers.
site 0x2a5dac
    bl runner
    b 0x2a5e14
runner:
    push {r5,lr}
    mov r0,r4
    mov r1,#78
    bl actor_rank
    bne 2f
    adr r5,.Lrun_souls
1:  ldrh r1,[r5],#2
    cmp r1,#0
    beq 2f
    mov r0,r4
    bl 0x2864c4
    cmp r0,#0
    beq 1b
    mov r0,#3
2:  b runner_rate
.ifdef DUAL
.Lrun_souls: .hword 302,284,282,300,154,0
.else
.Lrun_souls: .hword 302,284,282,300,0,0
.endif
.if (. - runner)>0x60
.error "runner overflow"
.endif
site 0x2a6140
    bl runner
    b 0x2a61a8
runner_rate:
    cmp r0,#3
    movhi r0,#3
    adr r1,.Lrun_rates
    ldr r0,[r1,r0,lsl #2]
    vmov s0,r0
    pop {r5,pc}
.Lrun_rates: .float 1.0,0.85,0.70,0.50
.if (. - runner_rate)>0x60
.error "rate overflow"
.endif

@ Hunger changes only the normal drain. Leave heat and other GU penalties alone.
site 0x2a5ad8
hunger:
    mov r0,r4
    movw r1,#260
    bl 0x2864c4
    vmov.f32 s18,#0.5
    cmp r0,#0
    bne 0x2a5b3c
    mov r0,r4
    mov r1,#121
    bl actor_rank
.ifdef DUAL
    bne 1f
    mov r0,r4
    mov r1,#222
    bl 0x2864c4
    cmp r0,#0
    bne 0x2a5b3c
1:
.endif
    cmp r0,#2
    bhs 0x2a5b3c
    vmov.f32 s18,#1.0
    cmp r0,#0
    vmovne.f32 s0,#1.5
    vdivne.f32 s18,s18,s0
    b 0x2a5b3c
.if (. - hunger)>0x64
.error "hunger overflow"
.endif

@ Preserve GU's item exclusions and its existing roll (r5 modulo 100).
site 0x2fb01c
    mov r1,#124
site 0x2fb034
.ifdef DUAL
    bl free_meal
.else
    bl actor_rank
.endif
    mov r1,#25
    mul r2,r0,r1
site 0x2fb050
    cmp r0,r2

@ Heal after GU has checked Recovery Up or its compound (+25%).
@ shortcut: 0x11de208 is beyond IPS24; use a Forge hook for that weapon path.
site 0x179378
    bl heal_other
site 0x29d040
    bl heal
site 0x2e56a8
    bl heal
site 0x2a3cc0
    bl heal_interval
site 0x2a4874
    bne 0x2a4888
    b heal_int
site 0x2a48e0
heal_int:
    bl heal
    sxth r0,r5
    vmov s2,r0
    vcvt.f32.s32 s2,s2
    vmla.f32 s2,s2,s0
    vcvt.s32.f32 s2,s2
    vmov r5,s2
    b 0x2a4888
.if (. - heal_int)>0x28
.error "integer heal overflow"
.endif
site 0x2a6058
heal_interval:
    push {r4,lr}
    bl heal
    vmov.f32 s2,#1.0
    vadd.f32 s0,s0,s2
    pop {r4,pc}
.if (. - heal_interval)>0x28
.error "heal interval overflow"
.endif
site 0x2a6170
heal:
    mov r0,r4
    b 1f
heal_other:
    mov r0,sb
1:  push {r4,lr}
    mov r1,#117
    bl actor_rank
    vmov s0,r0
    vcvt.f32.u32 s0,s0
    vmov.f32 s2,#10.0
    vdiv.f32 s0,s0,s2
    vmoveq.f32 s0,#0.25
    pop {r4,pc}
.if (. - heal)>0x30
.error "heal overflow"
.endif
