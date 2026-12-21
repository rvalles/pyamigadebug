;A chunk of 512-byte units unpacked from the DEFLATE stream (RFC 1951) of one gzip member, then the CRC of them all by the session's own routine: blockunpack.S's part for a chunk the host packed as DEFLATE.
;a0 the member, as the host makes it and deflateunpack.S takes it: ten bytes of header with none of the optional fields, the stream, and a trailer this one does not read; a1 the units, d0 how many (1 to 65535), a2 the CRC routine (a0 data, d0 bytes; d0 the CRC; d1/a0/a1 its own), a3 2928 bytes on an even address for the decoder's tables.
;Returns d0 the CRC of the units, or 0 where a2 is 0: a member whose CRC was checked as it crossed the line needs no second.
;The decoder is Keir Fraser's inflate (thirdparty/inflate, public domain), as it is, its storage off the stack. It checks nothing: the stream must be one made for exactly these units, and must have crossed the line checked. It reads up to a byte past the stream's end. deflateunpack.S is the one for a member nothing has vouched for.
OPT_STORAGE_OFFSTACK = 1
deflateunpack_unsafe:
    movem.l d2-d7/a2-a6,-(sp)
    move.l a2,-(sp)
    move.l a1,-(sp)
    move.l d0,-(sp)
    lea.l 10(a0),a5
    movea.l a1,a4
    ;inflate takes its storage by its end
    lea.l 2928(a3),a6
    bsr.w inflate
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
    include "thirdparty/inflate/inflate.asm"
