@ Shared engine: ice_arm.s with DUAL set. Only decoration primaries may
@ introduce the new trees. GU charm and armor bytes still stop at 223.
@ All live item IDs have just one skill. GU puts the two type
@ bytes together at +5/+6, so read a LE halfword, even for tree 256.
site 0x0ddf98
sockets:
    mov r6,#10
1:  ldrh r1,[fp,r6]
    cmp r1,#0
    ldrne r0,[pc,#0x198]   @ Original literal, exactly at ddfa4.
    ldrne r0,[pc,r0]
    ldrne r0,[r0]
    beq 2f
    bl 0x194230
    cmp r0,#0
    beq 2f
    ldrh r1,[r0,#5]
    ldrsb r2,[r0,#7]
    mov r0,fp
    bl jewel_tree
2:  add r6,r6,#2
    cmp r6,#16
    blo 1b
    b 0xde070
extended_id:
    sub r0,r2,#484
    cmp r0,#EXTRA_ROWS
    movhi r0,#0
    bxhi lr
    adr r1,extra_ids-1
    b expand_id
extra_ids:
    extended_map
    high_map
.if (. - sockets)>0xd8
.error "sockets overflow"
.endif
site 0x0de60c
    cmp r0,#LAST_TREE
    bhs 0x5808f0
site 0x63204c
    cmp r0,#LAST_TREE
    bhs 0x63209c
site 0x632274
    cmp r0,#LAST_TREE
    bhs 0x632610

@ Reuse the GU baseline's old resolver space, stopping before set_jewel.
site 0x0de524
jewel_tree:
    cmp r1,#LAST_TREE
    bxhi lr
    b 0xe0c70
gu_hp:
    mov r0,r4
    mov r1,#42
    bl 0xe0da0
    cmp r0,#0
    movne r1,#120
    bne 0xe1dbc
    mov r0,r4
    mov r1,#41
    bl 0xe0da0
    cmp r0,#0
    moveq r1,#100
    movne r1,#150
    b 0xe1dbc
gu_recovery:
    mov r0,r4
    mov r1,#214
    bl 0x2864c4
    cmp r0,#0
    movne r0,#1
    bne recovery_rate
    mov r0,r4
    mov r1,#213
    bl 0x2864c4
    cmp r0,#0
    movne r0,#3
    b recovery_rate
.if (. - jewel_tree)>0x7c
.error "GU fallback overflow"
.endif

@ Fold seven copies of the native Torso Up scan. Count at most once per piece.
site 0x0df840
parts:
    add r5,sb,#20
    add r7,sb,#284
    mov r8,#0
1:  mov r0,r5
    bl 0xddd48
    mov r6,#0
2:  mov r0,r5
    mov r1,r6
    bl 0xde150
    ldrh r0,[r0]
    cmp r0,#203
    addeq r8,r8,#1
    beq 3f
    add r6,r6,#1
    cmp r6,#11
    blo 2b
3:  cmp r5,r7
    addlo r5,r5,#44
    blo 1b
    b 0xdfa20

@ Match the independent Iceborne tree, never the shared GU battle bit.
ice_rank:
    ldr r0,[r0,#392]
    cmp r0,#0
    bxeq lr
.ifdef WORLD_POINTS
    @ extra_def uses r1 as its loop index across calls, including successful hits.
    push {r1,r2,r4,lr}
.else
    push {r4,lr}
.endif
    adr r4,gu_trees
    add r2,r0,#928
    add ip,r2,#60
1:  ldrh r3,[r2],#2
    cmp r3,#0
    beq 3f
    ldrh r3,[r0,#6]
    sub r3,r3,#224
    cmp r3,#(LAST_TREE-224)
    bhi 4f
    cmp r3,#32
    addhs r3,r3,#224
    ldrblo r3,[r4,r3]
    cmp r3,r1
    beq 2f
4:  add r0,r0,#12
    cmp r2,ip
    blo 1b
3:  movs r0,#0
.ifdef WORLD_POINTS
    pop {r1,r2,r4,pc}
2:  mov r2,r0
    bl ice_info
    cmp r0,#0
    pop {r1,r2,r4,pc}
.else
    pop {r4,pc}
2:  ldrb r0,[r0,#15]
    cmp r0,#0
    pop {r4,pc}
.endif

@ After the last charm / Secret Arts pass, before sorting and eligibility.
@ Only GU rows can suppress an independent Iceborne row.
suppress:
    push {r5-r8}
    ldr r1,[sb,#392]
    add r1,r1,#4
    add r2,r1,#924
    mov r4,r1
    adr r5,gu_trees
1:  ldrh r6,[r4,#2]
    sub r6,r6,#224
    cmp r6,#(LAST_TREE-224)
    bhi 3f
    ldrb r6,[r5,r6]
    cmp r6,#37
    bleq mind_group
    mov r7,r1
2:  ldrh r8,[r7,#2]
    sub r3,r8,#1
    cmp r3,#223
    bhs 4f
    cmp r8,r6
    beq 5f
@ A compound supplies its components only once it actually activates.
    ldrh r3,[r7]
    cmp r3,#260
    blo 4f
    orr r8,r6,r8,lsl #8
    movw ip,#(0xe0500-0xdf840-12-(.-parts))
    add ip,pc,ip
6:  ldrh r3,[ip],#2
    cmp r3,#0
    beq 4f
    cmp r3,r8
    bne 6b
5:
.ifdef WORLD_POINTS
    @ A positive GU subtotal below its threshold must not suppress an Iceborne skill.
    ldrh r8,[r7]
.else
    ldrsb r8,[r7,#11]
.endif
    cmp r8,#0
    movgt r8,#0
    strhgt r8,[r4]
    b 3f
4:  add r7,r7,#12
    cmp r7,r2
    blo 2b
3:  add r4,r4,#12
    cmp r4,r2
    blo 1b
    pop {r5-r8}
    add r4,sp,#0x400
    b 0xe0364

gu_trees:
    tree_map
.if (. - parts)>0x1e0
.error "priority block overflow"
.endif
site 0x0e0360
    b suppress

.ifdef WORLD_POINTS
@ Space after the shared pass branches to e0308. r2 is the second positive ID.
@ A single effect requires ten points. Compact higher ranks fall back in rank_loop.
.section .p0x0dfec8,"ax"
gu_rank:
    cmp r2,#0
    cmpeq r1,#10
    blt no_skill
    mov r2,#1
    cmp r1,#11
    adc r2,r2,#0
    cmp r1,#16
    adc r1,r2,#0
    b rank_loop
.if (. - gu_rank)>0x24
.error "world resolver overlaps the next pass"
.endif
.endif

@ Both inventory passes can skip the whole retired Z range.
site 0x194238
    movw r2,#(FIRST_ICE+N_ICE-2638)
site 0x195258
    movwne r5,#(693+N_ICE)
site 0x1952b8
    bl advance
site 0x195310
    bl advance
site 0x63233c
advance:
    movw r1,#3330
    cmp r4,r1
    movweq r4,#(FIRST_ICE-1)
    add r4,r4,#1
    bx lr
free_meal:
    push {r4,lr}
    bl actor_rank
    popne {r4,pc}
    mov r0,r7
    mov r1,#230
    pop {r4,lr}
    b 0x2864c4
.if (. - advance)>0x3c
.error "detail panel padding overflow"
.endif

@ Don't change GU's shared 1.10 constant.
site 0x177470
    b airborne
.section .p0x0e44f0,"ax"
airborne:
    mov r0,r5
    mov r1,#107
    bl actor_rank
    vldreq s0,.Lgu_air
    vldrne s0,.Lice_air
    b 0x177474
.Lgu_air: .float 1.1
.Lice_air: .float 1.3
.if (. - eye)>0x70
.error "dual affinity overflow"
.endif
.section .p0x0ddb88,"ax"
native_id:
    cmp r2,#484
    bhi extended_id
    adr r0,battle_ids-356
    ldrb r0,[r0,r2]
    bx lr
battle_ids:
    effect_map

.if (. - piece)>0x1c0
.error "dual piece overflow"
.endif

@ Saturate high Iceborne stun values without changing GU's native byte cast.
.section .p0x0e2d28,"ax"
ko_store:
    push {r0,r1,r2,lr}
    mov r0,sb
    mov r1,#87
    bl actor_rank
    uxtbeq r3,r7
    usatne r3,#8,r7
    pop {r0,r1,r2,lr}
    b 0x177d1c
.if (. - atk)>0x58
.error "dual attack overflow"
.endif

@ The innate charm panel must not mislabel a stale Z tree as an ice jewel.
site 0x587b48
    b innate_label
.section .p0x2a5edc,"ax"
innate_label:
    sub r1,r6,#1
    cmp r1,#222
    bhi 0x587bc0
    b 0x587b50
.ifdef WORLD_POINTS
@ Single-effect trees need 10 points. For all others, floor(points / 5)
@ is exact for every nonnegative signed byte using 205/1024.
ice_points:
    ldrh r2,[r0,#18]
    cmp r2,#0
    cmpeq r1,#10
    blt no_skill
    mov r2,#205
    mul r1,r2,r1
    asr r1,r1,#10
    b limit_rank
.endif
.if (. - constitution)>0xb0
.error "charm panel overflow"
.endif

@ Copy the original 12-byte active rows as words. Both GU sorts are by
@ descending total and ascending ID, with Torso Up appended after sorting.
site 0x0e0480
collect:
    ldr r5,[sb,#392]
    add r0,r5,#4
    add r1,r0,#924
    mov r6,fp
    mov r7,#0
1:  ldrh r2,[r0,#2]
    cmp r2,#203
    moveq r7,r0
    ldrh r2,[r0]
    cmp r2,#0
    ldmne r0,{r2,r3,ip}
    stmne r6!,{r2,r3,ip}
    add r0,r0,#12
    cmp r0,r1
    blo 1b
    mov r0,fp
    mov r1,r6
    mov r2,#0
    bl sort_rows
    cmp r7,#0
    beq 0xe062c
    mov r0,#0
    strb r0,[r7,#11]
    ldm r7,{r0,r1,r2}
    stm r6,{r0,r1,r2}
    b 0xe062c
@ Ice ranks have different descriptions but one name. Draw it once and
@ let the normal cleanup hide rows left over from the previous selection.
detail_rows:
    cmp sl,#1
    ldrhhi r0,[ip,#2]
    cmphi r0,#356
    movhs sl,#1
    uxtb r8,sl
    b 0x6324ac
.if (. - collect)!=0x80
.error "compound table must start at e0500"
.endif
compound_pairs:
    compound_map
.if (. - collect)>0x1ac
.error "component list overflow"
.endif

site 0x0e07f8
inactive:
    add r1,r0,r0,lsl #1
    add r0,sl,#4
    add r1,r0,r1,lsl #2
    mov r2,#2
    bl sort_rows
    b 0xe08bc
sort_rows:
    push {r4-r8,lr}
    add r3,r0,#12
1:  cmp r3,r1
    pophs {r4-r8,pc}
    mov r4,r3
2:  sub ip,r4,#12
    ldrsb r6,[r4,#11]
    ldrsb r7,[ip,#11]
    cmp r7,r6
    ldrheq r6,[r4,r2]
    ldrheq r7,[ip,r2]
    cmpeq r6,r7
    bge 3f
    ldm r4,{r5-r7}
    ldm ip,{r8,lr}
    stm r4,{r8,lr}
    ldr lr,[ip,#8]
    str lr,[r4,#8]
    stm ip,{r5-r7}
    mov r4,ip
    cmp r4,r0
    bhi 2b
3:  add r3,r3,#12
    b 1b

@ In the 105-tree edition the second skill is never used. Expose the
@ joined ID to both the item API and the two native preview controls.
item_tree:
    cmp r4,#0
    movne r0,#0
    cmp r0,#0
    ldrhne r0,[r0,#5]
    pop {r4,pc}
.if (. - inactive)>0xc4
.error "sort overflow"
.endif
site 0x0dec20
    b item_tree
site 0x580e54
    ldrh r1,[r6,#5]
site 0x580e5c
    beq 0x580f3c
site 0x580e70
    bl has_levels
site 0x580e9c
    cmp r8,#0
    beq 0x580f3c
    b 0x580ee8
expand_id:
    ldrb r0,[r1,r0]
    cmp r0,#0
    moveq r0,r2                @ own combat handler, query by full ID
    cmp r0,#87
    beq mind_id
    cmp r0,#249
    bxlo lr
    cmp r0,#255
    bxhi lr
    sub r0,r0,#249
    add r1,r1,#(((EXTRA_ROWS+3)&-4)+1)
    add r1,r1,r0,lsl #1
    ldrh r0,[r1]
    bx lr
.if (. - expand_id)>0x40
.error "effect ID overflow"
.endif
site 0x580f10
    b 0x580f3c
preview_level:
    push {r1,r2,r3,lr}
    ldr r0,[sp,#0x4c]
    ldrh r1,[r4]
    ldr r0,[r0]
    ldr r0,[r0,#316]
    bl 0xdecdc
.ifdef WORLD_POINTS
    ldrhne r0,[r2,#16]
.else
    ldrhne r0,[r2,#18]
.endif
    cmp r0,#0
    pop {r1,r2,r3,pc}
site 0x5807d4
    bl preview_level
    nop
site 0x62aef0
    ldrh r1,[r5,#5]
site 0x62af10
    bl has_levels
site 0x62af3c
    bl jewel_value
site 0x62af88
    b 0x62affc
has_levels:
    mov r8,#0
.ifdef WORLD_POINTS
    ldrhne r8,[r2,#16]
.else
    ldrhne r8,[r2,#18]
.endif
    bx lr
jewel_value:
    cmp r8,#0
    ldrsbne r3,[r5,#7]
    bxne lr
    b 0x62af74

@ Use original skill names, with no separate activation threshold column.
site 0x632300
    mov r3,#0
site 0x6324a8
    b detail_rows
site 0x632580
    b 0x6325b0
@ Replacements that share one native bit must not occupy two active rows.
unique_id:
    add r1,r4,#4
1:  cmp r1,r5
    bhs 0xdfe98
    ldrh r2,[r1],#12
    cmp r2,r3
    bne 1b
    b 0xe041c
.if (. - unique_id)>0x2c
.error "row filter overflow"
.endif
site 0x6325bc
    mov r3,#0

@ Three distinct decorations share GU Load Up. Apply the weapon restriction
@ in both eligibility passes, before the native equipment and ammo checks.
site 0x6323c8
load_up:
    cmp r3,#137
    bne unique_id
    ldrh r2,[r5,#2]
    cmp r2,#67
    beq 0xdfe98
    ldrb r1,[sb,#0x4d4]
    b load_weapon
site 0x0de5bc
load_weapon:
    cmp r1,#4
    cmpne r1,#6
    movweq ip,#TREE91
    movwne ip,#TREE85
    cmp r1,#10
    movweq ip,#TREE95
    cmp r2,ip
    bne 0xe041c
    b 0xdfe98

@ Select the one applicable half of Mind's Eye / Ballistics on this weapon.
.section .p0x0e07f8,"ax"
mind_group:
    ldrb r3,[sb,#0x4d0]
    cmp r3,#4
    cmpne r3,#6
    cmpne r3,#10
    moveq r6,#66
    bx lr
mind_id:
    ldrb r1,[sb,#0x4d0]
    cmp r1,#4
    cmpne r1,#6
    cmpne r1,#10
    moveq r0,#136
    bx lr
.if (. - inactive)>0xc4
.error "mind overflow"
.endif

@ The two dense spans from collect/sort_rows fit the same 77-row output.
@ Preserve the provisional 30 IDs for GU's subsequent eligibility passes.
site 0x0e09c4
merge:
    add r6,r5,#4
    add r7,r5,#928
    mov r4,r7
    add r8,r7,#60
1:  cmp r6,r4
    bhs 0xe0acc
    ldrh r3,[fp,#2]
    cmp r3,#0
    beq 2f
    ldm fp!,{r0,r1,r2}
    stm r6!,{r0,r1,r2}
    cmp r7,r8
    strhlo r0,[r7],#2
    b 1b
2:  add sl,sl,#4
3:  cmp r6,r4
    bhs 0xe0acc
    ldrh r3,[sl,#2]
    cmp r3,#0
    beq 0xe0acc
    ldm sl!,{r0,r1,r2}
    stm r6!,{r0,r1,r2}
    b 3b

@ Actual GU stamina and cap are the float pair clamped at 2a3f94..2a3fa4.
might:
    cmp r5,#0
    beq eye
    movw r0,#0x13e0
    add r0,r5,r0
    ldm r0,{r1,r2}
    cmp r1,#0
    ble eye
    cmp r1,r2
    bne eye
    mov r0,r4
    movw r1,#TREE86
    bl rank
    add r0,r0,r0,lsl #2
    lsl r0,r0,#1
    vmov s0,r0
    vcvt.f32.u32 s0,s0
    vadd.f32 s16,s16,s0
    b eye
non_element:
    vcvt.f32.s32 s16,s0
    ldrb r1,[sb,#338]
    cmp r1,#0
    bne atk
    movw r1,#TREE63
    bl rank
    vldrne s0,raw_gain
    vmlane.f32 s16,s16,s0
    mov r0,sb
    b atk
raw_gain: .float 0.05
.if (. - merge)>0x108
.error "merged table overflow"
.endif
site 0x0e23f8
    b non_element

@ Poison, paralysis, sleep, blast: scale just the matching positive weapon
@ value. Rejoin GU for food and other modifiers, not the global Status Up bit.
site 0x0e69dc
    b status_bonus
.section .p0x62af88,"ax"
status_bonus:
    cmp r1,#4
    bhs 0xe6a4c
    adr r2,ailments
    add r2,r2,r1,lsl #1
    ldrh r1,[r2]
    mov r0,r5
    bl rank
    bne status_amount
status_resume:
    ldr r0,[r7]
    sub r1,r0,#6
    cmp r1,#3
    b 0xe69e0
ailments: .hword TREE58,TREE74,TREE75,TREE78
.if (. - has_levels)>0x68
.error "ailment dispatch overflow"
.endif
.section .p0x0e09c4,"ax"
status_amount:
    adr r1,rates-4
    add r1,r1,r0,lsl #2
    vldr s0,[r1]
    vldr s2,[r8]
    vmov.f32 s4,#1.0
    vmla.f32 s4,s2,s0
    vstr s4,[r8]
    b status_resume
rates: .float 1.05,1.10,1.20,1.30
.if (. - merge)>0x108
.error "status amounts overflow"
.endif
