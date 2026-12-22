.syntax unified
.arm
.arch armv7-a
.macro site address
.section .p\address,"ax"
.endm

@ Compress the original unrolled search; keep Z30's validation at ddb84,
@ eleven 4-byte entries, signed score bytes, and stop on the first free entry.
site 0x0ddb88
piece:
    cmp r1,#0
    ldrne r4,[r0,#40]
    cmpne r4,#0
    popeq {r4,pc}
    mov ip,#11
1:  ldrh r3,[r4]
    cmp r3,r1
    ldrbeq r3,[r4,#2]
    addeq r2,r2,r3
    beq 2f
    cmp r3,#0
    beq 2f
    add r4,r4,#4
    subs ip,ip,#1
    bne 1b
    pop {r4,pc}
2:  strh r1,[r4]
    strb r2,[r4,#2]
    pop {r4,pc}
.if (. - piece) > 0x78
.error "piece"
.endif

@ Both hook targets are no-ops if the plugin is missing.
site 0x0ddc00
cuffs:
    push {r4,lr}
    mov r4,r0
    pop {r4,pc}
site 0x0ddc10
loaded:
    push {r4,lr}
    mov r4,r0
    pop {r4,pc}

@ After all seven components, before the first tier lookup. Preserve the
@ PC-relative offset loaded at dfba0 and rebuild the displaced stack pointer.
site 0x0ddc20
merge:
    push {r0,r1}
    mov r0,r9
    bl cuffs
    pop {r0,r1}
    add lr,sp,#0x800
    b 0xdfba8

@ Wrap only the retail dispatcher (immediately AFTER the SDK's trampoline).
@ Keep GU's return value. The plugin latches the slot; no FS activity here.
observe:
    push {r4,r5,r6,lr}
    mov r4,r0
    ldr r5,[r0,#56]
    ldr r6,[r0,#60]
    mov r1,r5
    bl 0x3e6440
    push {r0,r1}
    mov r0,r4
    mov r1,r5
    mov r2,r6
    bl loaded
    pop {r0,r1}
    pop {r4,r5,r6,pc}

@ R4 is the actual item ID in both menu passes and all three socket reads.
@ Leave workshop, stock, removal, and the legacy loadout IDs intact.
ordinary:
    movw r1,#6098
    sub r2,r4,r1
    movw r1,#3318
    cmp r2,r1
    blo 1f
    movw r1,#9588
    sub r2,r4,r1
    cmp r2,#456
    blo 1f
    cmp r4,#0
    bx lr
1:  movs r0,#0
    bx lr
visible:
    push {r4,lr}
    bl ordinary
    pop {r4,lr}
    bxeq lr
    b 0x54fed0
.if (. - merge) > 0xa0
.error "exceeded piece lookup"
.endif

@ The SDK owns 718084. Intercept only this caller and keep its SDK path intact.
site 0x0ddcc0
gear_input:
    push {r4,lr}
    mov r4,r0
    bl 0x718084
    pop {r4,pc}
site 0x714254
    bl gear_input

site 0x0dfba4
    b merge
site 0x3e643c
    b observe
site 0x195284
    bl visible
site 0x1952dc
    bl visible
site 0x0ddfb0
    bl ordinary
