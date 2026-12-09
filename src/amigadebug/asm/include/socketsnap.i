;The socket ROM as the hardware holds it, for a 68030 whose map may show something else at its addresses: a mapped kick shows its image there.
;*** CODE: include it at the end of a tool, as mmuprobe.i, never at the top.
    ifnd _LVOSupervisor
_LVOSupervisor equ -30
    endif
;a0 = SOCKETSNAP_SIZE bytes, a6 = ExecBase, a 68020 or later: the ROM's top 32 bytes, then the first $400 of the ROM its size at $FFFFEC puts below 16 MB. Every register kept.
;At level 7 with both caches clear and off, and translation off for the copy where TC had it on; a CPU without a 68030's registers traps at the first and is read as it is.
socketsnap:
    movem.l d0-d1/a0-a2/a5,-(sp)
    lea .super(pc),a5
    jsr _LVOSupervisor(a6)
    movem.l (sp)+,d0-d1/a0-a2/a5
    rts
.super
    ori.w #$0700,sr
    machine 68030
    movec vbr,a1
    move.l 4*4(a1),-(sp)
    move.l 11*4(a1),-(sp)
    lea .trap(pc),a5
    move.l a5,4*4(a1)
    move.l a5,11*4(a1)
    movec cacr,d1
    move.l d1,-(sp)
    move.l #$0808,d1
    movec d1,cacr
    movea.l sp,a5
    subq.l #8,sp
    pmove tc,(sp)
    clr.l 4(sp)
    tst.l (sp)
    bpl.b .untranslated
    pmove 4(sp),tc
.untranslated
    bsr.b socketcopy
    tst.l (sp)
    bpl.b .kept
    pmove (sp),tc
.kept
    addq.l #8,sp
.cacr
    move.l (sp)+,d1
    ori.w #$0808,d1
    movec d1,cacr
    machine 68000
    move.l (sp)+,11*4(a1)
    move.l (sp)+,4*4(a1)
    rte
;Frame formats differ between these CPUs, so the frame is dropped, never read.
.trap
    movea.l a5,sp
    bsr.b socketcopy
    bra.b .cacr
;a0 = the buffer: the copy as the CPU reads those addresses now, for a CPU with no map to turn off. d0 and a2 trashed.
socketcopy:
    lea $FFFFE0,a2
    moveq #7,d0
.top
    move.l (a2)+,(a0)+
    dbra d0,.top
    move.l #$1000000,d0
    sub.l $FFFFEC,d0
    movea.l d0,a2
    move.w #$FF,d0
.head
    move.l (a2)+,(a0)+
    dbra d0,.head
    rts
