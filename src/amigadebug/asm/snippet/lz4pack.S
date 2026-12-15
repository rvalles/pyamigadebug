;Data packed as one LZ4 block: greedy, one earlier place a hash slot, the slots 8192 words.
;a0 the data, on an even address when the step is 2; d0 its length, 1 to 32768; a1 room for the block; d1 the most bytes it may take; a2 16 KB for the slots; d2 the step: 1 looks at every place, by longwords on odd addresses, so on a 68020 up; 2 at the even ones.
;Returns d0 the block's length, 0 when d1 bytes may not hold it: a block within 8 bytes of d1 can be refused, and none is ever longer.
;Assembled with -DCPU020 the literals are copied by longwords at any address, for a 68020 up; the block is the same.
;A place is kept as its distance below a3, the first place past the last a match may start at, 12 before the end: a word that is negative while the search goes on, so the step that makes it 0 or more ends the search.
;Two of the ways of LZ4's own packer are kept: 64 misses in a row make every step from there one longer, so data that does not pack is passed over fast; and a match found is carried backwards over the literals before it.
;Throughout: a2 the slots, a3 as said, a4 writes the block, a5 the literals not yet written, a6 the room's end less 8, d2 where a match must end by less 4, d6 the slot mask.
F_DATA = 0
F_END = 4
F_OUT = 8
F_LIMIT = 12
F_STEP = 16
F_FIRST = 18
FRAME = 20
lz4pack:
    movem.l d2-d7/a2-a6,-(sp)
    lea.l -FRAME(sp),sp
    move.l a0,F_DATA(sp)
    move.l a1,F_OUT(sp)
    movea.l a1,a4
    movea.l a0,a5
    lea.l -8(a1,d1.l),a6
    lea.l 0(a0,d0.l),a1
    move.l a1,F_END(sp)
    ;A match ends 5 or more before the end
    subq.l #5,a1
    move.l a1,F_LIMIT(sp)
    move.w d2,F_STEP(sp)
    moveq.l #13,d3
    cmp.l d3,d0
    bcs.w .tail
    ;a3: the step's first multiple past the length less 12
    moveq.l #12,d3
    sub.l d3,d0
    add.w d2,d0
    move.w d2,d3
    neg.w d3
    and.w d3,d0
    lea.l 0(a0,d0.l),a3
    ;Every slot starts at the data's first byte, which is a place before any looked at
    neg.w d0
    move.w d0,d4
    move.w d0,F_FIRST(sp)
    swap d0
    move.w d4,d0
    movea.l a2,a0
    move.w #16384/32-1,d3
.slots
    move.l d0,(a0)+
    move.l d0,(a0)+
    move.l d0,(a0)+
    move.l d0,(a0)+
    move.l d0,(a0)+
    move.l d0,(a0)+
    move.l d0,(a0)+
    move.l d0,(a0)+
    dbra d3,.slots
    move.w #$3ffe,d6
    add.w d2,d4
    bpl.w .tail
    move.l F_LIMIT(sp),d2
    subq.l #4,d2
    move.w F_STEP(sp),d7
.restart
    moveq.l #63,d5
.search
    move.l 0(a3,d4.w),d0
    ;The slot: the low word plus twice the high one, at bits 1 to 13. An eor gave 00000000 and FFFFFFFF, most of a bitplane, the same slot
    move.l d0,d1
    swap d1
    add.w d1,d1
    add.w d0,d1
    and.w d6,d1
    move.w 0(a2,d1.w),d3
    move.w d4,0(a2,d1.w)
    cmp.l 0(a3,d3.w),d0
    beq.b .match
    add.w d7,d4
    dbpl d5,.search
    bpl.w .tail
    move.w F_STEP(sp),d0
    add.w d0,d7
    add.w d0,d4
    bmi.b .restart
    bra.w .tail
.match
    ;d4 the place, d3 the earlier one, 4 bytes alike: forwards by longwords while a whole one may still match
    lea.l 4(a3,d4.w),a0
    lea.l 4(a3,d3.w),a1
.longs
    cmpa.l d2,a0
    bhi.b .last
    cmpm.l (a1)+,(a0)+
    beq.b .longs
    ;The longword that differed: its fourth byte does when its first three do not
    subq.l #4,a0
    subq.l #4,a1
    cmpm.b (a1)+,(a0)+
    bne.b .differs
    cmpm.b (a1)+,(a0)+
    bne.b .differs
    cmpm.b (a1)+,(a0)+
    bne.b .differs
    bra.b .ended
.last
    ;Up to 3 bytes before where a match must end
    move.l d2,d1
    addq.l #4,d1
.lastbyte
    cmpa.l d1,a0
    bcc.b .ended
    cmpm.b (a1)+,(a0)+
    beq.b .lastbyte
.differs
    subq.l #1,a0
.ended
    ;d1 the match's end; then backwards over the bytes before both places while they are alike, down to the literals' start and the data's
    move.l a0,d1
    lea.l 0(a3,d4.w),a0
    sub.w d3,d4
    cmpa.l a5,a0
    bls.b .start
    cmp.w F_FIRST(sp),d3
    beq.b .start
    lea.l 0(a3,d3.w),a1
.back
    move.b -(a0),d0
    cmp.b -(a1),d0
    bne.b .backed
    cmpa.l a5,a0
    bls.b .start
    cmpa.l F_DATA(sp),a1
    bhi.b .back
    bra.b .start
.backed
    addq.l #1,a0
