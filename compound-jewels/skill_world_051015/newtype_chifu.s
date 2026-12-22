.syntax unified
.arm
.arch armv7-a
.macro site address
.section .p\address,"ax"
.endm

@ Change only Chifu's version-specific SDK references, not its guard tests.
@ Use the equipment-set entry instead of the hit-stop entry shared with Douba.
.ifdef SERIES
.equ probe,  0x16df50
.equ sets,   0x17a230
.equ attack, 0x17b934
.equ lookup, 0x0fdcf8
.equ select, 0x1051b4
.equ settle, 0x16e444
.equ second, 0x16e540
.equ clear,  0x104b20
.equ call_lo,0xf9e1
.equ tail_lo,0xf9a1
.else
.equ probe,  0x179ec0
.equ sets,   0x1864f0
.equ attack, 0x187bf4
.equ lookup, 0x10548c
.equ select, 0x10cedc
.equ settle, 0x17a3b4
.equ second, 0x17a4e0
.equ clear,  0x10c72c
.equ call_lo,0xf99a
.equ tail_lo,0xf95a
.endif

site 0x40c
    movw r3,#0x8340
    movt r3,#0x14
site 0x46c
    movw r2,#:lower16:probe
    movt r2,#:upper16:(0x3200000+probe)
site 0x484
.ifdef SERIES
    sub r2,r1,r2
.else
    sub r2,r1,#(probe-0x178000)
.endif
site 0x48c
.ifdef SERIES
    add r2,r2,#0x3200000
.else
    sub r2,r2,#0x178000
.endif
site 0x498
    movw r7,#(sets-probe)
site 0x4b4
    movw r3,#:lower16:attack
    movt r3,#:upper16:attack
site 0x5ac
    movw r0,#:lower16:select
site 0x5cc
    movw r1,#:lower16:(select+12)
    movw r2,#call_lo
site 0x5e8
    movw r1,#:lower16:(select+96)
    movw r2,#tail_lo
site 0x604
    movw r1,#:lower16:clear
site 0x67c
    movw r7,#(attack-probe)
site 0x69c
    movw r3,#:lower16:(lookup-probe)
site 0x6a4
    movt r3,#:upper16:(lookup-probe)
site 0xb9c
    movw r0,#:lower16:settle
    movt r0,#:upper16:settle
@ Both settlement paths use r4 for the actor. Replay exactly the displaced
@ instructions: the SDK now keeps the clear flag in r8, not r1 / [sp+4].
site 0xb5c
.ifdef SERIES
    movt r0,#0xe5c8
.else
    movt r0,#0xe5c1
.endif
site 0xb88
.ifdef SERIES
    str r0,[sp,#0xb0]
    movw r0,#0x1004
    movt r0,#0xe1a0
.else
    str r0,[sp,#0xb4]
    movw r0,#0x1004
    movt r0,#0xe59d
.endif
site 0xb98
.ifdef SERIES
    str r0,[sp,#0xb4]
.else
    str r0,[sp,#0xb0]
.endif
site 0xbb8
    add r0,r0,#(second-settle)
@ Both return addresses are relative to the first hook, even for the second path.
site 0xf00
    add r0,r2,#(second-settle+8)
site 0x1d04
.ifdef SERIES
    strb r0,[r8]
.else
    strb r0,[r1]
.endif
site 0x1d24
.ifdef SERIES
    mov r0,#0
    mov r1,r4
.else
    ldr r1,[sp,#4]
    mov r0,#0
.endif
