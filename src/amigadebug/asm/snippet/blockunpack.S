;A stream blockpack.S makes, unpacked into 512-byte units, then the CRC of them all by the session's own routine. Nothing is written outside the units nor read past the stream's end, whatever the stream holds.
;a0 the stream, of raw, fill, same and rle units (blockpack.S's lz4 class is the host's to unpack and stops this one), d1 its length, a1 the units, d0 how many (1 to 65535), a2 the CRC routine (a0 data, d0 bytes; d0 the CRC; d1/a0/a1 its own).
;Returns d0 the CRC of the units as they stand at the end: a damaged stream stops the unpacking short, and the CRC is then of whatever the units hold. Or 0 where a2 is 0: a stream whose CRC was checked as it crossed the line needs no second.
UNIT = 512
blockunpack:
    movem.l d2-d7/a2-a6,-(sp)
    move.l a2,-(sp)
    move.l d0,-(sp)
    movea.l a1,a3
    movea.l a1,a4
    lea.l 4(a0),a5
    lea.l 0(a0,d1.l),a6
    moveq.l #3,d2
    add.l d0,d2
    andi.w #$fffc,d2
    lea.l 0(a5,d2.l),a0
    move.l d0,d6
    subq.l #1,d6
    ;A stream that ends inside its own classes holds no unit
    cmpa.l a6,a0
    bhi.w .stop
.unit
    move.b (a5)+,d0
    beq.b .raw
    subq.b #1,d0
    beq.b .fill
    subq.b #1,d0
    beq.b .same
    subq.b #1,d0
    beq.w .rle
    bra.w .stop
.raw
    move.l a6,d1
    sub.l a0,d1
    cmpi.l #UNIT,d1
    blt.w .stop
    movea.l a3,a1
    moveq.l #UNIT/32-1,d3
.copy
    move.l (a0)+,(a1)+
    move.l (a0)+,(a1)+
    move.l (a0)+,(a1)+
    move.l (a0)+,(a1)+
    move.l (a0)+,(a1)+
    move.l (a0)+,(a1)+
    move.l (a0)+,(a1)+
    move.l (a0)+,(a1)+
    dbra d3,.copy
    bra.w .next
.fill
    move.l a6,d1
    sub.l a0,d1
    moveq.l #4,d2
    cmp.l d2,d1
    blt.w .stop
    move.l (a0)+,d4
    movea.l a3,a1
    moveq.l #UNIT/32-1,d3
.fills
    move.l d4,(a1)+
    move.l d4,(a1)+
    move.l d4,(a1)+
    move.l d4,(a1)+
    move.l d4,(a1)+
    move.l d4,(a1)+
    move.l d4,(a1)+
    move.l d4,(a1)+
    dbra d3,.fills
    bra.b .next
.same
    cmpa.l a4,a3
    beq.b .stop
    lea.l -UNIT(a3),a2
    movea.l a3,a1
    moveq.l #UNIT/32-1,d3
.again
    move.l (a2)+,(a1)+
    move.l (a2)+,(a1)+
    move.l (a2)+,(a1)+
    move.l (a2)+,(a1)+
    move.l (a2)+,(a1)+
    move.l (a2)+,(a1)+
    move.l (a2)+,(a1)+
    move.l (a2)+,(a1)+
    dbra d3,.again
    bra.b .next
.rle
    movea.l a3,a1
    lea.l UNIT(a3),a2
.control
    cmpa.l a6,a0
    bcc.b .stop
    move.b (a0)+,d0
    ext.w d0
    ext.l d0
    bmi.b .repeat
    ;d0 + 1 bytes as they are, which the stream and the unit must both still hold
    move.l a6,d1
    sub.l a0,d1
    cmp.l d0,d1
    bls.b .stop
    move.l a2,d1
    sub.l a1,d1
    cmp.l d0,d1
    bls.b .stop
.literal
    move.b (a0)+,(a1)+
    dbra d0,.literal
    bra.b .more
.repeat
    cmpi.w #-128,d0
    beq.b .more
    ;The next byte 1 - d0 times
    neg.l d0
    cmpa.l a6,a0
    bcc.b .stop
    move.l a2,d1
    sub.l a1,d1
    cmp.l d0,d1
    bls.b .stop
    move.b (a0)+,d4
.run
    move.b d4,(a1)+
    dbra d0,.run
.more
    cmpa.l a2,a1
    bcs.b .control
    move.l a0,d0
    addq.l #3,d0
    andi.w #$fffc,d0
    movea.l d0,a0
.next
    lea.l UNIT(a3),a3
    dbra d6,.unit
.stop
    move.l (sp)+,d0
    moveq.l #9,d1
    lsl.l d1,d0
    movea.l (sp)+,a2
    movea.l a4,a0
    move.l a2,d1
    beq.b .unchecked
    jsr (a2)
    movem.l (sp)+,d2-d7/a2-a6
    rts
.unchecked
    moveq.l #0,d0
    movem.l (sp)+,d2-d7/a2-a6
    rts
