;Two buffers compared longword by longword: a0 and a1 the buffers, d0 their length in bytes, a multiple of 4.
;Returns d0 0 when they are equal, else the bytes compared up to and including the first longword that differs.
;The loop is two instructions, which a 68010 runs in its loop mode without fetching them again: 24 clocks a longword there, 30 on a 68000.
compare:
    move.l d0,d1
    lsr.l #2,d1
    beq.b .same
    subq.l #1,d1
.loop
    cmpm.l (a0)+,(a1)+
    dbne d1,.loop
    bne.b .differ
    ;dbne counts the low word only: the high word holds the further 64K longwords.
    sub.l #$10000,d1
    bpl.b .loop
.same
    moveq.l #0,d0
    rts
.differ
    ;d1 is the longwords not yet compared.
    lsl.l #2,d1
    sub.l d1,d0
    rts
