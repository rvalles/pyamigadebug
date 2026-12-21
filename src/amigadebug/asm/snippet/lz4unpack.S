;A chunk of 512-byte units unpacked from one LZ4 block by a decoder that checks every length and offset first, then the CRC of them all by the session's own routine: for a block nothing has vouched for. lz4unpack_unsafe.S is the one for a block that crossed the line checked.
;a0 the block, d1 its length, a1 the units, d0 how many (1 to 65535), a2 the CRC routine (a0 data, d0 bytes; d0 the CRC; d1/a0/a1 its own), or 0 for none.
;Returns d0 the CRC of the units as the block left them: one that is not a block of exactly these units leaves them holding anything, and nothing outside them touched.
;Or where a2 is 0, lz4decode's answer, 0 for a block of exactly these units: for a caller whose check of them comes later, such as a disk write's read-back.
lz4unpack:
    movem.l d2/a3,-(sp)
    movea.l a1,a3
    moveq.l #9,d2
    lsl.l d2,d0
    move.l d0,d2
    exg d0,d1
    bsr.w lz4decode
    move.l a2,d1
    beq.b .unchecked
    movea.l a3,a0
    move.l d2,d0
    jsr (a2)
.unchecked
    movem.l (sp)+,d2/a3
    rts
;One LZ4 block, the bare block format, unpacked with every length and offset checked first, so no stream makes it read or write outside the memory it was given.
;a0 the block, d0 its length; a1 room for the data, d1 the data's length.
;Returns d0 0 when the block makes exactly d1 bytes and ends exactly at its d0th byte, else why not: 1 the block ends inside a sequence, 2 it makes more than d1 bytes, 3 a match's offset is 0 or reaches back before the data, 4 it makes fewer than d1 bytes.
;Flags from d0. d1/a0/a1 are scratch, everything else is kept.
;A sequence whose lengths need no further bytes reads at most 17 bytes of the block and writes at most 32 of the room, so while d7 counts down sequences that both ends have room for, they run with no length checks.
;Throughout: a0 the block, a1 the data, a2 the block's end, a3 the data's start, a4 the room's end, a5 a match's source, a6 .mext, d2 the token's complement, d3 a length, d6 the offset, its high word 0, d7 the sequences left before .fuel looks again.
lz4decode:
    movem.l d2-d7/a2-a6,-(sp)
    movea.l a1,a3
    lea.l 0(a0,d0.l),a2
    lea.l 0(a1,d1.l),a4
    lea.l .mext(pc),a6
    moveq.l #0,d6
    move.l #$f0,d5
    ;Below 64 KB a match's source could wrap, so .fuel never lets the unchecked sequences run
    cmpa.l #$10000,a3
    bcc.b .high
    bset #31,d5
.high
    tst.l d0
    beq.w .short
.refuel
    bsr.w .fuel
    beq.w .slow
.fast
    ;d2 the token's complement, so a count of 0 is the last of the jumps and needs no branch
    moveq.l #-1,d2
    sub.b (a0)+,d2
    move.w d2,d3
    and.w d5,d3
    jmp .lits(pc,d3.w)
    ;16 bytes for each count of literals, from 15 down to 0, which runs on into .off
    cnop 0,16
.lits
    bra.w .lext
    cnop 0,16
.lits14
    rept 6
    move.b (a0)+,(a1)+
    endr
    bra.w .lits8
    cnop 0,16
.lits13
    rept 6
    move.b (a0)+,(a1)+
    endr
    bra.w .lits7
    cnop 0,16
.lits12
    rept 6
    move.b (a0)+,(a1)+
    endr
    bra.w .lits6
    cnop 0,16
.lits11
    rept 6
    move.b (a0)+,(a1)+
    endr
    bra.w .lits5
    cnop 0,16
.lits10
    rept 6
    move.b (a0)+,(a1)+
    endr
    bra.w .lits4
    cnop 0,16
.lits9
    rept 6
    move.b (a0)+,(a1)+
    endr
    bra.w .lits3
    cnop 0,16
.lits8
    rept 6
    move.b (a0)+,(a1)+
    endr
    bra.w .lits2
    cnop 0,16
.lits7
    rept 6
    move.b (a0)+,(a1)+
    endr
    bra.w .lits1
    cnop 0,16
.lits6
    rept 6
    move.b (a0)+,(a1)+
    endr
    bra.w .off
    cnop 0,16
.lits5
    rept 5
    move.b (a0)+,(a1)+
    endr
    bra.w .off
    cnop 0,16
