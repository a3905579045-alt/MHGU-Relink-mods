@ Retired jewels still occupy their original sockets, but have no skill tree.
@ Check both tree bytes: Iceborne tree 256 has a zero low byte.
site 0x0de5ac
    ldrhne r1,[r0,#5]
@ Use the same guarded lookup as 3c2d34 for new inserts, swaps and both
@ sources of My Set jewels (inventory and another piece of equipment).
site 0x1450b0
    bl 0xde5a0
site 0x145228
    bl 0xde5a0
site 0x1467dc
    bl 0xde5a0
site 0x14686c
    bl 0xde5a0

@ Both stock passes must use the same set_jewel lookup (Z = no live tree).
site 0x195290
    mov r0,fp
    mov r1,r4
    bl 0xde5a0
    ldrbne r0,[r0,#4]
site 0x1952e8
    mov r0,fp
    mov r1,r4
    bl 0xde5a0
    ldrbne r0,[r0,#4]

@ Remove from the cell GU actually displayed and checked for space, not
@ a second index built from cursor coordinates. Leave swaps untouched.
site 0x7223ec
    ldr r1,[fp,#824]
site 0x72313c
    cmp r0,#0
    cmpne r5,#3             @ null record also sets carry
    bhs 0x7236dc
site 0x723150
    bl return_selected
    bne 0x7236dc

@ Remove all: walk three physical halfwords, not the nonzero count. Keep
@ GU's existing per-ID deposit, failure rollback and successful clear.
site 0x19a988
    movs r7,r0
    beq 0x19aa04
    mov fp,#10
    b next_socket
@ Reuse GU's redundant count checks. Only a nonzero ID matching the
@ displayed socket may reach the original room check and confirmation.
return_selected:
    add r3,r5,r5,lsl #1
    add r3,fp,r3,lsl #3
    ldr r3,[r3,#956]
    mov r4,#1
    cmp r1,#1
    cmpcs r3,r1
    bx lr
next_socket:
    ldrh r1,[r7,fp]
.if (. - return_selected)!=32
.error "Remove-all loop must resume at 19a9b8"
.endif
site 0x19a9ec
    add fp,fp,#2
    cmp fp,#16
    blo next_socket
    b 0x19aa04
