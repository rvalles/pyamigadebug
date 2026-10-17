;Takes setvbr's table away: when VBR is on it, the table is copied back to 0 and VBR set to 0 first.
;Returns 0 when there was a table to take away, WARN when there was none, as unsetrbf.
RETURN_WARN equ 5
start:
    movea.l $4.w,a6
    btst.b #0,AttnFlags+1(a6)
    beq.b .fail
    bsr vbrfind
    move.l a0,d3
    beq.b .fail
    bsr getvbr
    movea.l d3,a0
    lea.l VBR_TABLE(a0),a1
    cmpa.l d0,a1
    bne.b .free
    moveq.l #0,d0
    bsr vbrmove
.free
    movea.l d3,a0
    bsr vbrfree
    moveq.l #0,d0
    rts
.fail
    moveq.l #RETURN_WARN,d0
    rts
    include "vbr.i"