.start
    ;a0 the match's start, d4 its offset: d5 the literals before it, d7 its length less 4
    move.l a0,d5
    sub.l a5,d5
    move.l d1,d7
    sub.l a0,d7
    subq.w #4,d7
    moveq.l #15,d0
    cmp.w d0,d5
    bcc.b .longer
    cmp.w d0,d7
    bcc.b .longer
    ;Both lengths fit the token: the literals and 3 bytes
    move.l a6,d0
    sub.l a4,d0
    cmp.l d5,d0
    blt.w .nofit
    move.w d5,d0
    lsl.b #4,d0
    or.b d7,d0
    move.b d0,(a4)+
    add.w d5,d5
    neg.w d5
    jmp .few(pc,d5.w)
    move.b (a5)+,(a4)+
    move.b (a5)+,(a4)+
    move.b (a5)+,(a4)+
    move.b (a5)+,(a4)+
    move.b (a5)+,(a4)+
    move.b (a5)+,(a4)+
    move.b (a5)+,(a4)+
    move.b (a5)+,(a4)+
    move.b (a5)+,(a4)+
    move.b (a5)+,(a4)+
    move.b (a5)+,(a4)+
    move.b (a5)+,(a4)+
    move.b (a5)+,(a4)+
    move.b (a5)+,(a4)+
.few
    ;The offset, low byte first: a byte pushed is its word's high one
    move.b d4,(a4)+
    move.w d4,-(sp)
    move.b (sp)+,(a4)+
.next
    ;On from the match's end, at the step's next multiple
    movea.l d1,a5
    sub.l a3,d1
    move.w d1,d4
    move.w F_STEP(sp),d7
    move.w d7,d0
    subq.w #1,d0
    add.w d0,d4
    not.w d0
    and.w d0,d4
    bmi.w .restart
    bra.b .tail
.longer
    ;A length past the token: the sequence takes at most the literals, a byte for each 256 of either length, and 7
    moveq.l #0,d0
    move.w d5,d0
    lsr.w #8,d0
    add.w d5,d0
    move.w d7,d3
    lsr.w #8,d3
    add.w d3,d0
    move.l a6,d3
    sub.l a4,d3
    cmp.l d0,d3
    blt.w .nofit
    moveq.l #15,d3
    move.w d5,d0
    cmp.w d3,d0
    bls.b .lltoken
    move.w d3,d0
.lltoken
    lsl.b #4,d0
    move.w d7,d6
    cmp.w d3,d6
    bls.b .mltoken
    move.w d3,d6
.mltoken
    or.b d6,d0
    move.w #$3ffe,d6
    move.b d0,(a4)+
    cmp.w d3,d5
    bcs.b .literals
    move.w d5,d0
    sub.w d3,d0
    bsr.w extend
.literals
    move.w d5,d0
    bsr.w copy
    move.b d4,(a4)+
    move.w d4,-(sp)
    move.b (sp)+,(a4)+
    moveq.l #15,d3
    cmp.w d3,d7
    bcs.b .next
    move.w d7,d0
    sub.w d3,d0
    bsr.w extend
    bra.b .next
.tail
    ;The bytes left are literals, the last 5 always: they, a byte for each 256 of them and 3
    move.l F_END(sp),d5
    sub.l a5,d5
    move.l d5,d0
    lsr.l #8,d0
    add.l d5,d0
    move.l a6,d1
    sub.l a4,d1
    addq.l #5,d1
    cmp.l d0,d1
    blt.b .nofit
    moveq.l #15,d1
    move.w d5,d0
    cmp.w d1,d0
    bls.b .lasttoken
    move.w d1,d0
.lasttoken
    lsl.b #4,d0
    move.b d0,(a4)+
    cmp.w d1,d5
    bcs.b .lastliterals
    move.w d5,d0
    sub.w d1,d0
    bsr.b extend
.lastliterals
    move.w d5,d0
    bsr.b copy
    move.l a4,d0
    sub.l F_OUT(sp),d0
.out
    lea.l FRAME(sp),sp
    movem.l (sp)+,d2-d7/a2-a6
    rts
.nofit
    moveq.l #0,d0
    bra.b .out
;d0.w a length's part past 15, written at a4 as 255s and the rest
extend:
    cmpi.w #255,d0
    bcs.b .rest
    st.b (a4)+
    subi.w #255,d0
    bra.b extend
.rest
    move.b d0,(a4)+
    rts
;d0.w bytes, 0 to 32768, from a5 to a4: the count's low 4 bits by a jump into the 16, then the 16s
copy:
    ifd CPU020
    ;A 68020 moves a longword at any address: the 16s four at a time, then the count's low 4 bits
    move.w d0,d3
    lsr.w #4,d3
    bra.b .longs
.sixteens
    move.l (a5)+,(a4)+
    move.l (a5)+,(a4)+
    move.l (a5)+,(a4)+
    move.l (a5)+,(a4)+
.longs
    dbra d3,.sixteens
    andi.w #15,d0
    bra.b .bytes
.byte
    move.b (a5)+,(a4)+
.bytes
    dbra d0,.byte
    rts
    else
    move.w d0,d3
    lsr.w #4,d3
    andi.w #15,d0
    add.w d0,d0
    neg.w d0
    jmp .enter(pc,d0.w)
.sixteen
    move.b (a5)+,(a4)+
    move.b (a5)+,(a4)+
    move.b (a5)+,(a4)+
    move.b (a5)+,(a4)+
    move.b (a5)+,(a4)+
    move.b (a5)+,(a4)+
    move.b (a5)+,(a4)+
    move.b (a5)+,(a4)+
    move.b (a5)+,(a4)+
    move.b (a5)+,(a4)+
    move.b (a5)+,(a4)+
    move.b (a5)+,(a4)+
    move.b (a5)+,(a4)+
    move.b (a5)+,(a4)+
    move.b (a5)+,(a4)+
    move.b (a5)+,(a4)+
.enter
    dbra d3,.sixteen
    rts
    endif
