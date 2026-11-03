;The VBR restorer a waited run arms on a 68010+ below exec 47, where its exit hook's TRAP #15 enters ROM-Wack, whose entry zeroes VBR and whose resume is one rte.
;The host's resume points the level-3 vector at 0 here while interrupts are still off; that slot is fetched only while VBR is 0, so this runs at the first level-3 interrupt once they come back.
;It puts the level-3 vector at 0 back, carries 9 and 47 into the held table as vbrhold.i does, then VBR, and goes on to the held table's level-3 handler with every register kept.
restore:
    subq.l #4,sp
    move.l a0,-(sp)
    move.l orig(pc),$6c.w
    movea.l held(pc),a0
    move.l $24.w,$24(a0)
    move.l $bc.w,$bc(a0)
    move.l $6c(a0),4(sp)
    machine 68010
    movec a0,vbr
    machine 68000
    movea.l (sp)+,a0
    rts
;The level-3 vector at 0 as the host found it, written when it arms this.
orig:
    dc.l 0
;The moved VBR, patched at install.
held:
    dc.l 0
