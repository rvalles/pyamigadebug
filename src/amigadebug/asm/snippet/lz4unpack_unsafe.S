;A chunk of 512-byte units unpacked from one LZ4 block, then the CRC of them all by the session's own routine: blockunpack.S's part for a chunk the host packed as LZ4.
;a0 the block, d1 its length, a1 the units, d0 how many (1 to 65535), a2 the CRC routine (a0 data, d0 bytes; d0 the CRC; d1/a0/a1 its own).
;Returns d0 the CRC of the units, or 0 where a2 is 0: a block whose CRC was checked as it crossed the line needs no second.
;The decoder is lz4-68k's (thirdparty/lz4-68k, MIT), as it is. It checks nothing: the block must be one made for exactly these units, and must have crossed the line checked. lz4unpack.S is the one for a block nothing has vouched for.
lz4unpack_unsafe:
    movem.l d2-d7/a2-a6,-(sp)
    move.l a2,-(sp)
    move.l a1,-(sp)
    move.l d0,-(sp)
    move.l d1,d0
    bsr.w lz4_depack
    move.l (sp)+,d0
    moveq.l #9,d1
    lsl.l d1,d0
    movea.l (sp)+,a0
    movea.l (sp)+,a2
    move.l a2,d1
    beq.b .unchecked
    jsr (a2)
    movem.l (sp)+,d2-d7/a2-a6
    rts
.unchecked
    moveq.l #0,d0
    movem.l (sp)+,d2-d7/a2-a6
    rts
    include "thirdparty/lz4-68k/lz4_fastest.asm"