.lits4
    rept 4
    move.b (a0)+,(a1)+
    endr
    bra.w .off
    cnop 0,16
.lits3
    rept 3
    move.b (a0)+,(a1)+
    endr
    bra.w .off
    cnop 0,16
.lits2
    rept 2
    move.b (a0)+,(a1)+
    endr
    bra.w .off
    cnop 0,16
.lits1
    move.b (a0)+,(a1)+
    bra.w .off
    cnop 0,16
.off
    move.b (a0)+,d1
    move.b (a0)+,-(sp)
    move.w (sp)+,d6
    move.b d1,d6
    tst.w d6
    beq.w .badoff
    movea.l a1,a5
    suba.l d6,a5
    ;.fuel lets only a data start at 64 KB or above get here, so this cannot wrap
    cmpa.l a3,a5
    bcs.w .badoff
    ;d3 15 less the match's length code
    moveq.l #15,d3
    and.w d2,d3
    add.w d3,d3
    jmp .mend-38(pc,d3.w)
    ;A length code of 15 lands here, on a 2-byte instruction whatever vasm makes of branches
    jmp (a6)
    rept 18
    move.b (a5)+,(a1)+
    endr
.mend
    dbra d7,.fast
    bra.w .refuel
;Sets d7 and returns nonzero when one or more sequences fit, 0 and d7 -1 when the next must be checked as it goes.
.fuel
    tst.l d5
    bmi.b .nofuel
    move.l a2,d0
    sub.l a0,d0
    move.l a4,d1
    sub.l a1,d1
    cmp.l d0,d1
    bcc.b .fewer
    move.l d1,d0
.fewer
    ;The k-th sequence from here starts within 32k bytes of here and needs up to 32 more, so 2 are to spare
    subq.l #2,d0
    bcs.b .nofuel
    lsr.l #5,d0
    beq.b .nofuel
    ;Kept to a positive word, so dbra and the long subtractions of an extended length agree
    move.l #$7fff,d1
    cmp.l d1,d0
    bls.b .count
    move.l d1,d0
.count
    move.l d0,d7
    subq.l #1,d7
    tst.l d0
    rts
.nofuel
    moveq.l #-1,d7
    moveq.l #0,d0
    rts
.slow
    moveq.l #-1,d2
    sub.b (a0)+,d2
    moveq.l #0,d3
    move.b d2,d3
    lsr.b #4,d3
    beq.b .lext
    subi.l #15,d3
    neg.l d3
    move.l a2,d0
    sub.l a0,d0
;d3 literals, d0 the block's bytes from a0
.slits
    sub.l d3,d0
    bcs.w .short
    move.l a4,d1
    sub.l a1,d1
    cmp.l d3,d1
    bcs.w .over
    tst.l d0
    beq.b .lastlits
    ;Takes from d7 two sequences and one for every 16 literals, 32 bytes each, more than this token, its length bytes and literals use
    move.l d3,d0
    lsr.l #4,d0
    addq.l #2,d0
    sub.l d0,d7
    tst.l d3
    beq.b .nolits
    movea.l a0,a5
    bsr.w .copy
    movea.l a5,a0
.nolits
    tst.l d7
    bpl.w .off
    bsr.w .fuel
    bne.w .off
    ;The offset, and a byte for the next token: the block cannot end after a match
    move.l a2,d0
    sub.l a0,d0
    moveq.l #3,d1
    cmp.l d1,d0
    bcs.w .short
    move.b (a0)+,d1
    move.b (a0)+,-(sp)
    move.w (sp)+,d6
    move.b d1,d6
    tst.w d6
    beq.w .badoff
    move.l a1,d1
    sub.l a3,d1
    cmp.l d6,d1
    bcs.w .badoff
    movea.l a1,a5
    suba.l d6,a5
    moveq.l #15,d3
    and.w d2,d3
    beq.b .mext
    neg.w d3
    addi.w #19,d3
    bra.b .mroom
.lastlits
    tst.l d3
    beq.b .end
    movea.l a0,a5
    bsr.w .copy
    bra.b .end
.lext
    move.l a2,d0
    sub.l a0,d0
    moveq.l #0,d1
    moveq.l #15,d3
.lmore
    subq.l #1,d0
    bcs.w .short
    move.b (a0)+,d1
    add.l d1,d3
    bcs.w .short
    not.b d1
    beq.b .lmore
    bra.w .slits
.mext
    ;a0 past the offset, a byte left for the next token
    moveq.l #15,d3
    move.l a2,d0
    sub.l a0,d0
    subq.l #1,d0
    moveq.l #0,d1
