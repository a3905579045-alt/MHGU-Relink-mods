.syntax unified
.arm
.arch armv7-a
.macro site address
.section .p\address,"ax"
.endm

@ Retain the quest/weapon filters and GU's roll. Super permits roll silver first.
site 0x3885a0
    cmp r9,#2
    subeq r6,r6,#17
    movw r7,#3272
    cmp r6,r7
    movlo r7,#10
    movhs r7,#5
    add r8,r7,#1             @ inclusive range: base + rand16 % (base + 1)
site 0x3885ec
    mov r7,#5
    mov r9,#0
    b 0x3885b8               @ second roll uses the gold range

@ Include Fortress III and Spirit in the item lookup and both inventory passes.
site 0x194238
    movw r2,#(10151-2638)
site 0x195258
    movwne r5,#(3331-2638+10151-10044)

@ Only decorations may supply tree 206. Keep ignoring legacy charm/armor fields.
site 0xde52c
    b 0xe0c78
@ Spirit has its own active ID after the Ice aliases. Reject unknown IDs as before.
site 0xddfe4
    cmp r0,#108
    bhi 0xdddb8
    beq 0xe0dd4               @ return r2

@ GU's old effect sentinel 328 is now Fortress +1. Keep the zero checks.
site 0x631e6c
    nop
site 0x632458
    nop
site 0x632484
    nop

@ Share GU's Focus queries so we can double the integer gain *after* rounding.
@ Both spends and non-positive adjustments bypass the bonus.
site 0x2a3148
    blt apply
    mov r1,#152
    bl check
    movweq r1,#266
    bleq check
    moveq r1,#284
    bleq check
    movweq r1,#293
    bleq check
    bne 0x2a319c
    mov r1,#153
    bl check
    bne 0x2a3248
spirit:
    ldr r0,[r6]
    ldrb r0,[r0,#1236]
    cmp r0,#7
    bne apply
    mov r1,#592
    bl check
    lslne r5,r5,#1
    b apply
site 0x2a31b4
    b spirit
apply:
    add r0,r4,#10112
    ldr r1,[r0]
site 0x2a3108
    blt apply
site 0x2a322c
    ble apply
site 0x2a3234
check:
    push {r4,lr}
    mov r0,r4
    bl 0x2864c4
    cmp r0,#0
    pop {r4,pc}

@ Fortress and Bloodsuck use the existing 5/10/... resolver with a local
@ -5 offset. Ranks above two fall back to +2. Keep actual scores in gear.
site 0xddbf0
    cmp r0,#0
    cmpne r1,#0
    ble 0xdddb8
    ldrh r2,[r3,#6]
    cmp r2,#207
    cmpne r2,#216
    subeq r1,r1,#5
    cmpne r2,#224
    ldrhlo r2,[r0,#18]
    blo 0xdfed4
    b 0x2a5f6c

@ Cap rank in the ice resolver itself to recover the two words above.
site 0x2a5f7c
    mov r2,#205
    mul r1,r2,r1
    usat r1,#3,r1,asr #10
    b 0xddc1c

@ Append sheathing, continuous drain and fixed costs to the Ice priority
@ list. GU's existing Guard and Guard Up pairs are already present.
site 0xe0618
    .byte 121,167,42,207,78,207,79,207,0,0,0,0
site 0xdf95c
    b components

@ Expand only after the weapon and 30-skill filters. r1 holds effects
@ 320..351, r2 holds 128..159, r3 holds 160..191.
site 0xe08ec
    tst r1,#0x300
    orrne r2,r2,#(1<<26)       @ Runner (154)
    bne fortress
store:
    str r2,[r4,#0x3ec]
    b 0xe0b08

@ Fold GU's two-at-a-time count of the same 77 detail rows to fit both
@ rank-specific paths without changing the size of the skill list.
site 0xe0ddc
count_rows:
    ldr r1,[r0,#392]
    mov r0,#0
    cmp r1,#0
    bxeq lr
    add r1,r1,#6
1:  ldrh r2,[r1],#12
    cmp r2,#0
    bxeq lr
    add r0,r0,#1
    cmp r0,#77
    blo 1b
    bx lr
fortress:
    ldr r0,[r4,#0x3e4]
    orr r0,r0,#(1<<29)        @ Quick Sheathe (93)
    str r0,[r4,#0x3e4]
    tst r1,#0x200
    orrne r2,r2,#(1<<28)      @ Native checks +2 first; keep separately equipped IDs valid
    orrne r3,r3,#0x900        @ Guard +2 and Guard Up
    tsteq r3,#0x100
    orreq r3,r3,#0x200        @ Guard +1 unless +2 already present
    b store
components:
    cmp r3,#328               @ +1 must not erase Ice Constitution or Guard Up
    bne 2f
    cmp r6,#79
    cmpne r6,#86
    beq 0xdf990
2:  orr r8,r6,r8,lsl #8
    b 0xdf960
.if (. - count_rows)>0x78
.error "Fortress overlaps the active ID reader"
.endif

@ GU 1:1 and 1:22 are non-attacking draws. Share their identical setup,
@ retaining both bowgun clips. Draw attacks go through other dispatchers.
site 0x2cda20
    beq 0x2cda2c
site 0x2cda74
    b select_clip
site 0x2cdacc
select_clip:
    cmp r5,#2
    movweq r1,#5040
    b 0x2cdb28
draw_rate:
    ldr r1,[r6]                @ r6 = actor + 5060
    cmp r1,#0
    ldrne r1,[r1,#396]
    cmp r1,#0
    ldrne r1,[r1,#0x404]
    tst r1,#0x300
    beq 0x2cda78
    movw r1,#5296
    ldr r2,[r4,r1]
    cmp r2,#0x3f800000        @ never overwrite a pause or a custom rate
    movweq r2,#0x3333
    movteq r2,#0x3fb3         @ GU Quick Sheathe's 1.4, not a stacking bonus
    streq r2,[r4,r1]
    b 0x2cda78
.if (. - select_clip)>0x4c
.error "Draw rate overlaps the default clip"
.endif
site 0x2cdb28
    bl 0x281998
    b draw_rate
