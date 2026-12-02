;bltbitmap-d7: graphics 39.x's BltBitMap, with an interleaved destination and mask $FF, puts the destination's depth in d7's low byte before its movem saves d7, so d7 comes back with the depth for the mask.
;That path is taken when the source is interleaved with the same depth, and for minterm 0 whatever the source; graphics 40.x restores the $FF after its movem.
;The fix runs a copy of the ROM's 160-byte entry with st d7 moved from before its bsr to after its restore, ending in a jmp to the ROM's blit code, so the stack and every other register are as the ROM leaves them.
;No ROM code calls the entry but through the vector, so the copy reaches every caller.
    ifnd _LVOBltBitMap
_LVOBltBitMap equ -30
    endc
BBD_STUB equ 160
BBD_TAIL equ $8e
bbd_pass equ PASS_COLD
bbd_name:
    dc.b "graphics BltBitMap d7",0
bbd_gfxname:
    dc.b "graphics.library",0
    even
;graphics 39.54's and 39.89's entry, the same bytes at $FB7CC6 in 39.65 (A3000) and at $FBADDA and $FB76EA in 39.106 (A1200, A4000), then the movem that opens the blit code.
bbd_sig:
    dc.w 0,BBD_STUB+4,0,0
    dc.l $fa179feb
;Every 39.x graphics dumped has the faulty entry and every 40.x the fixed one, so the window is all of 39 and the bytes decide within it.
bbd_gate:
    lea.l bbd_gfxname(pc),a1
    bsr rf_findlib
    beq.b .absent
    movea.l d0,a2
    move.l #39<<16,d0
    move.l #(39<<16)|$ffff,d1
    bsr rf_window
    bne.b .done
    movea.l a2,a0
    move.w #_LVOBltBitMap,d0
    bsr rf_target
    beq.b .notfaulty
    lea.l bbd_sig(pc),a1
    bsr rf_sig
    bne.b .notfaulty
    moveq.l #FX_INSTALLED,d0
.done
    rts
.absent
    moveq.l #FX_ABSENT,d0
    rts
.notfaulty
    moveq.l #FX_NOTFAULTY,d0
    rts
bbd_install:
    lea.l bbd_gfxname(pc),a1
    bsr rf_findlib
    movea.l d0,a2
    movea.l d0,a0
    move.w #_LVOBltBitMap,d0
    bsr rf_target
    movea.l d0,a3
    move.l #BBD_STUB+6,d0
    bsr rf_copy
    beq.b .nomem
    movea.l a0,a4
;The st d7 at BBD_TAIL, before the entry's last call, goes behind its restore of d7: the six words between move up over it, and it is written after them.
    lea.l BBD_TAIL(a4),a1
    lea.l 2(a1),a0
    moveq.l #5,d1
.tail
    move.w (a0)+,(a1)+
    dbra d1,.tail
    move.w #$50c7,(a1)
    move.w #$4ef9,BBD_STUB(a4)
    lea.l BBD_STUB(a3),a0
    move.l a0,BBD_STUB+2(a4)
    movea.l a2,a1
    movea.w #_LVOBltBitMap,a0
    move.l a4,d0
    jsr _LVOSetFunction(a6)
    moveq.l #FX_INSTALLED,d0
    rts
.nomem
    moveq.l #FX_NOMEM,d0
    rts
