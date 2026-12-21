;A chunk of 512-byte units packed for the serial line, behind the CRC of the whole chunk by the session's own routine. blockpack.py mirrors it.
;a0 the units, d0 how many (1 to 65535), a1 room for 4 + the count rounded up to a longword + 512 a unit, d2 bit 0 set to try ByteRun1 and bit 1 to leave out the CRC (0 in its place), a2 the CRC routine (a0 data, d0 bytes; d0 the CRC; d1/a0/a1 its own).
;a3 a cruncher or 0 (lz4pack.S's registers: a0 data, d0 bytes, a1 room, d1 the most it may take, a2 its slots, d2 its step; d0 the block's length or 0), a4 its slots, d3 its step.
;Returns d0 the stream's length: the CRC, a class byte a unit (0 raw, 1 fill, 2 same, 3 rle, 4 lz4) padded with zeros to a longword, then each payload padded with zeros to a longword. d0 0 when the stream would be no shorter than the units, d1 then the CRC: the units go as they lie.
;Payloads: raw the unit's bytes, fill the longword it repeats, same nothing (the unit before it again), rle ByteRun1 to the unit's end, kept only at 508 bytes or fewer.
;lz4: the units from this one to the chunk's end as the cruncher's one block, unpadded and the stream's last bytes; the classes after it are 0 and stand for nothing.
UNIT = 512
P_CRUNCH = 0
P_SLOTS = 4
P_STEP = 8
blockpack:
    movem.l d2-d7/a2-a6,-(sp)
    move.w d3,-(sp)
    move.l a4,-(sp)
    move.l a3,-(sp)
    movea.l a0,a3
    movea.l a1,a4
    move.l d0,d6
    ;Bit 0 alone: bit 1 is set while the unit before is one longword throughout, d4 that longword
    moveq.l #1,d5
    and.l d2,d5
    moveq.l #9,d1
    lsl.l d1,d0
;Left out where the line's own CRC vouches for the stream: that pass is the most of a chunk's work.
    btst #1,d2
    bne.b .nocrc
    jsr (a2)
    bra.b .crc
.nocrc
    moveq.l #0,d0
.crc
    move.l d0,(a4)
    lea.l 4(a4),a5
    moveq.l #3,d0
    add.l d6,d0
    andi.w #$fffc,d0
    lea.l 0(a5,d0.l),a6
    ;The classes' padding, which the classes then overwrite where they reach
    clr.l -4(a6)
    ;The first unit has none before it
    movea.l a3,a2
    ;Raw units from d2 on are copied out only once a later unit packs, so a chunk where none does costs no copying
    move.l a3,d2
    subq.l #1,d6
.unit
    movea.l a3,a0
    move.l (a0)+,d1
    btst.l #1,d5
    beq.b .before
    cmp.l d4,d1
    bne.b .fill
    ;The unit before is d4 throughout, so this one is the same exactly when it is too: one read a longword, where comparing the two units takes two
    moveq.l #UNIT/4-2,d3
.uniform
    cmp.l (a0)+,d4
    dbne d3,.uniform
    bne.b .mixed
    moveq.l #2,d0
    bra.b .packed
.before
    cmpa.l a2,a3
    beq.b .fill
    lea.l -UNIT(a3),a1
    cmp.l (a1)+,d1
    bne.b .fill
    moveq.l #UNIT/4-2,d3
.same
    cmpm.l (a0)+,(a1)+
    dbne d3,.same
    bne.b .fill
    moveq.l #2,d0
    bra.b .packed
.fill
    lea.l 4(a3),a0
    move.l d1,d4
    moveq.l #UNIT/4-2,d3
.fills
    cmp.l (a0)+,d4
    dbne d3,.fills
    bne.b .mixed
    bset.l #1,d5
    moveq.l #1,d0
.packed
    cmpa.l d2,a3
    beq.b .flushed
    bsr.w .flush
.flushed
    cmpi.b #1,d0
    bne.b .packedunit
    move.l d4,(a6)+
    bra.b .packedunit
.mixed
    bclr.l #1,d5
    ;A cruncher is tried once a chunk, at its first unit that neither repeats nor fills: no raw unit waits then. At most 64 units, its 32768 bytes
    move.l P_CRUNCH(sp),d0
    beq.b .plain
    clr.l P_CRUNCH(sp)
    cmpi.w #63,d6
    bhi.b .plain
    movem.l d2/a2/a5,-(sp)
    movea.l d0,a5
    moveq.l #0,d0
    move.w d6,d0
    addq.l #1,d0
    moveq.l #9,d1
    lsl.l d1,d0
    ;Its room: what leaves the stream shorter than the units
    move.l a3,d1
    sub.l a2,d1
    add.l d0,d1
    sub.l a6,d1
    add.l a4,d1
    subq.l #1,d1
    movea.l a3,a0
    movea.l a6,a1
    movea.l 12+P_SLOTS(sp),a2
    move.w 12+P_STEP(sp),d2
    jsr (a5)
    movem.l (sp)+,d2/a2/a5
    tst.l d0
    beq.b .plain
    adda.l d0,a6
    moveq.l #4,d0
    move.b d0,(a5)+
    bra.b .cleared
