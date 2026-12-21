;A buffer received packed for floppyxfer's FX_CALLUSR, which calls with a0 the buffer and d0 its size, and itself sends d0 after the call as a long: here what the unpacker answered, 0 where the stream made exactly the buffer.
;Two entries for FX_SETUSR to point at, 4 bytes apart, one for each unpacker of the slots, which takes no CRC of the buffer: the stream's own CRC is the check, or a check after the transfer is.
;With a CRC routine in its slot, the stream must have the CRC the host sent with it before it is unpacked, so the slots hold the unpackers that trust it; with none, the ones no stream can lead astray.
;S when ready for the stream's length: a word, that word complemented, and with a CRC routine the stream's CRC as a long. S again when ready for the stream, and A once it is unpacked.
;T in place of the second S or of the A, the long then meaning nothing: a byte did not come within GAP flips of bit 7 of the beam's line count, two a frame, or the words do not agree, or the length is 0 or more than the room is for, or the stream's CRC is not the one sent.
;The second S is what keeps the stream off the line while the length is looked at: that takes a 68000 longer than a character lasts at SERPER 6, and a host sending both at once lost the stream's first byte at one place in six of the receive loop.
;The receive loop is memrecv.S's: 80 cycles of a 68000 at most from a character's arrival to its clear, of the 140 it lasts at SERPER 6.
GAP = 512
S_UNPACK = 0
S_ROOM = 16
S_MOST = 20
S_CRC = 24
S_TABLE = 28
fxrecv:
    moveq.l #0,d1
    bra.b .enter
    moveq.l #8,d1
.enter
    movem.l d2-d7/a2-a6,-(sp)
    movea.l a0,a3
    move.l d0,d6
    move.w d1,d7
    lea.l slots(pc),a5
    move.l #$DFF018,a1 ;SERDATR
    move.w #$0800,132(a1) ;INTREQ RBF clear
    move.w #$0153,d1 ;'S'
    bsr.w .send
    subq.l #8,sp
    movea.l sp,a0
    moveq.l #4,d0
    tst.l S_CRC(a5)
    beq.b .heads
    moveq.l #8,d0
.heads
    bsr.b .recv
    ;movem leaves the flags as .recv set them, and a4 the stream's CRC where one was sent
    movem.l (sp)+,d4/a4
    beq.b .gaveup
    move.w d4,d5
    not.w d5
    swap d4
    cmp.w d4,d5
    bne.b .gaveup
    moveq.l #0,d5
    move.w d4,d5
    beq.b .gaveup
    cmp.l S_MOST(a5),d5
    bhi.b .gaveup
    move.w #$0153,d1 ;'S'
    bsr.b .send
    movea.l S_ROOM(a5),a0
    move.l d5,d0
    bsr.b .recv
    beq.b .gaveup
    move.l S_CRC(a5),d0
    beq.b .unpack
    movea.l d0,a2
    movea.l S_ROOM(a5),a0
    move.l d5,d0
    jsr (a2)
    cmp.l a4,d0
    bne.b .gaveup
.unpack
    movea.l S_ROOM(a5),a0
    move.l d5,d1
    movea.l a3,a1
    moveq.l #9,d0
    lsr.l d0,d6
    move.l d6,d0
    suba.l a2,a2
    movea.l S_UNPACK+4(a5,d7.w),a3
    movea.l S_TABLE(a5),a4
    movea.l S_UNPACK(a5,d7.w),a6
    jsr (a6)
    move.l d0,d5
    move.w #$0141,d1 ;'A'
    bra.b .answer
.gaveup
    moveq.l #0,d5
    move.w #$0154,d1 ;'T'
.answer
    move.l #$DFF018,a1 ;SERDATR
    bsr.b .send
    move.l d5,d0
    movem.l (sp)+,d2-d7/a2-a6
    rts
;a0 where to, d0 how many, not 0; back with Z set where a byte did not come within GAP flips.
;Two copies, one for each state of the beam's bit 7, so that a flip costs the loop a branch and no register; a character is looked for once more between a flip and its count.
.recv
    move.w #GAP,d3
    move.w d3,d2
.lo
    move.w (a1),d1 ;SERDATR
    add.w d1,d1 ;RBF
    bmi.b .took
    tst.b -18(a1) ;VHPOSR V7
    bpl.b .lo
    move.w (a1),d1 ;SERDATR
    add.w d1,d1 ;RBF
    bmi.b .took
    dbra d2,.hi
    bra.b .late
.hi
    move.w (a1),d1 ;SERDATR
    add.w d1,d1 ;RBF
    bmi.b .took
    tst.b -18(a1) ;VHPOSR V7
    bmi.b .hi
    move.w (a1),d1 ;SERDATR
    add.w d1,d1 ;RBF
    bmi.b .took
    dbra d2,.lo
.late
    moveq.l #0,d0
    rts
.took
    move.w #$0800,132(a1) ;INTREQ RBF clear
    lsr.w #1,d1
    move.b d1,(a0)+
    move.w d3,d2
    subq.l #1,d0
    bne.b .lo
    moveq.l #1,d0
    rts
.send
    btst #13,(a1) ;SERDATR TBE
    beq.b .send
    move.w d1,24(a1) ;SERDAT
    rts
;Two unpackers, each with the memory for its a3; room for a stream and the most bytes it is for; the CRC routine and the first of its tables.
slots:
    dc.l 0,0,0,0,0,0,0,0
