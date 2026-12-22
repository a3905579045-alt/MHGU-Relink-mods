.syntax unified
.arm
.arch armv7-a
.macro site address
.section .p\address,"ax"
.endm

@ Never claim the SDK-owned 16c0c0 collision hook.
site 0xec
    movw lr,#0xffff
    movt lr,#0x31f
    movw ip,#0x4ff0
    add r1,pc,r1
    str r0,[r1]
    b 0x118
site 0x134
.ifdef SERIES
    b 0x220                    @ healing needs neither weapon selection nor stats hooks
.else
    b 0x168
.endif

site 0x220
    bl 0x368
    cmp r0,#1
.ifdef SERIES
    beq 0x2d4                  @ enable HDM2 without registering hurt / attack hooks
.else
    beq 0x25c
.endif
    adr r1,missing
    mov r0,#3
    bl 0xd80
    b 0x2fc
missing:
    .asciz "[Bloodsuck] HDM2 unavailable"
    .org 0x25c-0x220
site 0x35c
    .word ready-0x2fc

@ Same public service as MHXR. Never replace another observer or report the hit again.
site 0x368
    push {r4,lr}
    bl 0xd70
    mov r4,r0
    ldr ip,=0x7cbdb4
    add ip,r4,ip
    adr r0,service
    mvn r1,#0
    blx ip
    bic r0,r0,#0x80000000
    ldr ip,=0x7aef68
    add ip,r4,ip
    blx ip
    cmp r0,#0
    beq reject
    ldr r1,[r0,#4]
    cmp r1,#0
    beq reject
    adr r2,service
1:  ldrb r3,[r1],#1
    ldrb ip,[r2],#1
    cmp r3,ip
    bne reject
    cmp r3,#0
    bne 1b
    ldr r1,[r0,#32]
    ldr r2,=0x324d4448
    cmp r1,r2
    bne reject
    ldr r1,[r0,#36]
    cmp r1,#0
    ldrne r1,[r1]
    cmp r1,#0
    beq reject
    adr r0,on_damage
    pop {r4,lr}
    bx r1
reject:
    mov r0,#0
    pop {r4,pc}

on_damage:
    ldrb r1,[r0,#24]           @ HunterDamage.local
    cmp r1,#1
    bxne lr
    ldr r1,[r0,#16]           @ accepted amount, not a second read of the damage queue
    cmp r1,#0
    bxeq lr
    push {r4,lr}
    sub sp,sp,#8
    mov r4,r1
    mov r0,sp
    bl 0x9a0                   @ existing quest, player, thread and active skill checks
    cmp r0,#0
    beq done
    ldr r2,[sp]
    cmp r4,#200                @ both tiers cap at 200 damage; bound before multiplication
    movlo r1,r4
    movhs r1,#200
    bl 0xbf8                   @ proc and missing-HP clamp
done:
    add sp,sp,#8
    pop {r4,pc}
.ltorg
service:
    .asciz "mhgu::HunterDamageV2"
ready:
    .asciz "[Bloodsuck] HDM2 ready; active skill IDs %d and %d"
    .org 0x5f4-0x368
