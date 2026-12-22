.syntax unified
.arm
.arch armv7-a
.macro site address
.section .p\address,"ax"
.endm

@ Position-independent replacement for the old extended-weapon probes.
@ Use the same always-installed SDK pair as Chifu, not optional damage numbers.
.ifdef SERIES
.equ guard,0x16df50
.equ sets,0x17a230
.equ select,0x1051b4
.equ lookup,0x100ff8
.equ clear,0x104b20
.equ first_call,0xebfff9e1
.equ last_branch,0xeafff9a1
.else
.equ guard,0x179ec0
.equ sets,0x1864f0
.equ select,0x10cedc
.equ lookup,0x108c04
.equ clear,0x10c72c
.equ first_call,0xebfff99a
.equ last_branch,0xeafff95a
.endif
site 0x0
start:
.if SITE == 0x550
    @ proof_weapon: preserve the native weapon and use the saved game base.
    mov r4,r0
    movw r0,#(0x2080-SITE-(.-start)-12)
    ldr r0,[pc,r0]
.elseif SITE == 0x78c
    mov r0,r1
.elseif SITE == 0x1578 || SITE == 0x1e84
    mov r0,r2
.elseif SITE != 0x814
    .error "Unexpected probe"
.endif
    ldr ip,=0xe51ff004
    ldr r2,=0x2f2ba0
    ldr r3,[r0,r2]!
    cmp r3,ip
    bne reject
    ldr r1,[r0,#4]
    ldr r2,=guard
    sub r1,r1,r2
    cmp r1,#0x3200000
    blo reject
    uxth r2,r1
    cmp r2,#0
    bne reject
    ldr r2,=(0x2f2ba0-0x148340)
    ldr r3,[r0,-r2]!
    cmp r3,ip
    bne reject
    ldr r2,=sets
    add r2,r1,r2
    cmp r2,r1
    blo reject
    cmp r2,pc
    bhs reject
    ldr r3,[r0,#4]
    cmp r3,r2
    bne reject
    adr r3,checks
1:  ldr r2,[r3],#4
    cmp r2,#0
    beq accept
    ldr ip,[r3],#4
    ldr r2,[r1,r2]
    cmp r2,ip
    beq 1b
reject:
.if SITE == 0x550
    b start+(0x248-SITE)
.elseif SITE == 0x78c
    b start+(0x8d0-SITE)
.elseif SITE == 0x814
    @ Keep the original ambiguous-weapon flag when the SDK does not match.
    movw r2,#(0xfa1c-SITE-(.-start)-12)
    add r2,pc,r2
    mov r3,#1
    strb r3,[r2]
    b start+(0x990-SITE)
.elseif SITE == 0x1578
    b start+(0x16f8-SITE)
.else
    b start+(0x2000-SITE)
.endif
accept:
.if SITE == 0x550
    ldr r2,=select
    add r2,r1,r2
    mov r0,r4
    b start+(0x394-SITE)
.elseif SITE == 0x78c
    ldr r2,=select
    add r1,r1,r2
    b start+(0x8ac-SITE)
.elseif SITE == 0x814
    ldr r2,=select
    add r3,r1,r2
    b start+(0x974-SITE)
.else
    @ Wolf adds 0xe7e90 and the matching select delta (series_wolf.s for Series Z).
    ldr r2,=(lookup-0xe7e90)
    add r0,r1,r2
    .if SITE == 0x1578
        b start+(0x16cc-SITE)
    .else
        b start+(0x1fd8-SITE)
    .endif
.endif
.ltorg
checks:
    .word guard,0xe92d4ff0, guard+4,0xe28db01c
    .word sets,0xe92d4df0, sets+4,0xe28db018
    .word select,0xe92d4850, select+4,0xe28db008
    .word select+12,first_call, select+96,last_branch, clear,0xe5840008
.if SITE == 0x1578 || SITE == 0x1e84
    .word lookup,0xe92d4c10, lookup+4,0xe28db008
.endif
    .word 0
