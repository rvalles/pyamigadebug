;The 68010+ vector base, which setvbr, some bootblocks and some ROM modules move, for every tool that reads or writes a vector.
;*** CODE: include it at the end of a tool, as arosdetect.i, never at the top.
    ifnd AttnFlags
AttnFlags equ 296
    endif
    ifnd _LVOSupervisor
_LVOSupervisor equ -30
    endif
;a6 = ExecBase, kept. d0 = VBR, 0 on a 68000.
getvbr:
    moveq.l #0,d0
    btst.b #0,AttnFlags+1(a6)
    beq.b .rts
    move.l a5,-(sp)
    lea.l .read(pc),a5
    jsr _LVOSupervisor(a6)
    movea.l (sp)+,a5
.rts
    rts
.read
    machine 68010
    movec vbr,d0
    machine 68000
    rte
