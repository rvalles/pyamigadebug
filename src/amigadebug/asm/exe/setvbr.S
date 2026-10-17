;Moves the 68010+ vector table into fast RAM and points VBR at it, the table at 0 left as it was.
;Returns 0 when VBR is on setvbr's table afterwards, WARN on a 68000, with no fast RAM off the chip bus, or when VBR is already on a table that is not setvbr's.
;WARN rather than an error: each refusal leaves the machine as it was, and a boot script running it on a 68000 must go on.
RETURN_WARN equ 5
;A table left behind by a ROM-Wack entry, which zeroes VBR on 1.3 and 2.04, is found and used again.
start:
    movea.l $4.w,a6
    btst.b #0,AttnFlags+1(a6)
    beq.b .fail
    bsr getvbr
    move.l d0,d2
    bsr vbrfind
    move.l a0,d3
    beq.b .none
    lea.l VBR_TABLE(a0),a1
    cmpa.l d2,a1
    beq.b .ok
.none
    tst.l d2
    bne.b .fail
    tst.l d3
    bne.b .move
    bsr vbralloc
    move.l a0,d3
    beq.b .fail
.move
    move.l d3,d0
    addi.l #VBR_TABLE,d0
    bsr vbrmove
.ok
    moveq.l #0,d0
    rts
.fail
    moveq.l #RETURN_WARN,d0
    rts
    include "vbr.i"
