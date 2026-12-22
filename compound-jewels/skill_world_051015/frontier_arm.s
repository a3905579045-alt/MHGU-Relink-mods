.syntax unified
.arm
.arch armv7-a
@ A section is a replacement at a fixed MHGU 1.4.0 text offset, not a new allocation.
.macro site address
.section .p\address,"ax"
.endm

@ Replace the three unrolled jewel reads in the per-piece skill builder. fp = gear.
@ GU reserves 11 trees (5 on the armor, at most 2 for each of three sockets).
site 0x0ddf98
    mov r7, #10
    movw r8, #3331
    movw r10, #2638
    ldr r9, [pc, #0x198]         @ original GOT-relative operand at 0xde144
    ldr r9, [pc, r9]
slot:
    ldrh r4, [fp, r7]
    cmp r4, #0
    beq next
    ldr r0, [r9]
    mov r1, r4
    bl 0x194230
    cmp r0, #0
    beq next
    mov r5, r0
    bl pair
    cmp r4, r8
    blo next
    sub r6, r4, r8
    movw r0, #EXTRA
    cmp r6, r0
    bhs next
    sub r1, r4, r10
    movw r0, #COUNT
    add r1, r1, r0
    bl extra_pair
    movw r0, #THIRD
    cmp r6, r0
    bhs next
    sub r1, r4, r10
    movw r0, #(COUNT+EXTRA)
    add r1, r1, r0
    bl extra_pair
next:
    add r7, r7, #2
    cmp r7, #16
    blo slot
    b 0xde070
extra_pair:
    ldr r0, [r9]
    ldr r0, [r0, #44]
    push {r4,lr}
    bl 0x191bd4                  @ bounds-checked, internal rows only
    pop {r4,lr}
    cmp r0, #0
    bxeq lr
    mov r5, r0
pair:
    ldrb r1, [r5, #5]
    ldrsb r2, [r5, #7]
    mov r0, fp
    push {r4,lr}
    bl 0xddb84
    pop {r4,lr}
    ldrb r1, [r5, #6]
    ldrsb r2, [r5, #8]
    mov r0, fp
    b 0xddb84

site 0x194238
    movw r2, #(3331-2638+COUNT)
site 0x195258
    movwne r5, #(3331-2638+COUNT)

@ Only the decoration menu uses these sites. Within the same 7680-byte scratch
@ area keep aligned u16 recipe indices at +204 and separate u8 flags at +5376.
@ The four instructions after the existing refresh branch are unreachable.
site 0x6f2e30
    add r7, r8, r4, lsl #1
    add r6, r8, #0x1500
    strh r5, [r7, #204]
    b 0x6f2f18
site 0x6f2f0c
    cmp r4, #2496
    bhs 0x6f2fc0
    b 0x6f2e30
site 0x6f2f74
    strb r2, [r6, r4]
site 0x6fad80
    add r6, r4, fp, lsl #1
    add r10, r4, #0x1500
    add r10, r10, fp
    ldrb r2, [r10]
site 0x6fadbc
    mov r1, #0
site 0x6fdc00
    lsl r7, r6, #4
    nop
site 0x6fdd74
    add r1, r8, #0x2800
    str r0, [r1, #0xe4]
    ldrh r0, [r9, #204]
    strh r0, [r1, #0xd8]
    add r2, r10, #0x1500
    add r0, fp, r5
    ldrb r0, [r2, r0]
    strh r0, [r1, #0xd4]
site 0x6fdda4
    add r7, r7, #2
