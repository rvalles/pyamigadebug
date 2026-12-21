;A chunk of 512-byte units unpacked from one ZX0 stream (the format's version 2, which ends itself), then the CRC of them all by the session's own routine: blockunpack.S's part for a chunk the host packed as ZX0.
;a0 the stream, a1 the units, d0 how many (1 to 65535), a2 the CRC routine (a0 data, d0 bytes; d0 the CRC; d1/a0/a1 its own).
;Returns d0 the CRC of the units, or 0 where a2 is 0: a stream whose CRC was checked as it crossed the line needs no second.
;The decoder is unzx0_68000 in Chris Hodges' faster form (thirdparty/unzx0_68000, zlib licence), as it is. It checks nothing: the stream must be one made for exactly these units, and must have crossed the line checked. zx0unpack.S is the one for a stream nothing has vouched for.
zx0unpack_unsafe:
    movem.l d2-d7/a2-a6,-(sp)
    move.l a2,-(sp)
    move.l a1,-(sp)
    move.l d0,-(sp)
    bsr.w zx0_decompress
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
    include "thirdparty/unzx0_68000/unzx0_68000.S"
