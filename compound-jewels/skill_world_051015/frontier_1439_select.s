.syntax unified
.arm
.arch armv7-a
.macro site address
.section .p\address,"ax"
.endm

@ The callers have 12 bytes. Read the registered controller at +44;
@ the optional override at +52 is absent for tonfas and magnet spikes.
site 0x0
    push {r4,lr}
    sub sp,sp,#80
    mov r4,r0
    mov r0,sp
.ifdef PROOF
    blx r2
.else
    blx r1
.endif
    ldrb r0,[sp,#76]
    cmp r0,#2
    ldrne r0,[sp,#44]
    cmpne r0,#0
    beq done
    ldrh r1,[sp,#4]
    cmp r1,#0
    beq done
    strh r1,[r4,#4]
    str r0,[r4,#8]
done:
    add sp,sp,#80
    pop {r4,pc}
