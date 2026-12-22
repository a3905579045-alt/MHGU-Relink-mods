.syntax unified
.arm
.arch armv7-a
.macro site address
.section .p\address,"ax"
.endm

@ Keep the compound pack's 11-entry cache and GU's three socket reads.
@ Only accept positive levels (Torso Up uses a special entry).
site 0x0ddb88
    b positive
site 0x0ddcc8
    b accumulate

@ Unused constructor space after the three-page initializer's b 0xde61c.
site 0x0de524
positive:
    cmp r1,#0
    popeq {r4,pc}
    cmp r1,#203
    cmpne r2,#1
    poplt {r4,pc}
    cmp r2,#3
    movgt r2,#3
    ldr r4,[r0,#40]
    cmp r4,#0
    b 0xddb94
accumulate:
    add r1,r1,r2
    cmp r1,#3
    movgt r1,#3
    b 0xddccc

@ All five calculation passes use the actual GU effect ID at Lv1..3.
@ Short trees have empty trailing columns. Preserve ip (shared continuation).
resolve:
    cmp r0,#0
    moveq r1,#0
    cmp r1,#3
    movgt r1,#3
1:  cmp r1,#1
    blt 2f
    add r2,r0,r1,lsl #1
    ldrh r2,[r2,#14]
    cmp r2,#0
    subeq r1,r1,#1
    beq 1b
    mov r0,r2
    strb r1,[r3,#15]
    bx lr
2:  mov r0,#0
    strb r0,[r3,#15]
    bx lr

@ Loading a set must not reinsert a retired zero-slot decoration for free.
set_jewel:
    push {r4,lr}
    bl 0x194230
    cmp r0,#0
    ldrbne r1,[r0,#4]
    cmpne r1,#0
    moveq r0,#0
    pop {r4,pc}
.if (. - positive) > 0xbc
.error "Level resolver overlaps charm preview"
.endif

site 0x3c2d64
    bl set_jewel
site 0x3c2db0
    bl set_jewel
site 0x3c2e00
    bl set_jewel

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

@ GU's detail widget compacts seven descending rows, dropping zero IDs.
site 0x632308
    add r2,sp,#32
    mov r1,#7
1:  cmp r1,#3
    movhi r6,#0
    addls r0,r5,r1,lsl #1
    ldrhls r6,[r0,#14]
    strb r1,[r2]
    strh r6,[r2,#2]
    add r2,r2,#4
    subs r1,r1,#1
    bne 1b
    ldrh r6,[sp,#34]
    b 0x632378
