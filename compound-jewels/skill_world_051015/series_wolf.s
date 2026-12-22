.syntax unified
.arm
.arch armv7-a
.macro site address
.section .p\address,"ax"
.endm

@ Both Wolf paths add 0xec000 next. Preserve their original flags and branches.
.equ low, (0x1051b4-0x100ff8+0xe7e90-0xec000)
site 0x16d8
    add r0,r0,#low
site 0x1fe4
    add r0,r0,#low
