;The CPU asked which of coldkick's two MMU-off sequences it runs, for an exec older than 36, which calls a 68030 and a 68040 a 68020.
;*** CODE: include it at the end of a tool, as getvbr.i, never at the top.
;A sequence's own instructions decide, tried as reads with the illegal instruction and line-F vectors caught: the stub runs them where a trap is a reset loop.
;CACR's freeze bit, a 68030's alone, goes first, so a plain 68020 is never sent a coprocessor instruction; a 68020's 68851 has a TC and no TT registers.
    ifnd _LVOSupervisor
_LVOSupervisor equ -30
    endif
;a6 = ExecBase. d0 = KICKMMU_68030, KICKMMU_68040 or 0, every other register kept. Only where AttnFlags says 68020 or better: it reads VBR and CACR.
mmuprobe:
    movem.l d1/a0-a2/a5,-(sp)
    lea.l .ask(pc),a5
    jsr _LVOSupervisor(a6)
    movem.l (sp)+,d1/a0-a2/a5
    rts
.ask
    ori.w #$0700,sr
    machine 68020
    movec vbr,a0
    machine 68000
    move.l $10(a0),-(sp)
    move.l $2c(a0),-(sp)
    lea.l .caught(pc),a1
    move.l a1,$10(a0)
    move.l a1,$2c(a0)
    subq.l #4,sp
    movea.l sp,a1
    lea.l .try040(pc),a2
    machine 68020
    movec cacr,d0
    move.l d0,d1
    bset.l #9,d1
    movec d1,cacr
    movec cacr,d1
    movec d0,cacr
    machine 68000
    btst.l #9,d1
    beq.b .try040
    machine 68030
    pmove tc,(sp)
    pmove tt0,(sp)
    pmove tt1,(sp)
    machine 68000
    moveq.l #KICKMMU_68030,d0
    bra.b .known
.try040
    lea.l .neither(pc),a2
    machine 68040
    movec tc,d0
    movec itt0,d0
    movec itt1,d0
    movec dtt0,d0
    movec dtt1,d0
    machine 68000
    moveq.l #KICKMMU_68040,d0
    bra.b .known
.neither
    moveq.l #0,d0
.known
    addq.l #4,sp
    move.l (sp)+,$2c(a0)
    move.l (sp)+,$10(a0)
    rte
;A try trapped: back to the stack the tries began on, and on to the next.
.caught
    movea.l a1,sp
    jmp (a2)
