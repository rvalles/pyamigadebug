;Issue an AMD-style sector erase command sequence from RAM.
;Host poke16 traffic puts milliseconds between the six cycles, and on a 68030 accelerator everything above a window's low 128K is then silently swallowed.
;a0 window base, a1 the sector's address within that window, d2 delay count in custom register reads.
;No return value: the caller polls DQ7/DQ5.
VHPOSR = $dff006
flasherase:
    movem.l d2/d6/a2-a3,-(sp)
    movea.l a0,a2
    adda.l #$aaa,a2 ;UNLOCK1 at word $555
    movea.l a0,a3
    adda.l #$554,a3 ;UNLOCK2 at word $2aa
    move.w #$aaaa,(a2)
    bsr .delay
    move.w #$5555,(a3)
    bsr .delay
    move.w #$8080,(a2) ;CMD_ERASE
    bsr .delay
    move.w #$aaaa,(a2)
    bsr .delay
    move.w #$5555,(a3)
    bsr .delay
    move.w #$3030,(a1) ;CMD_ERASESECTOR, the only cycle carrying the sector's own address
    bsr .delay
    movem.l (sp)+,d2/d6/a2-a3
    rts
;A custom register read is never cached and is paced by the chip bus, so one count means the same on any CPU.
;A CIA read has those properties too but synchronises to the E clock, costing a whole E period of jitter per count.
.delay
    move.w d2,d6
    beq .delayed
    subq.w #1,d6
.dly
    tst.w VHPOSR
    dbra d6,.dly
.delayed
    rts
