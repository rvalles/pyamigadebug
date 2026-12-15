;A buffer sent for floppyxfer's FX_CALLUSR, which calls with a0 the buffer and d0 its size, and itself sends d0 after the call as a long: here the CRC-32 the send loop took of what it sent.
;Two entries for FX_SETUSR to point at: fxsend sends the buffer as it lies, fxsend+PACKED packed by blockpack.o with its cruncher.
;The answer is a word, the length of blockpack.o's stream or 0 where the buffer follows, then the stream or the buffer.
;Only whole 512-byte units go packed, and no more of them than the room is for; a buffer that is neither, or that packs no shorter, goes as it lies.
;The slots at the end are the host's to fill before it places this.
;The send loop is memsend.S's: 124 clocks a byte on a 68000, under the 140 a character takes at SERPER 6.
PACKED = 4
S_PACK = 0
S_CRUNCH = 4
S_SLOTS = 8
S_STEP = 12
S_ROOM = 16
S_MOST = 20
S_CRC = 24
S_TABLE = 28
fxsend:
    moveq.l #0,d1
    bra.b .enter
    moveq.l #1,d1
.enter
    movem.l d2-d7/a2-a6,-(sp)
    move.l a0,d7
    move.l d0,d6
    lea.l slots(pc),a5
    moveq.l #0,d4
    tst.b d1
    beq.b .lies
    cmp.l S_MOST(a5),d6
    bhi.b .lies
    move.w d6,d1
    andi.w #$01ff,d1
    bne.b .lies
    moveq.l #9,d1
    lsr.l d1,d0
    beq.b .lies
    movea.l S_ROOM(a5),a1
    moveq.l #0,d2
    movea.l S_CRC(a5),a2
    movea.l S_CRUNCH(a5),a3
    movea.l S_SLOTS(a5),a4
    move.l S_STEP(a5),d3
    movea.l S_PACK(a5),a6
    jsr (a6)
    move.l d0,d4
    beq.b .lies
    movea.l S_ROOM(a5),a0
    bra.b .head
.lies
    movea.l d7,a0
    move.l d6,d0
.head
    move.l #$DFF018,a1 ;SERDATR
    move.w #$0100,d1
    move.w d4,d2
    lsr.w #8,d2
    move.b d2,d1
    bsr.b .send
    move.b d4,d1
    bsr.b .send
    movea.l S_TABLE(a5),a2
    moveq.l #-1,d5
    ;An empty buffer sends nothing: dbra would count it as 4 GB
    tst.l d0
    beq.b .trailer
    subq.l #1,d0 ;dbra setup
    bra.b .loop
.oloop
    swap d0
.loop
    btst #13,(a1) ;SERDATR TBE
    beq.b .loop
    move.b (a0)+,d1
    move.w d1,24(a1) ;SERDAT
    rol.l #8,d5
    moveq.l #0,d3
    move.b d1,d3
    eor.b d5,d3
    clr.b d5
    add.w d3,d3
    add.w d3,d3
    move.l 0(a2,d3.w),d3
    eor.l d3,d5
    dbra d0,.loop
    swap d0
    dbra d0,.oloop
.trailer
    ror.w #8,d5
    swap d5
    ror.w #8,d5
    not.l d5
    move.l d5,d0
    movem.l (sp)+,d2-d7/a2-a6
    rts
.send
    btst #13,(a1) ;SERDATR TBE
    beq.b .send
    move.w d1,24(a1) ;SERDAT
    rts
;blockpack.o, its cruncher, the cruncher's slots and step, room for the stream, the most bytes that room is for, the CRC routine, the first of its tables.
slots:
    dc.l 0,0,0,0,0,0,0,0
