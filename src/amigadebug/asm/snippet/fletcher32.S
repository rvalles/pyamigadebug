;Fletcher-32 (RFC 1146's 16-bit form) as Wikipedia's test vectors have it: little-endian words each summed mod 65535 into a, a summed mod 65535 into b, both from 0; an odd last byte is a word's low byte
;a0 addr, d0 size. Returns b<<16|a in d0.
;The sums run over the 68000's big-endian words and both are byte-swapped at the end: a swap is a multiply by 256 mod 65535, which carries through both sums
;The sums run unreduced over blocks of 256 words, four words a turn, and one divu each reduces them: b stays under 65535*65536
fletcher32:
    movem.l d2-d6,-(sp)
    move.l d0,d6 ;the byte count, kept for its odd byte
    move.l d0,d3
    lsr.l #1,d3 ;words left
    moveq.l #0,d0 ;a
    moveq.l #0,d1 ;b
    moveq.l #0,d2
.block
    move.l d3,d4
    beq.b .tail
    cmpi.l #256,d4
    bls.b .take
    move.l #256,d4
.take
    sub.l d4,d3
    moveq.l #3,d5
    and.w d4,d5 ;the odd words one at a time, the rest four a turn
    lsr.w #2,d4
    bra.b .oddtest
.odd
    move.w (a0)+,d2
    add.l d2,d0
    add.l d0,d1
.oddtest
    dbra d5,.odd
    bra.b .fourtest
.four
    rept 4
    move.w (a0)+,d2
    add.l d2,d0
    add.l d0,d1
    endr
.fourtest
    dbra d4,.four
    bsr.b .reduce
    bra.b .block
.tail
    btst.l #0,d6
    beq.b .done
    move.b (a0)+,d2
    lsl.w #8,d2
    add.l d2,d0
    add.l d0,d1
    bsr.b .reduce
.done
    ror.w #8,d0
    ror.w #8,d1
    swap d1
    or.l d1,d0
    movem.l (sp)+,d2-d6
    rts
.reduce
    divu.w #65535,d0
    clr.w d0
    swap d0
    divu.w #65535,d1
    clr.w d1
    swap d1
    rts
