;Writes a vector through VBR, for the tools that set and unset them.
;*** CODE: include it at the end of a tool, with getvbr.i, never at the top.
;d0 into the vector at offset d1 of the table at a5 (VBR), every register kept.
;The table at 0 takes it too wherever it held the same: a ROM-Wack entry on 1.3 and 2.04 zeroes VBR, and one saved original then still fits both.
vecput:
    movem.l d2/a0-a1,-(sp)
    lea.l 0(a5,d1.l),a0
    movea.l d1,a1
    move.l (a0),d2
    cmp.l (a1),d2
    bne.b .live
    move.l d0,(a1)
.live
    move.l d0,(a0)
    movem.l (sp)+,d2/a0-a1
    rts
