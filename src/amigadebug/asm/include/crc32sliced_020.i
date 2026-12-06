;crc32sliced.i for a 68020 and up, over the same four tables and with the same value: scaled indexing spares the 68000's two adds a byte and the moveq that cleared their carries.
;*** CODE: it assembles where it is included, so an includer puts it past its own entry, and it leaves vasm at machine 68000. A 68000 or 68010 ignores the scale and reads the wrong entries, so a caller picks this by AttnFlags.
;a0 = data, d0 = bytes, d1 = the CRC of the data before (0 to start), a1 = the four tables; d0 = the CRC, a0 past the data.
crc32sliced_020:
    movem.l d2-d6/a2-a4,-(sp)
    lea.l 1024(a1),a2
    lea.l 2048(a1),a3
    lea.l 3072(a1),a4
    move.l d0,d5
    not.l d1
    ror.w #8,d1
    swap d1
    ror.w #8,d1
    moveq.l #0,d3 ;only its low byte is ever written, so it stays an index
    machine 68020
;A longword across a longword boundary takes a 32-bit bus two cycles, so up to three bytes go first
.head
    move.w a0,d0
    andi.w #3,d0
    beq.b .aligned
    tst.l d5
    beq .done
    subq.l #1,d5
    bsr .byte
    bra.b .head
.aligned
    move.l d5,d4
    lsr.l #2,d4
    moveq.l #3,d6
    and.w d4,d6 ;the odd longwords one at a time, the rest four a turn
    lsr.l #2,d4
    bra.b .onetest
.one
    move.l (a0)+,d2
    eor.l d1,d2
    move.b d2,d3
    move.l (a1,d3.w*4),d1
    lsr.w #8,d2
    move.l (a2,d2.w*4),d0
    eor.l d0,d1
    swap d2
    move.b d2,d3
    move.l (a3,d3.w*4),d0
    eor.l d0,d1
    lsr.w #8,d2
    move.l (a4,d2.w*4),d0
    eor.l d0,d1
.onetest
    dbra d6,.one
    tst.l d4
    beq .tail
    subq.l #1,d4 ;for dbra
    bra.b .four
.outer
    swap d4
    bra.b .four
;On a longword boundary: fs-uae's 68020 runs this loop at 17 clocks a byte there and at 20 from two bytes on
    cnop 0,4
.four
    rept 4
    move.l (a0)+,d2
    eor.l d1,d2
    move.b d2,d3
    move.l (a1,d3.w*4),d1
    lsr.w #8,d2 ;bits 15-8, zero-extended; the high word keeps 31-16 for the swap
    move.l (a2,d2.w*4),d0
    eor.l d0,d1
    swap d2
    move.b d2,d3
    move.l (a3,d3.w*4),d0
    eor.l d0,d1
    lsr.w #8,d2
    move.l (a4,d2.w*4),d0
    eor.l d0,d1
    endr
    dbra d4,.four
    swap d4
    dbra d4,.outer
.tail
    moveq.l #3,d6
    and.w d5,d6
    bra.b .tailtest
.tailbyte
    bsr.b .byte
.tailtest
    dbra d6,.tailbyte
.done
    ror.w #8,d1
    swap d1
    ror.w #8,d1
    not.l d1
    move.l d1,d0
    movem.l (sp)+,d2-d6/a2-a4
    rts
;One byte, as crc32sliced.i takes it
.byte
    rol.l #8,d1
    moveq.l #0,d0
    move.b (a0)+,d0
    eor.b d1,d0
    clr.b d1
    move.l (a1,d0.w*4),d0
    eor.l d0,d1
    rts
    machine 68000
