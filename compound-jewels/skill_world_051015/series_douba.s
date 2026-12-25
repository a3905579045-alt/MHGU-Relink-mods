.syntax unified
.arm
.arch armv7-a
.fpu vfpv3
.macro site address
.section .p\address,"ax"
.endm

@ Keep the original timer hook and its local, alive, in-quest and skill checks.
@ Do not require a drawn weapon. GU already ticks twice in Demon Mode.
site 0x27c
    ldr r2,[r2]
    ldrb r2,[r2,#1236]
    cmp r2,#11
    beq dual_blades
    b 0x29c

@ Only the recovery hook calls this predicate, after matching the local hunter.
site 0x118
    b recovery

@ Relink can initialize the jewels before the SDK. Never mix stock and SDK entries.
site 0x35c
    bne stock

@ Queue the one-shot attack hook until all plugins have initialized. Chifu
@ adds flat attack first, even if the SDK never registers a stats handler.
site 0x528
    str r1,[r0,#-16]           @ pending at 0x3084, enabled at 0x3094
    b 0x538

@ A later plugin can now own the entry. Check both Relink NRO ranges,
@ or recheck the original GU prologue if the entry was left alone.
site 0xd40
    bne stock_attack
    ldr r3,[r1,#4]
    tst r3,#3
    bxne lr
    cmp r3,#0x03200000
    bxlo lr
    cmp r3,#0x03e00000
    blo 0xd78
    cmp r3,#0xf0100000
    bxlo lr
    cmp r3,#0xf8100000
    bxhs lr
    b 0xd78

.macro original offset, first, second
    ldr r2,=\offset
    add ip,r0,r2
    ldm ip,{r3,r5}
    ldr r6,=\first
    cmp r3,r6
    ldreq r6,=\second
    cmpeq r5,r6
    bne 0x548
.endm

site 0x13a0
dual_blades:
    ldr r1,[r4]
    mov r0,r4
    ldr r1,[r1,#0x4c4]
    blx r1
    cmp r0,#1
    bne 0x29c
    mov r0,#0x3f800000
    b 0x228
@ GU and Douba already skip drain at +2904 > 0.
recovery:
    movw r2,#0x2904
    add r2,r0,r2
    vldr s0,[r2]
    vcmp.f32 s0,#0.0
    vmrs APSR_nzcv,fpscr
    bgt 0x110
    movw r2,#0x13c4
    b 0x11c
stock:
    original 0x29cec4,0xe92d4ff0,0xe24dd004
    original 0x2f2ba0,0xe92d41f0,0xe1a04000
    original 0xe1fe4,0xe92d4bf0,0xe24dd018
    b 0x3fc
stock_attack:
    ldr r2,=0xe92d4bf0
    cmp r3,r2
    ldreq r3,[r1,#4]
    ldreq r2,=0xe24dd018
    cmpeq r3,r2
    beq 0xd78
    bx lr
