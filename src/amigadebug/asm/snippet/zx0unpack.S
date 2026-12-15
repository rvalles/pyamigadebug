;A chunk of 512-byte units unpacked from one ZX0 stream (the format's version 2, which ends itself) by a decoder that checks every count and offset first, then the CRC of them all by the session's own routine: for a stream nothing has vouched for. zx0unpack_unsafe.S is the one for a stream that crossed the line checked.
;a0 the stream, d1 its length, a1 the units, d0 how many (1 to 65535), a2 the CRC routine (a0 data, d0 bytes; d0 the CRC; d1/a0/a1 its own).
;Returns d0 the CRC of the units as the stream left them: one that is not a stream of exactly these units leaves them holding anything, and nothing outside them touched.
zx0unpack:
    movem.l d2/a3,-(sp)
    movea.l a1,a3
    moveq.l #9,d2
    lsl.l d2,d0
    move.l d0,d2
    exg d0,d1
    bsr.w zx0decode
    movea.l a3,a0
    move.l d2,d0
    jsr (a2)
    movem.l (sp)+,d2/a3
    rts
;A ZX0 stream (the format's version 2) unpacked with every count and offset checked, so no stream can make it read or write outside what it was given.
;a0 the stream, d0 its length (0 or more); a1 room for the data, d1 the data's length (1 or more).
;Returns d0 0 when the stream makes exactly d1 bytes and ends with its end marker exactly at its d0th byte, else why not: 1 the stream ends inside a step, or would end past 2^32; 2 a count past the room; 3 a count of 2^24 or more, or a high part of 2^23 or more; 4 a copy from before the data's start; 5 bytes after the end marker; 6 data short of d1.
;d2-d7/a2-a6 preserved, d1/a0/a1 not; the flags are set from d0.
;Throughout: a0 the stream, a2 its end, a1 the data, a3 its start, a4 the last address at which the data is still under 128 bytes, d5 the room left, d6 the last offset negated, d7 the flags byte: its unread flags, then a 1, then zeros.
;A flag is taken by add.b d7,d7: C clear a 0, C set a 1, unless the result is 0, which means the byte was used up and the next one is fetched.
;Every step takes an even number of flags from the flags bytes and only a count's end flags sit at even places in it, so only an end flag can find a byte used up: data flags and the flags that pick a step are taken unchecked.
    ifd CPU020
    machine mc68020
    endif
;The next byte's first flag in C and X, and its 1 below its last flag; \1 is where a stream that ends first goes
REFILL macro
    cmpa.l a2,a0
    bcc \1
    move.b (a0)+,d7
    ;X is the 1 that came out
    addx.b d7,d7
    endm
;A count's next end flag, its refill inline, for the loops seldom run
ENDFLAG macro
    add.b d7,d7
    bne.b .g\@
    REFILL \1
.g\@
    endm
;A count's data flag and end flag, d1 its value so far: on to \1 when more flags follow, through when it ends; \2 names the refill, which ENDSTUB places
COUNTSTEP macro
    add.b d7,d7
    addx.l d1,d1
    add.b d7,d7
    bcc \1
    beq.b \2
    endm
;COUNTSTEP's refill: \1 its name, \2 and \3 where a 0 and a 1 go, \4 where a short stream goes
ENDSTUB macro
\1
    REFILL \4
    bcc \2
    bra \3
    endm
;The rest of a count from its second data flag, d1 2 or 3, at \1: on to \2 when it is at most 15, to \3 when more, which is at most 2^24 - 1
COUNTTAIL macro
\1
    COUNTSTEP .u\@,.f\@
    bra \2
.u\@
    COUNTSTEP .v\@,.i\@
    bra \2
.v\@
    ;Up to 23 data flags in all, as a count of 2^24 is refused
    moveq.l #19,d3
.w\@
    add.b d7,d7
    addx.l d1,d1
    ENDFLAG \4
    dbcs d3,.w\@
    bcs \3
    bra .toolong
    ENDSTUB .f\@,.u\@,\2,\4
    ENDSTUB .i\@,.v\@,\2,\4
    endm
;A copy is done: the next flag picks literals or a new offset
MATCHDONE macro
    add.b d7,d7
    bcc .literals
    bra .new
    endm
;The new offset negated in d6 is no further back than the data's start
OFFCHECK macro
    move.l a1,d0
    sub.l a3,d0
    add.l d6,d0
    bcc \1
    endm
;d1 bytes, 16 or more, from \1 a byte at a time
BYTECOPY macro
    moveq.l #15,d0
    and.w d1,d0
    lsr.l #4,d1
    add.w d0,d0
    neg.w d0
    jmp .e\@(pc,d0.w)
.l\@
    rept 16
    move.b \1,(a1)+
    endr
.e\@
    subq.l #1,d1
    bcc.b .l\@
    endm
;d1 bytes, 16 or more, from \1 by longwords, aligning a1 first on a 68000; \1 is (an)+ with an of a1's parity, or a register
LONGCOPY macro
    ifnd CPU020
    move.w a1,d0
    lsr.b #1,d0
    bcc.b .a\@
    move.b \1,(a1)+
    subq.l #1,d1
.a\@
    endif
    moveq.l #3,d3
    and.w d1,d3
    lsr.l #2,d1
    moveq.l #7,d0
    and.w d1,d0
    lsr.l #3,d1
    add.w d0,d0
    neg.w d0
    jmp .e\@(pc,d0.w)
.l\@
    rept 8
    move.l \1,(a1)+
    endr
.e\@
    subq.l #1,d1
    bcc.b .l\@
    bra.b .t\@
.b\@
    move.b \1,(a1)+
.t\@
    dbra d3,.b\@
    endm
zx0decode:
    movem.l d2-d3/d5-d7/a2-a5,-(sp)
    move.l a0,d2
    add.l d0,d2
    bcs .short
    movea.l d2,a2
    movea.l a1,a3
    move.l a1,d2
    moveq.l #127,d0
    add.l d0,d2
    bcc.b .nowrap
    moveq.l #-1,d2
.nowrap
    movea.l d2,a4
    move.l d1,d5
    moveq.l #-1,d6
    moveq.l #-128,d7
    bra .literals
.h2
    COUNTSTEP .h3,.h2c
    bra .highbyte
    ENDSTUB .h2c,.h3,.highbyte,.short
.h3
    COUNTSTEP .h4,.h3c
    bra .highbyte
    ENDSTUB .h3c,.h4,.highbyte,.short
    ENDSTUB .h1c,.h2,.highbyte,.short
;The high part gathered as its complement, so its inverted flags go in as they are: -2 stands for 1, -257 for 256
.newhigh
    moveq.l #-2,d1
    COUNTSTEP .h2,.h1c
;A high part of 2 to 255
.highbyte
    cmpa.l a2,a0
    bcc .short
    ifd CPU020
    move.l d1,d6
    addq.l #1,d6
    lsl.l #8,d6
    else
    ;-high * 256 + B with a word that the stack moves a byte up
    addq.b #1,d1
    moveq.l #-1,d6
    move.b d1,-(sp)
    move.w (sp)+,d6
    endif
    move.b (a0)+,d6
    ;-high * 128 + (B >> 1), the offset negated, and B's lowest bit, the count's first end flag, in C
    asr.l #1,d6
    bcc .far
    OFFCHECK .before
    bra .two
.far
    OFFCHECK .before
    bra .newcount
.last
    add.b d7,d7
    bcc .lastmore
    beq.b .rlast
.last1
    subq.l #1,d5
    bcs .toomuch
    move.b 0(a1,d6.l),(a1)+
    MATCHDONE
    ENDSTUB .rlast,.lastmore,.last1,.short
.short
    moveq.l #1,d0
    bra .exit
.toomuch
    moveq.l #2,d0
    bra .exit
.before
    moveq.l #4,d0
    bra .exit
.literals
    add.b d7,d7
    bcc .litmore
    beq.b .rlit
.lit1
    subq.l #1,d5
    bcs .toomuch
    cmpa.l a2,a0
    bcc .short
    move.b (a0)+,(a1)+
.litdone
    add.b d7,d7
    bcc .last
.new
    add.b d7,d7
    bcc .newhigh
    beq.b .rnew
.high1
    cmpa.l a2,a0
    bcc .short
    ;A high part of 1: the offset is 128 - (B >> 1), so -256 + B halved; B's lowest bit, the count's first end flag, falls in C
    moveq.l #-1,d6
    move.b (a0)+,d6
    asr.l #1,d6
    bcc .near
    cmpa.l a4,a1
    bls .check2
.two
    subq.l #2,d5
    bcs .toomuch
    lea.l 0(a1,d6.l),a5
    move.b (a5)+,(a1)+
    move.b (a5)+,(a1)+
    MATCHDONE
    ENDSTUB .rlit,.litmore,.lit1,.short
    ENDSTUB .rnew,.newhigh,.high1,.short
.check2
    OFFCHECK .before
    bra .two
.litmore
    moveq.l #1,d1
    COUNTSTEP .littail,.lc
;d1 literals, 2 to 15
.litsmall
    sub.l d1,d5
    bcs .toomuch2
    move.l a2,d0
    sub.l a0,d0
    cmp.l d1,d0
    bcs .short2
    add.w d1,d1
    neg.w d1
    jmp .le(pc,d1.w)
    rept 15
    move.b (a0)+,(a1)+
    endr
.le
    add.b d7,d7
    bcc .last
    bra .new
    ENDSTUB .lc,.littail,.litsmall,.short2
.short2
    moveq.l #1,d0
    bra .exit
.toomuch2
    moveq.l #2,d0
    bra .exit
.before2
    moveq.l #4,d0
    bra .exit
.check3
    OFFCHECK .before2
    bra .newcount
.near
    cmpa.l a4,a1
    bls .check3
.newcount
    moveq.l #1,d1
    COUNTSTEP .newtail,.nc
.newsmall
    lea.l 0(a1,d6.l),a5
    addq.l #1,d1
;d1 bytes from a5, 1 to 16
.matchsmall
    sub.l d1,d5
    bcs .toomuch2
    add.w d1,d1
    neg.w d1
    jmp .matchdone(pc,d1.w)
    rept 16
    move.b (a5)+,(a1)+
    endr
.matchdone
    MATCHDONE
    ENDSTUB .nc,.newtail,.newsmall,.short2
.lastmore
    moveq.l #1,d1
    COUNTSTEP .lasttail,.mc
.lastsmall
    lea.l 0(a1,d6.l),a5
    bra .matchsmall
    ENDSTUB .mc,.lasttail,.lastsmall,.short2
    COUNTTAIL .littail,.litsmall,.litbig,.short2
    COUNTTAIL .newtail,.newsmall,.newbig,.short2
    COUNTTAIL .lasttail,.lastsmall,.lastbig,.short2
.h4
    ;Up to 22 data flags in all keep high * 256 inside a longword
    moveq.l #18,d3
.highloop
    add.b d7,d7
    addx.l d1,d1
    ENDFLAG .short2
    dbcs d3,.highloop
    bcc .toolong
    cmpi.l #-257,d1
    bgt .highbyte
    beq .end
    cmpa.l a2,a0
    bcc .short2
    move.l d1,d6
    addq.l #1,d6
    lsl.l #8,d6
    move.b (a0)+,d6
    asr.l #1,d6
    bcc .far
    OFFCHECK .before2
    bra .two
.newbig
    lea.l 0(a1,d6.l),a5
    addq.l #1,d1
    bra .matchbig
.lastbig
    lea.l 0(a1,d6.l),a5
;d1 bytes from a5, 16 or more: as a fill from offset 1, by longwords from 4 or more when a5 and a1 share their parity, else a byte at a time
.matchbig
    sub.l d1,d5
    bcs .toomuch2
    moveq.l #-4,d0
    cmp.l d0,d6
    ble.b .wide
    moveq.l #-1,d0
    cmp.l d0,d6
    bne.b .bytes
    move.b (a5),d0
    move.b d0,d3
    lsl.w #8,d0
    move.b d3,d0
    move.w d0,d3
    swap d0
    move.w d3,d0
    move.l d0,d2
    LONGCOPY d2
    bra .matchdone
.wide
    ifnd CPU020
    move.w a5,d0
    move.w a1,d3
    eor.w d3,d0
    lsr.b #1,d0
    bcs.b .bytes
    endif
    LONGCOPY (a5)+
    bra .matchdone
.bytes
    BYTECOPY (a5)+
    bra .matchdone
.litbig
    sub.l d1,d5
    bcs .toomuch2
    move.l a2,d0
    sub.l a0,d0
    cmp.l d1,d0
    bcs .short2
    ifnd CPU020
    move.w a0,d0
    move.w a1,d3
    eor.w d3,d0
    lsr.b #1,d0
    bcs.b .litbytes
    endif
    LONGCOPY (a0)+
    bra .litdone
    ifnd CPU020
.litbytes
    BYTECOPY (a0)+
    bra .litdone
    endif
.end
    cmpa.l a2,a0
    bne.b .leftover
    tst.l d5
    bne.b .shortdata
    moveq.l #0,d0
    bra.b .exit
.toolong
    moveq.l #3,d0
    bra.b .exit
.leftover
    moveq.l #5,d0
    bra.b .exit
.shortdata
    moveq.l #6,d0
.exit
    movem.l (sp)+,d2-d3/d5-d7/a2-a5
    tst.l d0
    rts