.clear
    clr.b (a5)+
.cleared
    dbra d6,.clear
    move.l a6,d0
    sub.l a4,d0
    bra.w .out
.plain
    btst.l #0,d5
    beq.b .raw
    ;Counted first and written only when it wins, so a unit with no runs costs the scan and not the copy as well
    moveq.l #0,d7
    bsr.w rle
    cmpi.w #UNIT-4,d0
    bhi.b .raw
    cmpa.l d2,a3
    beq.b .written
    bsr.w .flush
.written
    moveq.l #1,d7
    bsr.w rle
    adda.w d0,a6
.pad
    move.w a6,d0
    andi.w #3,d0
    beq.b .padded
    clr.b (a6)+
    bra.b .pad
.padded
    moveq.l #3,d0
.packedunit
    lea.l UNIT(a3),a0
    move.l a0,d2
    bra.b .classed
.raw
    moveq.l #0,d0
.classed
    move.b d0,(a5)+
    lea.l UNIT(a3),a3
    dbra d6,.unit
    cmpa.l d2,a2
    beq.b .none
    bsr.w .flush
    move.l a6,d0
    sub.l a4,d0
    move.l a3,d1
    sub.l a2,d1
    cmp.l d1,d0
    bcs.b .out
.none
    moveq.l #0,d0
    move.l (a4),d1
.out
    lea.l 10(sp),sp
    movem.l (sp)+,d2-d7/a2-a6
    rts
;The raw units from d2 up to a3 copied out at a6.
.flush
    movea.l d2,a0
    bra.b .more
.another
    moveq.l #UNIT/32-1,d3
.copy
    move.l (a0)+,(a6)+
    move.l (a0)+,(a6)+
    move.l (a0)+,(a6)+
    move.l (a0)+,(a6)+
    move.l (a0)+,(a6)+
    move.l (a0)+,(a6)+
    move.l (a0)+,(a6)+
    move.l (a0)+,(a6)+
    dbra d3,.copy
.more
    cmpa.l a3,a0
    bcs.b .another
    rts
;ByteRun1 of the unit at a3: runs of 3 to 128 as 1 - length and the byte, the bytes between as their count - 1 and themselves, in pieces of up to 128. Written at a6 when d7 is set, else only counted; d0 the length either way.
;A run of 3 or more holds two equal bytes at an even distance from where the scan began, so the scan compares every other pair only: 13 clocks a byte on a 68000.
rle:
    movem.l d1-d4/a0-a2,-(sp)
    movea.l a3,a0
    movea.l a3,a2
    movea.l a6,a1
    move.l a3,d1
    addi.l #UNIT,d1
    moveq.l #0,d2
.scan
    move.l d1,d3
    sub.l a0,d3
    lsr.w #1,d3
    beq.b .tail
    subq.w #1,d3
.pair
    move.b (a0)+,d0
    cmp.b (a0)+,d0
    dbeq d3,.pair
    bne.b .tail
    ;A pair: its run starts there, or a byte before when that byte is the same and not before the bytes waiting, since the pair before it was looked at
    subq.l #2,a0
    cmpa.l a2,a0
    beq.b .run
    cmp.b -1(a0),d0
    bne.b .run
    subq.l #1,a0
.run
    move.l a0,d4
    move.l d1,d3
    sub.l a0,d3
    cmpi.w #128,d3
    bls.b .capped
    move.w #128,d3
.capped
    subq.w #1,d3
.same
    cmp.b (a0)+,d0
    dbne d3,.same
    beq.b .counted
    subq.l #1,a0
.counted
    move.l a0,d3
    sub.l d4,d3
    cmpi.w #3,d3
    bcs.b .scan
    bsr.b .literals
    addq.w #2,d2
    tst.w d7
    beq.b .after
    ;a2 is at the run now: 1 - its length
    move.l a2,d4
    sub.l a0,d4
    addq.w #1,d4
    move.b d4,(a1)+
    move.b d0,(a1)+
.after
    movea.l a0,a2
    bra.b .scan
.tail
    move.l d1,d4
    bsr.b .literals
    move.l d2,d0
    movem.l (sp)+,d1-d4/a0-a2
    rts
;The bytes from a2 to d4 in pieces of up to 128, a2 left at d4; d0 kept.
.literals
    move.l d4,d3
    sub.l a2,d3
    beq.b .none
.piece
    move.w #128,d4
    cmp.w d4,d3
    bcc.b .full
    move.w d3,d4
.full
    sub.w d4,d3
    add.w d4,d2
    addq.w #1,d2
    tst.w d7
    beq.b .skip
    subq.w #1,d4
    move.b d4,(a1)+
.copy
    move.b (a2)+,(a1)+
    dbra d4,.copy
    bra.b .more
.skip
    adda.w d4,a2
.more
    tst.w d3
    bne.b .piece
.none
    rts
