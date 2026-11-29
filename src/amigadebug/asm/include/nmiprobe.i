;The level-7 probe every NMI entry of ours runs on a 68020 or later. Measured on a TF534's 68030: a request moving between two levels whose numbers OR to 7 is taken as an NMI, the IPL lines passing through 000 on the way.
;A real one is still asserted microseconds on and such an edge is not: at mask 6 nothing but a level-7 request gets in, and one still held enters again at once, since lowering the mask under it is itself an NMI.
;That nested entry marks the pass and returns at mask 7, or its own rte would lower the mask under the request and enter once more.
;One pass is not proof, since a second edge landing in it reads as held. MEASURED under AROS's serial.device at 115200, where the level-5 handler's INTREQ clear is an edge and bytes arrive back to back: one pass entered after 1391 edges, four dropped 9771.
;A held request marks every pass. One transient marks two at most, an NMI taken and one latched behind it.
;\1 is the state byte (the passes left while probing, bit 7 set by a nested entry), a spare byte and the long counting the edges dropped; \2 is how many bytes the caller pushed above the frame.
;Falls through for a held request with a0 saved on the stack; an edge that is gone is counted and returned from.
NMIPROBE_PASSES equ 4
nmiprobe macro
    move.l a0,-(sp)
    lea.l \1(pc),a0
    tst.b (a0)
    beq.b .first\@
    bset.b #7,(a0)
    ori.w #$0700,4+\2(sp)
    bra.b .leave\@
.gone\@
    sf (a0)
    addq.l #1,2(a0)
.leave\@
    movea.l (sp)+,a0
    ifne \2
    addq.l #\2,sp
    endc
    rte
.first\@
    move.b #NMIPROBE_PASSES,(a0)
.pass\@
    move.w #$2600,sr
    nop
    nop
    nop
    nop
    move.w #$2700,sr
    bclr.b #7,(a0)
    beq.b .gone\@
    subq.b #1,(a0)
    bne.b .pass\@
    endm