.mmore
    subq.l #1,d0
    bcs.w .short
    move.b (a0)+,d1
    add.l d1,d3
    bcs.w .over
    not.b d1
    beq.b .mmore
    addq.l #4,d3
    bcs.w .over
;d3 bytes of match from a5
.mroom
    move.l a4,d1
    sub.l a1,d1
    cmp.l d3,d1
    bcs.w .over
    ;Takes from d7 a sequence for the match's first 32 bytes and one for every 32 more
    move.l d3,d0
    lsr.l #5,d0
    addq.l #1,d0
    sub.l d0,d7
    moveq.l #3,d1
    cmp.l d1,d6
    bhi.b .far
    beq.b .three
    bsr.w .fill
    bra.b .matched
.three
    bsr.w .bytes
    bra.b .matched
.far
    bsr.w .copy
.matched
    tst.l d7
    bmi.w .refuel
    dbra d7,.fast
    bra.w .refuel
.end
    cmpa.l a4,a1
    bne.b .under
    moveq.l #0,d0
    bra.b .out
.short
    moveq.l #1,d0
    bra.b .out
.over
    moveq.l #2,d0
    bra.b .out
.badoff
    moveq.l #3,d0
    bra.b .out
.under
    moveq.l #4,d0
.out
    movem.l (sp)+,d2-d7/a2-a6
    tst.l d0
    rts
;d3 bytes, 1 or more, from a5 to a1, from low to high, where a5 is 4 or more below a1 or apart from it
.copy
    move.w a1,d1
    move.w a5,d4
    eor.w d1,d4
    btst #0,d4
    bne.b .bytes
    btst #0,d1
    beq.b .even
    move.b (a5)+,(a1)+
    subq.l #1,d3
    beq.b .copied
.even
    moveq.l #31,d4
    and.w d3,d4
    lsr.l #5,d3
    beq.b .longs
    subq.l #1,d3
.blocks
    rept 8
    move.l (a5)+,(a1)+
    endr
    dbra d3,.blocks
    sub.l #$10000,d3
    bcc.b .blocks
.longs
    moveq.l #3,d3
    and.w d4,d3
    lsr.w #2,d4
    add.w d4,d4
    neg.w d4
    jmp .tail(pc,d4.w)
    rept 7
    move.l (a5)+,(a1)+
    endr
.tail
    add.w d3,d3
    neg.w d3
    jmp .copied(pc,d3.w)
    rept 3
    move.b (a5)+,(a1)+
    endr
.copied
    rts
;d3 bytes, 1 or more, from a5 to a1 a byte at a time, so a5 may be any distance below a1
.bytes
    moveq.l #15,d4
    and.w d3,d4
    lsr.l #4,d3
    beq.b .bytetail
    subq.l #1,d3
.byteblocks
    rept 16
    move.b (a5)+,(a1)+
    endr
    dbra d3,.byteblocks
    sub.l #$10000,d3
    bcc.b .byteblocks
.bytetail
    add.w d4,d4
    neg.w d4
    jmp .bytesdone(pc,d4.w)
    rept 15
    move.b (a5)+,(a1)+
    endr
.bytesdone
    rts
;d3 bytes, 1 or more, repeating the 1 or 2 bytes below a1, with a5 that far below
.fill
    move.w a1,d1
    btst #0,d1
    beq.b .filleven
    move.b (a5)+,(a1)+
    subq.l #1,d3
.filleven
    move.l a1,d1
    sub.l a5,d1
    subq.w #1,d1
    bne.b .fillpair
    move.b -1(a1),d4
    move.w d4,d1
    lsl.w #8,d4
    move.b d1,d4
    bra.b .fillword
.fillpair
    move.w -2(a1),d4
.fillword
    move.w d4,d1
    swap d4
    move.w d1,d4
    moveq.l #31,d1
    and.w d3,d1
    lsr.l #5,d3
    beq.b .filllongs
    subq.l #1,d3
.fillblocks
    rept 8
    move.l d4,(a1)+
    endr
    dbra d3,.fillblocks
    sub.l #$10000,d3
    bcc.b .fillblocks
.filllongs
    moveq.l #3,d3
    and.w d1,d3
    lsr.w #2,d1
    add.w d1,d1
    neg.w d1
    jmp .filltail(pc,d1.w)
    rept 7
    move.l d4,(a1)+
    endr
.filltail
    bra.b .fillnext
.fillbyte
    rol.l #8,d4
    move.b d4,(a1)+
.fillnext
    dbra d3,.fillbyte
    rts
