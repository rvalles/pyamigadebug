;Fletcher-64W, our own Fletcher over longwords, cheap enough for a 68000 where a CRC-32 is not: snippet/fletcher64w.S, and checksum.py's fletcher64w on the host.
;*** CODE: it assembles where it is included, so an includer puts it past its own entry.
;Named Fletcher-64W, not Fletcher-64: that name is taken (Wikipedia's, R's fletcher) by little-endian longwords with no XOR, a different value for the same bytes.
;Both sums are folded (mod 2^32-1, the carry added back by addx), which no balanced pair of bit flips gets past at any distance inside 512 KB; mod 2^32 let half of all bit-31 pairs through.
;Folding alone cannot tell $00000000 from $FFFFFFFF, so every longword is XORed with this first, which moves that blind pair onto $9E3779B9 and its complement, far rarer in real data.
FLETCHERKEY equ $9e3779b9
;a += longword ^ FLETCHERKEY, b += a, both from 0; a trailing 1-3 bytes are one more longword, padded with zeros. a0 = data (even), d0 = bytes; d0 = a, d1 = b, a0 past the data.
fletcher64w:
    movem.l d2-d7,-(sp)
    move.l d0,d6
    moveq.l #0,d0
    moveq.l #0,d1
    moveq.l #0,d4
    move.l #FLETCHERKEY,d5
    move.l d6,d3
    lsr.l #2,d3
    moveq.l #15,d7
    and.w d3,d7 ;the odd longwords one at a time, the rest sixteen a turn, a loop that still fits a 68020's 256-byte instruction cache
    lsr.l #4,d3
    bra.b .onetest
.one
    move.l (a0)+,d2
    eor.l d5,d2
    add.l d2,d0
    addx.l d4,d0
    add.l d0,d1
    addx.l d4,d1
.onetest
    dbra d7,.one
    tst.l d3
    beq .tail
    subq.l #1,d3 ;for dbra
    bra.b .sixteen
.outer
    swap d3
    bra.b .sixteen
;On a longword boundary, where a 68020 runs a loop fastest
    cnop 0,4
.sixteen
    rept 16
    move.l (a0)+,d2
    eor.l d5,d2
    add.l d2,d0
    addx.l d4,d0
    add.l d0,d1
    addx.l d4,d1
    endr
    dbra d3,.sixteen
    swap d3
    dbra d3,.outer
.tail
    moveq.l #3,d7
    and.w d6,d7
    beq.b .done
    moveq.l #0,d2
    moveq.l #4-1,d3
.byte
    lsl.l #8,d2
    subq.w #1,d7
    bmi.b .pad
    move.b (a0)+,d2
.pad
    dbra d3,.byte
    eor.l d5,d2
    add.l d2,d0
    addx.l d4,d0
    add.l d0,d1
    addx.l d4,d1
.done
    movem.l (sp)+,d2-d7
    rts
