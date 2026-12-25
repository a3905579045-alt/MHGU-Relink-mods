.syntax unified
.arm
.arch armv8-a
.fpu neon-fp-armv8
.macro site address
.section .p\address,"ax"
.endm

@ RM has no s0 return accessor. Keep the GU thresholds and apply the local
@ flag after native rounding. Bit 31 is discarded by the original n*60.
site 0x11b76c4
    mov fp,r5
    adr r5,skills
1:  ldrh r1,[r5],#2
    mov r0,r4
    bl 0x2864c4
    cmp r0,#0
    bne quick
    ldrh r1,[r5]
    cmp r1,#0
    bne 1b
    mov r0,r4
    mov r1,#153
    bl 0x2864c4
    cmp r0,#1
    bne adjust
    vldr s18,slow
    b scale
quick:
    vldr s18,fast
scale:
    vmul.f32 s0,s16,s18
    vcvtp.s32.f32 s0,s0
    vcvt.f32.s32 s16,s0
adjust:
    tst fp,#0x80000000
    vmov.f32 s0,s16
    vldrne s2,multiplier
    vmulne.f32 s0,s0,s2
    vpop {d8,d9}
    pop {r4,r5,fp,pc}
skills: .hword 152,266,284,293,0,0
slow: .float 1.2
fast: .float 0.8
multiplier: .float 0.85

@ The guest call has three outgoing stack words and two bytes of padding
@ before the halfword at sp+14. Strip the extra-payment bit before GU's switch.
site 0x11b7b40
    add ip,sp,#0x74
    ldm ip,{r0,r6,r8}
    stm sp,{r0,r6,r8}
    strh r7,[sp,#12]
    bic r7,r7,#0x100
    mov r0,r5

@ Only the physical operand. Keep GU's exact 64-bit attribute cases.
site 0x11b8398
    ldrh ip,[sp,#12]
    sub ip,ip,#0x100
    cmp ip,#11
    vldrls s0,extra
    vaddls.f32 s22,s22,s0
    vmul.f32 s16,s22,s16
    ldrd r0,r1,[r7]
    ldr r6,[sp,#0x70]
    cmp r1,#0
    bne 0x11b8440
    cmp r0,#1
    cmpne r0,#2
    cmpne r0,#4
    cmpne r0,#0x800000
    cmpne r0,#0x2000
    beq 0x11b83f8
    cmp r0,#0x20000
    beq 0x11b8808
    b 0x11b8440
extra: .float 0.2
