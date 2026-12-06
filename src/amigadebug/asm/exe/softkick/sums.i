;The sums a kick computes: the ROM's own, refitted after every write, and the check coldkick and kickguard compare at each reset.
;a0 = data, d0 = bytes, a multiple of 4; d0 = the longword sum with every carry added back in, which a whole ROM brings to -1 (kickimage.romsum).
romsum:
    movem.l d1-d2/a0,-(sp)
    move.l d0,d2
    lsr.l #2,d2
    moveq.l #0,d0
    moveq.l #0,d1
    bra.b .in
.long
    add.l (a0)+,d0
    addx.l d1,d0
.in
    subq.l #1,d2
    bpl.b .long
    movem.l (sp)+,d1-d2/a0
    rts
;a0 = a ROM, d0 = its size; stores the checksum that makes it sum to -1, at size - $18 (kickimage.resum).
resum:
    movem.l d0-d1/a0-a1,-(sp)
    lea.l -SUMOFFSET(a0,d0.l),a1
    clr.l (a1)
    bsr.b romsum
    not.l d0
    move.l d0,(a1)
    movem.l (sp)+,d0-d1/a0-a1
    rts
;a0 = crctables' tables in memory of their own, built on the first call, for the inflater's check of each stream.
crcbuffer:
    movem.l d0-d1,-(sp)
    move.l g_crctab(a5),d0
    bne.b .built
    move.l #4096,d0
    moveq.l #0,d1
    bsr tempalloc
    move.l d0,g_crctab(a5)
    movea.l d0,a0
    bsr crctables
.built
    movea.l d0,a0
    movem.l (sp)+,d0-d1
    rts
;a0 = 4 KB, longword aligned; builds crc32sliced.i's four tables there, equal to crc.py's sliced() and so to SoftKick.CRCTABLES.
;Table k holds the CRC of a byte followed by k zero bytes; the tables are built as values, then every entry is byte-reversed as the 68000 keeps the CRC.
crctables:
    movem.l d0-d4/a0-a1,-(sp)
    movea.l a0,a1
    moveq.l #0,d1
.entry
    move.l d1,d0
    moveq.l #8-1,d2
.bit
    lsr.l #1,d0
    bcc.b .even
    eori.l #$EDB88320,d0
.even
    dbra d2,.bit
    move.l d0,(a1)+
    addq.w #1,d1
    cmpi.w #256,d1
    blo.b .entry
    move.w #3*256-1,d3
.slice
    move.l -1024(a1),d0
    moveq.l #0,d4
    move.b d0,d4
    lsl.w #2,d4
    lsr.l #8,d0
    move.l 0(a0,d4.w),d1
    eor.l d1,d0
    move.l d0,(a1)+
    dbra d3,.slice
    move.w #4*256-1,d3
.swap
    move.l (a0),d0
    ror.w #8,d0
    swap d0
    ror.w #8,d0
    move.l d0,(a0)+
    dbra d3,.swap
    movem.l (sp)+,d0-d4/a0-a1
    rts
;a0 = data, d0 = bytes, d1 = CHECK_ method, a1 = the tables for CRC-32; d0 and d1 = the two longwords the stubs compare, Fletcher's a and b, or the CRC and zero.
check:
    movem.l a0-a1,-(sp)
    tst.w d1
    bne.b .crc
    bsr fletcher64w
    bra.b .done
.crc
    moveq.l #0,d1
    bsr crc32sliced_cpu
    moveq.l #0,d1
.done
    movem.l (sp)+,a0-a1
    rts
    include "fletcher64w.i"
    include "crc32sliced_cpu.i"
