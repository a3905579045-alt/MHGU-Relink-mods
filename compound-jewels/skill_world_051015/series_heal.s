.syntax unified
.arm
.arch armv7-a
.macro site address
.section .p\address,"ax"
.endm

site 0xc64
    b 0xcb0                    @ skip all attack accumulation, including at full HP
