;Which of the kick stub's two MMU-off sequences this CPU runs without an exception, for an exec older than 36 that calls anything past a 68020 a 68020.
;*** CODE: include it at the end of a tool, as getvbr.i, never at the top.
    ifnd _LVOSupervisor
_LVOSupervisor equ -30
    endif
;a6 = ExecBase, kept. d0 = KICKMMU_68030, KICKMMU_68040 or 0; every other register kept.
mmuprobe:
    movem.l d1/a0-a2/a5,-(sp)
    lea.l .super(pc),a5
    jsr _LVOSupervisor(a6)
    movem.l (sp)+,d1/a0-a2/a5
    rts
.super
    ori.w #$0700,sr ;nothing else may run while the vectors and CACR are ours
    machine 68010
    movec vbr,a0
    machine 68000
    ;illegal instruction and line-F, the two a missing instruction raises here
    move.l 4*4(a0),-(sp)
    move.l 11*4(a0),-(sp)
    lea.l .trap(pc),a1
    move.l a1,4*4(a0)
    move.l a1,11*4(a0)
    subq.l #4,sp ;what pmove reads into
    movea.l sp,a1
    lea.l .later(pc),a2
    machine 68020
    movec caar,d1 ;only the 68020 and 68030 have CAAR, so a trap means a 68040 or 68060
    movec cacr,d1
    move.l d1,d0
    bset #9,d0 ;the 68030's data cache freeze, which a 68020 reads back as zero and which enables nothing
    movec d0,cacr
    movec cacr,d0
    movec d1,cacr
    machine 68000
    btst #9,d0
    beq.b .none
    lea.l .none(pc),a2
    machine 68030
    pmove tc,(sp) ;the 68030 sequence's registers, read rather than written
    pmove tt0,(sp)
    pmove tt1,(sp)
    machine 68000
    moveq.l #KICKMMU_68030,d0
    bra.b .done
.later
    lea.l .none(pc),a2
    machine 68040
    movec tc,d1 ;the 68040 sequence's registers but CACR, which every CPU here has, read rather than written
    movec itt0,d1
    movec itt1,d1
    movec dtt0,d1
    movec dtt1,d1
    machine 68000
    moveq.l #KICKMMU_68040,d0
    bra.b .done
.trap
    movea.l a1,sp ;frame formats differ between these CPUs, so the frame is dropped, never read
    jmp (a2)
.none
    moveq.l #0,d0
.done
    addq.l #4,sp
    move.l (sp)+,11*4(a0)
    move.l (sp)+,4*4(a0)
    rte
