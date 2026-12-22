.syntax unified
.arm
.arch armv7-a
.arch_extension idiv
.fpu vfpv3
.macro site address
.section .p\address,"ax"
.endm

@ MHGU 1.4 / compound edition: the final sort emits ONLY eligible IDs. Reuse
@ its 40-byte ID list + 20 redundant status bytes. Keep all 77 detail rows
@ and the following 352-bit compound bitmap at their original addresses.
site 0x0de508
    movw r1,#0x404
site 0x0de520
    b 0xde61c
@ Separate callback for the local, drawn evade test. SDK owns the function entry.
site 0x0de524
evade:
    push {r4,lr}
    mov r4,r0
    bl 0x2864c4
    pop {r4,pc}
@ Apply compound subeffects only after the weapon filter and the 30 cap.
perks:
    add r0,r4,#0x3a0
    mov r1,#30
1:  ldrh r2,[r0],#2
    cmp r2,#0
    beq 4f
    movw r3,#359
    cmp r2,r3
    bne 2f
    ldr r3,[r4,#0x3e4]
    tst r3,#0x80000
    orreq r3,r3,#0x100000   @ Sharpness +1 unless +2
    str r3,[r4,#0x3e4]
    ldr r3,[r4,#0x3f0]
    orr r3,r3,#0x4000000   @ Adrenaline +2
    str r3,[r4,#0x3f0]
    ldr r3,[r4,#0x3f4]
    bic r3,r3,#1           @ no standalone Guts
    str r3,[r4,#0x3f4]
    b 3f
2:  sub r3,r2,#0x160
    sub r3,r3,#13
    cmp r3,#2
    bhi 5f
3:  ldr r3,[r4,#0x3ec]
    orr r3,r3,#0x400000    @ Critical Boost
    str r3,[r4,#0x3ec]
5:  subs r1,r1,#1
    bne 1b
4:  add r0,r4,#0x3a0
    b 0xe0b1c
.if (. - evade) > 0x88
.error "Exceeded blank skill constructor"
.endif
@ Leave the SDK's own applicability hook at 4d0788 in place.
site 0x0de5ac
applicable:
    push {r4,lr}
    mov r4,r0
    bl 0x4d0788
    pop {r4,pc}
site 0x0e0410
    bl applicable
@ Use GU's accepted block reaction, not the guard-power accessor (queried even
@ for sharpness). Leave the style plugin's entry and trampoline untouched.
site 0x0de5c0
guarded:
    push {r4,lr}
    mov r4,r0
    pop {r4,pc}
react:
    push {r0,r1,r2,r3,r4,lr}
    bl guarded
    pop {r0,r1,r2,r3,r4,lr}
    mov r4,r0
    b 0x2f4b2c
.if (. - guarded) != 0x20
.error "Unexpected guard hook size"
.endif
site 0x0de5e0
item_ready:
    ldr r7,[sp,#0x58]
    cmp r0,#0
    beq 0x580f3c
    mov r8,r0
    b 0x580ddc
occupied:
    ldrb r0,[r4,#0x4ca]
    cmp r10,r0
    movhi r10,r0
    strb r10,[r4,#0x4c9]
    b 0x72bf38
preview_tree:
    sub r0,r1,#1
    cmp r0,#(LAST_TREE-1)
    bhi 0x5808f0
    b 0x580640
.if (. - item_ready) > 0x3c
.error "Exceeded constructor tail"
.endif
site 0x2f4b28
    b react
site 0x2dfa08
    bl evade
site 0x0e0984
    b perks
site 0x0de86c
    mov r0,#0
site 0x0deac4
    mov r2,#0
site 0x0dec08
    movw r1,#0x404
site 0x0dec10
    b 0xded0c
@ ITM1 can resolve an item even when there is no corresponding decoration.
item_cost:
    cmp r0,#0
    ldrbne r0,[r0,#4]
    pop {fp,pc}
item_skill:
    cmp r0,#0
    addne r0,r0,r4
    ldrbne r0,[r0,#5]
    pop {r4,pc}
panel_slots:
    mov r1,r0
    ldrb r0,[r1,#0x37a]
    cmp r0,#3
    movhi r0,#3
    strbhi r0,[r1,#0x37a]
    bx lr
@ Scan to the last populated slot in previews, not just the nonzero count.
extent:
    ldrh r1,[r0,#14]
    cmp r1,#0
    movne r0,#3
    bxne lr
    ldrh r1,[r0,#12]
    cmp r1,#0
    movne r0,#2
    bxne lr
    b 0xdb568
restore_first:
    cmp r0,#0
    beq 0x1468b8
    mov r7,r0
    b 0x1467e4
restore_next:
    cmp r0,#0
    beq 0x1468b8
    mov r8,r0
    b 0x146874
cursor_slot:
    uxth r1,r0
    cmp r1,#3
    bhs 0x72bb68
    b 0x72bb1c
@ Discard invalid skill fields in the temporary list, never in the charm record.
first_tree:
    ldrb r1,[r6,#0x10]
    cmp r1,#LAST_TREE
    movhi r1,#0
    b 0x72bf58
next_tree:
    ldrb r1,[r6,#0x11]
    cmp r1,#LAST_TREE
    movhi r1,#0
    b 0x72bf6c
item_color:
    cmp r0,#0
    ldrbne r0,[r0,#0x19]
    b 0x560e7c
@ Never present a non-jewel placeholder as a valid action in the socket panel.
panel_cost:
    cmp r0,#0
    moveq sl,fp             @ restore the text manager for the next socket
    beq 0x72ca6c
    strb r0,[r4]
    b 0x72ca00
@ Skill and effect getters on GU 1.4 have identical 24-byte rows. Return
@ the text index in r0, row in r2, and Z set for a missing row.
tree_text:
    push {r4,lr}
    cmp r0,#0
    ldrne r2,[r0,#0x6c]
    cmpne r2,#0
    moveq r0,#0
    blne 0x4cf018
    mov r2,r0
    cmp r0,#0
    ldrne r0,[r0,#4]
    pop {r4,pc}
.if (. - item_cost) > 0xf8
.error "Exceeded reset tail"
.endif
site 0x5806c8
    bl tree_text
    nop
site 0x5807a0
    bl tree_text
    nop
site 0x580e6c
    bl tree_text
    nop
site 0x580ebc
    bl tree_text
    nop
@ Both innate charm skills share this panel. Use GU's empty field on failure.
site 0x587b64
    bl tree_text
    beq 0x587bc0
site 0x62a5c4
    bl tree_text
    nop
site 0x62af0c
    bl tree_text
    nop
site 0x62afa4
    bl tree_text
    nop
site 0x632064
    bl tree_text
    beq 0x63209c
site 0x632290
    bl tree_text
    mov r5,r2
    beq 0x632610
@ A preview may retain the IDs from a longer effect table.
site 0x58028c
    bl tree_text
    nop
site 0x631efc
    bl tree_text
    nop
site 0x632524
    bl tree_text
    nop
site 0x6308a8
    bl tree_text
site 0x6308f4
    mov r0,r6
site 0x630bd8
    bl tree_text
site 0x630bf4
    mov r0,r5
site 0x630c34
    mov r0,r5
site 0x18e8b0
    b item_cost
site 0x18e8d8
    b item_skill
site 0x560e78
    b item_color
site 0x72c9fc
    b panel_cost
site 0x72c938
    bl panel_slots
site 0x580a4c
    bl extent
site 0x5505a4
    bl extent
site 0x1467e0
    b restore_first
site 0x146870
    b restore_next
site 0x72bb18
    b cursor_slot
site 0x72bf54
    b first_tree
site 0x72bf68
    b next_tree
site 0x1450c8
    usat r1,#8,r1
site 0x145240
    usat r1,#8,r1
site 0x0e0ed0
    mov r0,#0
site 0x0e0ba8
    movw r1,#0x404
site 0x0e0bc0
    b 0xe0cbc
@ The rest of this old unrolled initializer is now free, up to 0xe0cbc.
page:
    cmp r8,#1
    ldreq r2,[fp,#0x54]
    movne r2,#0
    cmp r2,#0
    ldrbne r2,[r2,#13]
    cmp r2,#20
    movhs r2,#20
1:  cmp r2,#10
    blo 2f
    ldrh r1,[r3,#20]
    cmp r1,#0
    beq 2f
    sub r2,r2,#10
    add r7,r7,#120
    add r3,r3,#20
    b 1b
2:  str r3,[sp]
    ldrh r1,[r3]
    b 0x630848

@ Never dereference a missing or spacer jewel in the talisman list.
cost:
    push {r4,lr}
    cmp r1,#3
    movhs r0,#0
    pophs {r4,pc}
    bl 0xdb7b8
    cmp r0,#0
    ldrbne r0,[r0,#4]
    cmp r0,#3
    movhi r0,#0
    pop {r4,pc}
show_deco:
    cmp r0,#0
    beq 0x580f3c
    ldrb r8,[r0,#4]
    sub r1,r8,#1
    cmp r1,#2
    bhi 0x580f3c
    str r0,[sp,#0x54]
    b 0x580d10
free_slots:
    rsb r1,r5,#3
    cmp r0,r1
    movls r1,r0
    b 0x580a64
@ Discard out-of-range skill bytes from old/foreign charms, not their saves.
valid_tree:
    cmp r1,#LAST_TREE
    bxhi lr
    cmp r1,#206
    bxeq lr
    push {r4,lr}
    b 0xddb88
divider:
    cmp r0,#29
    b 0x631e90
saturate:
    cmp r8,#3
    movls r0,r8
    movhi r0,#0
    pop {r4,r5,r6,r7,r8,r9,fp,pc}
selected:
    add r6,r0,r6
    mov r1,r7
    b 0x72bb40
capacity:
    cmp r0,#3
    movhi r0,#3
    strb r0,[r4,#0x4ca]
    b 0x72bed8
.if (. - page) > 0xf8
.error "Exceeded constructor space"
.endif

site 0x0e03e4
    cmp r7,#30
@ Pass 1 sees all candidates. From pass 2 on, suppress standalone Guts
@ only when the preceding filtered pass actually accepted Unyielding.
site 0x0e066c
    b clear_conflict
site 0x0e0698
    bhs remember
site 0x0e03f0
    b conflict
site 0x630b1c
clear_conflict:
    mov r6,#0
    strb r6,[r8,#77]
    b 0xe0670
remember:
    sub r1,r3,#352
    cmp r1,#7
    strbeq fp,[r8,#77]
    b 0xe06b4
conflict:
    cmp r3,#192
    bne 1f
    ldrb r1,[r8,#77]
    cmp r1,#0
    bne 0xe041c
1:  cmn sl,#1
    b 0xe03f4
.if (. - clear_conflict) > 0x38
.error "Exceeded old page switch"
.endif
site 0x0e0780
    mov r2,#30
site 0x0e08bc
    movw r1,#0x3d8
site 0x0e0944
    nop
site 0x0e09e4
    cmp r4,#29
site 0x0e0e5c
    cmp r1,#29
site 0x5803b8
    mov r0,#1
site 0x580414
    cmpne r3,#30
site 0x630844
    b page
site 0x630a0c
    mov r0,#1
site 0x630a48
    ldr r0,[sp]
    add r0,r0,r9,lsl #1
    mov r10,r9
    ldrh r1,[r0]
site 0x630abc
    cmpne r3,#30
site 0x630b6c
    mov r0,#10
    udiv r1,r5,r0
    mls r1,r0,r1,r5
    mov r2,#5
    udiv r0,r1,r2
    mls r1,r0,r2,r1
site 0x631f30
    cmp r0,#30
site 0x631f38
    add r0,fp,r0,lsl #1
    mov r2,#0x3a0
    ldrh r0,[r0,r2]
    cmp r0,#0
    movne r1,#0
@ Use nonzero active ID as the flag; display separator before the first inactive row.
site 0x631e90
    ldrhlo r2,[r1,#2]
site 0x631fac
    cmp r0,#30
    bhs 0x632044
    add r1,fp,#0x3a0
    add r1,r1,r0,lsl #1
    ldrh r2,[r1]
    cmp r2,#0
    beq 0x631fd0
    b divider
site 0x631fe4
    ldr r0,[fp,#0x3a0]
site 0x63204c
    cmp r0,#(LAST_TREE-1)
site 0x632274
    cmp r0,#(LAST_TREE-1)

site 0x0ddb84
    b valid_tree
site 0x0db7a4
    b saturate
@ Examine all three physical slots even if an old loadout has gaps.
site 0x0db79c
    cmp r7,#3
site 0x5505e8
    bl cost
site 0x5505f4
    mov r5,r0
site 0x580638
    b preview_tree
site 0x580a60
    b free_slots
site 0x580cfc
    b show_deco
site 0x580dd8
    b item_ready
site 0x72bed4
    b capacity
site 0x72beec
    bl cost
    mov r10,r0
site 0x72bf08
    bl cost
    nop
site 0x72bf28
    bl cost
    nop
site 0x72bf34
    b occupied
site 0x72bb30
    bl cost
    cmp r0,#0
    beq 0x72bb68
    b selected

@ Dense secondary/tertiary rows never get an item ID. Keep the original
@ sequential socket reader and the original ID offsets in every old save.
site 0x0ddfe0
    movw r0,#COUNT
site 0x0ddff0
    movw r0,#COUNT
site 0x0ddffc
    movw r0,#COUNT
site 0x0de00c
    movw r0,#(2*COUNT)
site 0x194238
    movw r2,#(693+COUNT)
site 0x195258
    movwne r5,#(693+COUNT)

@ All recipes are public and physically in display order: no index cache
@ needed. One status byte per recipe, within [256,7884). Never change the
@ retail 288-bit save masks for appended entries.
site 0x6f2ea0
    b 0x6f2f08
@ Former recipe unlock loop. Preserve the original zone if the plugin is absent.
site 0x6f2ea4
adapt:
    push {r4,lr}
    mov r4,r0
    mov r0,r2
    pop {r4,pc}
adapt_melee:
    mov r0,r5
    mov r1,r6
    vmov r2,s0
    mov r3,sl
    bl adapt
    vmov s0,r0
    ldr r0,[r5]
    b 0x1781fc
@ Deathmatch owns 1786a0/a4. Carry the row through that call in saved d8,
@ then compare against the shot value returned by its critical-distance rule.
save_shot:
    vmov s16,r0
    b 0x1786a0
adapt_shot:
    mov r2,r0
    vmov r1,s16
    mov r0,sb
    mvn r3,#0
    bl adapt
    vmov s0,r0
    b 0x1786ac
.if (. - adapt) > 0x64
.error "Exceeded recipe unlock loop"
.endif
site 0x1781f8
    b adapt_melee
site 0x178690
    bne save_shot
site 0x1786a8
    b adapt_shot
site 0x6f2f0c
    cmp r4,#7552
    bhs 0x6f2fc0
    add r6,r8,#256
site 0x6f2f80
    add r5,r5,#1
    b 0x6f2fac
site 0x6fad84
    add r10,r4,#256
site 0x6fad98
    mov r1,fp
site 0x6fdc2c
    add r1,fp,r5
site 0x6fdd7c
    add r0,fp,r5
site 0x6fdd84
    add r2,r10,#256
