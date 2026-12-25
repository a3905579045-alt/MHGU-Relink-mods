.syntax unified
.arm
.arch armv7-a
.macro site address
.section .p\address,"ax"
.endm

@ Both Wolf paths add 0xec000 next. Preserve their original flags and branches.
.ifdef F1439
.equ high,0xea000
.equ low,(0x10ef84-0x10cacc+0xe7e90-high)
.else
.equ low, (0x1051b4-0x100ff8+0xe7e90-0xec000)
.endif
site 0x16d8
    add r0,r0,#low
.ifdef F1439
    add r2,pc,r2
    str r1,[r2]
    adds r1,r0,#high
.endif
site 0x1fe4
    add r0,r0,#low
.ifdef F1439
    add r2,pc,r2
    add r0,r0,#high
.endif
