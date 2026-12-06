;Adler-32 (RFC 1950) for a 68020 and up, snippet/adler32.S's value from a longword a read: two bytes in each half of a register, summed as pairs and the pairs' running sums, 64 bytes at a time.
;*** CODE: it assembles where it is included, so an includer puts it past its own entry.
;a0 addr, d0 size; d0 = b<<16|a, a0 past the data.
adler32_020:
    movem.l d2-d7/a1-a5,-(sp)
    movea.l d0,a3 ;bytes left
    movea.w #1,a1 ;a
    suba.l a2,a2 ;b
    moveq.l #0,d2
;A longword across a longword boundary takes a 32-bit bus two cycles, so up to three bytes go first
.head
    move.w a0,d0
    andi.w #3,d0
    beq.b .aligned
    move.l a3,d0
    beq .done
    subq.l #1,a3
    move.b (a0)+,d2
    adda.l d2,a1
    adda.l a1,a2
    bra.b .head
.aligned
    move.l #$00ff00ff,d7
;Each chunk is at most 86 groups, 5504 bytes, the most that keeps b under 65521*65536 for divu.w
.chunk
    move.l a3,d1
    lsr.l #6,d1
    beq .rest
    moveq.l #86,d0
    cmp.l d0,d1
    bls.b .take
    move.l d0,d1
.take
    move.l d1,d0
    lsl.l #6,d0
    suba.l d0,a3
    subq.w #1,d1 ;for dbra
    bra.b .group
;Two bytes past a longword, so the loop ten bytes on starts on one, where a 68020 runs it fastest
    cnop 2,4
;Of a longword x1 x2 x3 x4, d4 sums x2 and x4 in its halves and d5 x1 and x3; d6 and a5 sum those running sums, which a group of 16 keeps under 65536 a half
.group
    moveq.l #0,d4
    moveq.l #0,d5
    moveq.l #0,d6
    suba.l a5,a5
    moveq.l #1,d0
.eight
    rept 8
    move.l (a0)+,d2
    move.l d2,d3
    and.l d7,d2
    lsr.l #8,d3
    and.l d7,d3
    add.l d2,d4
    add.l d3,d5
    add.l d4,d6
    adda.l d5,a5
    endr
    dbra d0,.eight
;Over the group's 64 bytes b gains 64 times the a before it, 4 times every byte for each longword from its own to the last, less x2+2*x3+3*x4 of each longword
    move.l a1,d2
    lsl.l #6,d2
    adda.l d2,a2
    moveq.l #0,d2
    move.w d6,d2
    clr.w d6
    swap d6
    add.l d2,d6
    move.l a5,d3
    moveq.l #0,d2
    move.w d3,d2
    clr.w d3
    swap d3
    add.l d3,d6
    add.l d2,d6
    lsl.l #2,d6
    adda.l d6,a2
;The group's byte sum and that correction are at most 16320 and 24480, so words carry them and adda.w and suba.w extend them
    move.l d4,d2
    add.l d5,d2
    move.l d2,d3
    swap d3
    add.w d3,d2
    adda.w d2,a1
    move.w d4,d2
    move.w d2,d3
    add.w d2,d2
    add.w d3,d2
    swap d4
    add.w d4,d2
    add.w d5,d2
    add.w d5,d2
    suba.w d2,a2
    dbra d1,.group
    bsr.b .reduce
    bra .chunk
.rest
    move.l a3,d1
    moveq.l #0,d2
    bra.b .resttest
.restbyte
    move.b (a0)+,d2
    adda.l d2,a1
    adda.l a1,a2
.resttest
    dbra d1,.restbyte
.done
    bsr.b .reduce
    move.l a2,d0
    swap d0
    add.l a1,d0
    movem.l (sp)+,d2-d7/a1-a5
    rts
.reduce
    move.l a1,d2
    divu.w #65521,d2
    clr.w d2
    swap d2
    movea.l d2,a1
    move.l a2,d2
    divu.w #65521,d2
    clr.w d2
    swap d2
    movea.l d2,a2
    rts
