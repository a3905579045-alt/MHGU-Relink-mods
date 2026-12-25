.syntax unified
.arm
.arch armv7-a
.fpu vfpv3
.macro site address
.section .p\address,"ax"
.endm

@ Series only installs its SDK attack handler on demand. Always chain
@ main+e1fe4 and validate its native prologue or an existing Forge jump.
@ Keep sl intact for the SDK weapon and guard paths.
site 0x4c8
    add r5,r0,r2
site 0x4d8
    mov r1,r7
site 0x4f8
    add r1,r0,#0x14
site 0x510
    cmp r0,r4

@ em107 wraps the call to GU's sharpness handler, not the handler itself.
@ Do not replace its damage adjustments. Recognize only its forwarded call.
site 0x728
    bne wrapped
site 0x1dc
    bne caller

@ Chifu: per guard for stacks 1..5 and 6..10, indexed by GU/SDK weapon.
site 0x3304
    .word 30,15, 40,20, 0,0, 40,20, 0,0, 0,0, 0,0, 20,10
    .word 30,15, 40,20, 0,0, 0,0, 0,0, 0,0, 40,20, 0,0, 30,15, 40,20

@ Consumption: +100 raw without overflowing the signed attack field.
site 0x2460
    movw r2,#32667
site 0x246c
    add r0,r2,#100
site 0x3301
    .byte 3                    @ Tonfa

@ Keep the original local shooter, stock and debit checks. GU uses 12
@ coatings (0..10 = items 208..218; 11 = Alchemy), 12 is no coating.
site 0x27d4
    cmp r7,#11
site 0x28f0
    cmp r7,#11
    add r9,r7,#208
    moveq r9,#254
site 0x2734
    bhi other_coating

site 0x2d50
wrapped:
    ldr r2,=0x178428
    add r2,r4,r2
    ldr r3,[r2]
    ldr ip,=0xe51ff004
    cmp r3,ip
    bne 0x994
    ldr r3,[r2,#8]
    ldr ip,=0xe1a06008
    cmp r3,ip
    bne 0x994
    tst r1,#3
    bne 0x994
    cmp r1,#0x03200000
    blo 0x994
    cmp r1,#0x03e00000
    blo check
    cmp r1,#0xf0100000
    blo 0x994
    cmp r1,#0xf8100000
    bhs 0x994
check:
    ldr r2,[r1]
    ldr ip,=0xe24dd008
    cmp r2,ip
    ldreq r2,[r1,#0x1c]
    ldreq ip,=0xe6bf1076
    cmpeq r2,ip
    ldreq r2,[r1,#0x30]
    ldreq ip,=0xe58d0060
    cmpeq r2,ip
    ldreq r2,[r1,#0x4c]
    ldreq ip,=0xe12fff3c
    cmpeq r2,ip
    beq 0x72c
    b 0x994
caller:
    @ r3 = main+178430. Accept the return from em107's blx ip only.
    ldr ip,[r3,#-8]
    ldr r3,[r3,#-4]
    ldr r0,=0xe51ff004
    cmp ip,r0
    mov r0,#0
    addeq r3,r3,#0x50
    cmpeq r1,r3
    beq 0x1e0
    b 0x240

other_coating:
    cmp ip,#11
    bhi 0x2750                 @ ordinary shot, original GU dispatch
    mov r7,ip                  @ strip the paid-extra marker before indexing
    vldr s22,normal
    cmp r7,#4
    beq close_range
    @ Rejoin GU's switch after its 1.0 default. Do not overwrite elemental,
    @ status, paint, exhaust, blast or alchemy handling with Power coating.
    ldr ip,join_delta
join:
    ldr ip,[pc,ip]
    add pc,ip,#(0x11b7d1c-0x11b7c24)
join_delta: .word 0x40e4-(join-wrapped+0x2d50+8)
close_range:
    @ GU overrides s22 only for enhanced Close-range. Mirror its three
    @ native tiers (1.0/1.5/1.65) with the same +0.2 as Power coatings.
    movw r0,#5060
    mov r6,r5
    ldr r0,[r6,r0]!
    add r0,r0,#4
    mov r1,#4
    ldr ip,main_delta
main:
    ldr ip,[pc,ip]
    ldr r2,=0xe1a74
    add ip,ip,r2
    blx ip
    ldrb r0,[r0,#4]
    tst r0,#2
    beq 0x2748
    tst r0,#4
    vldreq s22,enhanced
    vldrne s22,strong
    b 0x2748
main_delta: .word 0x40a8-(main-wrapped+0x2d50+8)
normal:     .float 1.2
enhanced:   .float 1.7
strong:     .float 1.85
.ltorg
