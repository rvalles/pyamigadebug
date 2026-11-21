;A reflected CRC-32 sliced by four, as snippet/crc32.S runs it, of the polynomial its tables are for. crc.py's sliced() makes the tables.
;*** CODE: it assembles where it is included, so an includer puts it past its own entry.
;The CRC is kept byte-reversed, so a longword of data XORs straight onto it, and four 1 KB tables of byte-reversed entries give the next one with no 24-clock lsr.l #8 per byte.
;a0 = data, d0 = bytes, d1 = the CRC of the data before (0 to start), a1 = the four tables; d0 = the CRC, a0 past the data.
crc32sliced:
    movem.l d2-d5/a2-a4,-(sp)
    lea.l 1024(a1),a2
    lea.l 2048(a1),a3
    lea.l 3072(a1),a4
    move.l d0,d5
    not.l d1
    ror.w #8,d1
    swap d1
    ror.w #8,d1
;A 68000 cannot read a longword at an odd address, so an odd start goes a byte first
    move.l a0,d0
    btst.l #0,d0
    beq.b .even
    tst.l d5
    beq.b .done
    subq.l #1,d5
    bsr.b .byte
.even
    move.l d5,d4
    lsr.l #2,d4
    beq.b .tail
    subq.l #1,d4 ;for dbra
    bra.b .loop
.outer
    swap d4
.loop
    move.l (a0)+,d2
    eor.l d1,d2
    moveq.l #0,d3
    move.b d2,d3
    add.w d3,d3
    add.w d3,d3
    move.l 0(a1,d3.w),d1
    lsr.w #8,d2 ;bits 15-8, zero-extended; the high word keeps 31-16 for the swap
    add.w d2,d2
    add.w d2,d2
    move.l 0(a2,d2.w),d0
    eor.l d0,d1
    swap d2
    moveq.l #0,d3
    move.b d2,d3
    add.w d3,d3
    add.w d3,d3
    move.l 0(a3,d3.w),d0
    eor.l d0,d1
    lsr.w #8,d2
    add.w d2,d2
    add.w d2,d2
    move.l 0(a4,d2.w),d0
    eor.l d0,d1
    dbra d4,.loop
    swap d4
    dbra d4,.outer
.tail
    moveq.l #3,d4
    and.w d5,d4
    bra.b .tailtest
.tailbyte
    bsr.b .byte
.tailtest
    dbra d4,.tailbyte
.done
    ror.w #8,d1
    swap d1
    ror.w #8,d1
    not.l d1
    move.l d1,d0
    movem.l (sp)+,d2-d5/a2-a4
    rts
;One byte: the CRC's low byte is the reversed CRC's top one, and the CRC shifted down a byte is the reversed one shifted up
.byte
    rol.l #8,d1
    moveq.l #0,d3
    move.b (a0)+,d3
    eor.b d1,d3
    clr.b d1
    add.w d3,d3
    add.w d3,d3
    move.l 0(a1,d3.w),d0
    eor.l d0,d1
    rts
