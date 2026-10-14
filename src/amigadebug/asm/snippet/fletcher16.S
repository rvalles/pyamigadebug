;Fletcher-16 (J. G. Fletcher, 1982; RFC 1146): each byte summed mod 255 into a, a summed mod 255 into b, both from 0
;a0 addr, d0 size. Returns b<<8|a in d0.
;The sums run unreduced over blocks of 256 bytes, eight bytes a turn, and one divu each reduces them: a stays a word, and b under 255*65536
fletcher16:
    movem.l d2-d5,-(sp)
    move.l d0,d3 ;bytes left
    moveq.l #0,d0 ;a
    moveq.l #0,d1 ;b
    moveq.l #0,d2
.block
    move.l d3,d4
    beq.b .done
    cmpi.l #256,d4
    bls.b .take
    move.l #256,d4
.take
    sub.l d4,d3
    moveq.l #7,d5
    and.w d4,d5 ;the odd bytes one at a time, the rest eight a turn
    lsr.w #3,d4
    bra.b .oddtest
.odd
    move.b (a0)+,d2
    add.w d2,d0
    add.l d0,d1
.oddtest
    dbra d5,.odd
    bra.b .eighttest
.eight
    rept 8
    move.b (a0)+,d2
    add.w d2,d0
    add.l d0,d1
    endr
.eighttest
    dbra d4,.eight
    divu.w #255,d0
    clr.w d0
    swap d0
    divu.w #255,d1
    clr.w d1
    swap d1
    bra.b .block
.done
    lsl.w #8,d1
    or.w d1,d0
    movem.l (sp)+,d2-d5
    rts
