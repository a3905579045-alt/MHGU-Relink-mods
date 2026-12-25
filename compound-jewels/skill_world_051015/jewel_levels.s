.syntax unified
.arm
.arch armv7-a
.macro site address
.section .p\address,"ax"
.endm

@ Freeze innate scores before the three sockets are read. Byte 3 is padding
@ in each transient four-byte cache entry, never part of a saved item.
site 0xddf98
    b snapshot
site 0xde070
sort_part:
    ldr r0,[fp,#40]
    add r1,r0,#40
1:  mov r2,r0
2:  ldrsb r3,[r0,#2]
    ldrsb r4,[r2,#6]
    cmp r3,r4
    ldrheq r3,[r0]
    ldrheq r4,[r2,#4]
    cmpeq r4,r3
    ldrlt r3,[r0]
    ldrlt r4,[r2,#4]
    strlt r4,[r0]
    strlt r3,[r2,#4]
    add r2,r2,#4
    cmp r2,r1
    blo 2b
    add r0,r0,#4
    cmp r0,r1
    blo 1b
    b 0xde0f4
snapshot:
    ldr r0,[fp,#40]
    mov r6,#11
1:  ldrb r1,[r0,#2]
    strb r1,[r0,#3]
    add r0,r0,#4
    subs r6,r6,#1
    bne 1b
    mov r6,#10
    b 0xddf9c
present:
    ldrh r6,[r4,#2]
    add r3,sp,r6
    b display
.if (. - sort_part)>0x84
.error "snapshot overflow"
.endif

@ Reuse the two identical charm passes. The second needs a different return.
site 0xdfd54
    b charm_end
site 0xe01b8
    mov fp,#0
    b 0xdfca4
charm_end:
    bne 0xdfcac
    cmp fp,#0                 @ first pass uses fp=327
    beq 0xe026c
    b 0xdfd58

@ df824's later sort workspace is unused until e0364. Keep separate, per-call
@ jewel totals and capped display ranks; no global state between hunters.
init:
    add r0,sp,#0x400
    mov r1,#0x260
    bl 0x13efd7c
    mov r4,#0
    b 0xdfa24
part:
    mov ip,r1
    b tally
charm:
    mov ip,r2
tally:
    sub r3,ip,#144
    cmp r3,#80
    ldrsbhs r0,[r0,#2]
    bxhs lr
    ldrsb r3,[r0,#3]
    ldrsb r0,[r0,#2]
    subs r3,r0,r3
    movlt r0,#127             @ positive jewel wrapped a signed per-piece score
    uxtb r3,r3
    cmp r4,#2                 @ torso; on the extra charm pass r4 is a pointer
    mlaeq r3,r8,r3,r3
    add ip,sp,ip
    push {r1,lr}
    ldrb r1,[ip,#0x400]
    add r3,r3,r1
    strb r3,[ip,#0x400]
    pop {r1,pc}
secret:
    add r0,r0,#2
    add r1,r7,r4
    ldrh r1,[r1,#-9]
    cmp r1,#224
    bxhs lr
    add r1,sp,r1
    ldrb r2,[r1,#0x400]
    cmp r2,#0
    addne r2,r2,#2
    strbne r2,[r1,#0x400]
    bx lr
.if (. - charm_end)>0xac
.error "charm pass overflow"
.endif
site 0xdfa20
    b init
site 0xdfaa8
    bl part
site 0xdfccc
    bl charm

@ Both Secret Arts loops use the same skill-category functions. r5 still
@ addresses the total only on the ordinary-tree path, so use r7+r4 instead.
site 0xdffd8
    bl secret
site 0xdffe8
    b secret_end
site 0xdfd88
    mov r0,#1
    str r0,[sp,#0x65c]
    b 0xdff38
secret_end:
    bne 0xdff50
    ldr r0,[sp,#0x65c]
    cmp r0,#0
    beq 0xdffec
    b 0xdfe3c

@ With no compound jewel, execute the original signed point resolver.
@ With one, compare the innate rank with the separately accumulated levels.
@ Never write ranks over the raw scores until all five passes have finished.
resolve:
    cmp r0,#0
    bxeq lr
    ldrh r2,[r3,#6]
    cmp r2,#224
    bhs 0x2a5f6c
    push {r4,lr}
    add r4,sp,r2
    ldrb r4,[r4,#0x408]
    cmp r4,#0
    beq native
    sub r1,r1,r4
    cmp r2,#207
    cmpne r2,#216
    subeq r1,r1,#4             @ second innate threshold: 15 instead of 11
    cmp r1,#11
    movlt r1,r4
    blt ranked
    cmp r1,#16
    movlt r1,#2
    movge r1,#3
    cmp r1,r4
    movlt r1,r4
ranked:
    pop {r4,lr}
    b 0x2a5f6c
native:
    pop {r4,lr}
    b 0xddbf4
remember:
    push {r4,lr}
    ldrh r4,[r3,#6]
    add r4,sp,r4
    strb r1,[r4,#0x508]
    pop {r4,lr}
    cmp r2,#356
    b 0xddc50
.if (. - secret_end)>0xa8
.error "secret pass overflow"
.endif
site 0xddbf0
    b resolve
    cmp r1,#0
    ble 0xdddb8
    cmp r2,#207
    cmpne r2,#216
    ldrhne r2,[r0,#18]
    bne 0xdfed4
    cmp r1,#10
    blt 0xdddb8
    sub r1,r1,#4
    b 0xdfee0
site 0xddc4c
    b remember

@ Both the 105 Iceborne battle queries and their UI lookup now take ranks.
site 0x2a5f6c
    usat r1,#3,r1
    b 0xddc1c
@ The priority scan has pushed four registers. Leave native point totals alone.
display:
    cmp r6,#223
    ldrbls ip,[r3,#0x410]
    cmpls ip,#0
    ldrbne ip,[r3,#0x510]
    strbne ip,[r4,#11]
    b 0xdf91c
site 0xdf918
    b present
