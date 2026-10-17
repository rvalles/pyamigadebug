;The VBR restorer appended to the ROM-Wack NMI stub on a 68010+ under exec 38 and below, whose debugger entry zeroes VBR and leaves by one rte with no hook; the stub's jmp lands on arm first.
;arm: with VBR moved, records it, snapshots vectors 2 to 63 at 0 and points the level-3 vector at 0 at restore. That slot is fetched only while VBR is 0, so restore runs at the first level-3 interrupt after the stay.
;restore: puts the level-3 vector at 0 back, carries what the stay changed at 0 into the held table as vbrhold.i does, 9 and 47 always, then VBR, and goes on to the held table's level-3 handler.
;Both keep every register: arm hands the debugger the interrupted code's, restore hands the level-3 handler its own.
arm:
    subq.l #4,sp
    movem.l d0-d1/a0-a1,-(sp)
    move.l entry(pc),16(sp)
    machine 68010
    movec vbr,d0
    machine 68000
    tst.l d0
    beq.b .go
    lea.l restore(pc),a0
;Armed already, by a stay whose interrupt has not come: a snapshot now would record restore as the original.
    cmpa.l $6c.w,a0
    beq.b .go
    lea.l held(pc),a1
    move.l d0,(a1)+
    move.l a0,d0
    lea.l 8.w,a0
    moveq.l #62-1,d1
.snap
    move.l (a0)+,(a1)+
    dbra d1,.snap
    move.l d0,$6c.w
.go
    movem.l (sp)+,d0-d1/a0-a1
    rts
restore:
    subq.l #4,sp
    movem.l d0-d1/a0-a2,-(sp)
    lea.l held(pc),a0
    move.l (a0)+,d0
    move.l (27-2)*4(a0),$6c.w
    movea.l d0,a1
    addq.l #8,a1
    lea.l 8.w,a2
    moveq.l #62-1,d1
.carry
    cmpm.l (a0)+,(a2)+
    beq.b .same
    move.l -4(a2),(a1)
.same
    addq.l #4,a1
    dbra d1,.carry
    movea.l d0,a1
    move.l $24.w,$24(a1)
    move.l $bc.w,$bc(a1)
    machine 68010
    movec d0,vbr
    machine 68000
    move.l $6c(a1),20(sp)
    movem.l (sp)+,d0-d1/a0-a2
    rts
;The debugger's entry, patched at install.
entry:
    dc.l 0
held:
    dc.l 0
;The snapshot follows in the allocation, not in this image.
