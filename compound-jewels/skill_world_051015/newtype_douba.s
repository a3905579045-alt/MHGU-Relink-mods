.syntax unified
.arm
.arch armv7-a
.macro site address
.section .p\address,"ax"
.endm

@ Main+29cec4 must already chain to the SDK's hit-stop handler.
.ifdef F1439
.equ stop,  0x194364
.equ guard, 0x183e40
.equ lowmask, 1023
.else
.ifdef SERIES
.equ stop,  0x17dd54
.equ guard, 0x16df50
.equ lowmask, 255
.else
.equ stop,  0x18a11c
.equ guard, 0x179ec0
.endif
.endif
site 0x374
    movw r6,#:lower16:stop
    movt r6,#:upper16:(0x3200000+stop)
site 0x3a0
    movw r6,#:lower16:stop
.ifdef F1439
    cmp ip,r6
    bne 0x3ec
    movw r6,#0x4ff0
    ldr ip,[r3]
    movt r6,#0xe92d
    cmp ip,r6
    bne 0x3ec
    movw r6,#0xb01c
.endif

@ The SDK installs its stats hook only on demand. Validate the current
@ GU/Bloodsuck entry at 0x560. Series defers chaining until the first update.
site 0x3d4
    movw ip,#0x2ba0
    movt ip,#0x2f
    add ip,r0,ip
    ldr r6,[ip]
    cmp r6,r2
    beq 0x560
site 0x3ec
    sub r2,r4,#0xf90
    b 0x548

@ Both handlers must belong to the same SDK before installing any hook.
site 0x5d4
    ldr r3,[ip,#4]
.ifdef SERIES
    sub r5,r5,#((stop-guard)&~lowmask)
    sub r5,r5,#((stop-guard)&lowmask)
.else
    sub r5,r5,#0x10000
    sub r5,r5,#(stop-guard-0x10000)
.endif
    cmp r3,r5
    bne 0x3ec
    b 0x3fc
