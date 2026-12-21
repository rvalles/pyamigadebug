;An inflater written from RFC 1951 (deflate) and RFC 1952 (gzip), for a gzipped kickstart image: one member, inflated whole into a buffer its trailer sizes.
;Stored, fixed and dynamic blocks. A code of at most LOOKBITS bits decodes by one table lookup. A longer one is read a bit at a time until it is below the limit of its length's codes.
;A lookup entry is symbol<<16 plus length, so lsr.l by the entry itself drops the code's bits: a shift count is taken mod 64.
;Throughout: a0 reads the input and INF_INEND is its end, a2 writes the output, a3 is its start and a4 its end, a6 is the work area, d6 holds the bits least significant first and d7 counts them, d5 counts the zero bytes read past the end. a5 is left alone.
;a0 = a gzip file's bytes, d0 = its size; d0 = the size its trailer says it inflates to, its last longword read little-endian.
gzipsize:
    move.l a0,-(sp)
    lea.l -4(a0,d0.l),a0
    bsr.b le32
    movea.l (sp)+,a0
    rts
;a0 = four bytes on any address; d0 = them as a little-endian longword.
le32:
    move.l d1,-(sp)
    moveq.l #4-1,d1
    moveq.l #0,d0
    addq.l #4,a0
.byte
    lsl.l #8,d0
    move.b -(a0),d0
    dbra d1,.byte
    move.l (sp)+,d1
    rts
;a0 = the gzip file's bytes, d0 = its size, a1 = room for what it inflates to, d1 = that size, a2 = the four CRC-32 tables, or 0 to leave the trailer's CRC unchecked.
;d0 = 0 when the stream inflated to exactly d1 bytes whose CRC-32 is the trailer's, else -1 and a0 = why not.
gunzip:
    movem.l d1-d7/a1-a6,-(sp)
    lea.l g_inflate(a5),a6
    movea.l a1,a3
    lea.l 0(a1,d1.l),a4
    move.l a2,-(sp)
    lea.l 0(a0,d0.l),a1
    cmpi.l #18,d0
    blo .notgzip
    cmpi.b #$1F,(a0)
    bne .notgzip
    cmpi.b #$8B,1(a0)
    bne .notgzip
    cmpi.b #8,2(a0)
    bne .notgzip
    move.b 3(a0),d2
    move.b d2,d0
    andi.b #$E0,d0
    bne .notgzip
    lea.l 10(a0),a2
    btst.l #2,d2
    beq.b .noextra
    moveq.l #0,d0
    move.b 1(a2),d0
    lsl.w #8,d0
    move.b (a2),d0
    lea.l 2(a2,d0.l),a2
.noextra
    btst.l #3,d2
    beq.b .noname
.name
    cmpa.l a1,a2
    bhs .notgzip
    tst.b (a2)+
    bne.b .name
.noname
    btst.l #4,d2
    beq.b .nocomment
.comment
    cmpa.l a1,a2
    bhs .notgzip
    tst.b (a2)+
    bne.b .comment
.nocomment
    btst.l #1,d2
    beq.b .nohcrc
    addq.l #2,a2
.nohcrc
    lea.l -8(a1),a1
    cmpa.l a1,a2
    bhi .notgzip
    move.l a1,INF_INEND(a6)
    movea.l a2,a0
    movea.l a3,a2
    moveq.l #0,d5
    moveq.l #0,d6
    moveq.l #0,d7
.block
    moveq.l #1,d1
    bsr getbits
    move.w d0,d4
    moveq.l #2,d1
    bsr getbits
    tst.w d0
    beq .stored
    cmpi.w #1,d0
    beq .fixed
    cmpi.w #2,d0
    beq .dynamic
    lea.l badblockmsg(pc),a0
    bra .fail
.blockdone
    tst.l d0
    bmi .fail
    tst.w d4
    beq.b .block
    moveq.l #0,d0
    move.w d7,d0
    lsr.w #3,d0
    cmp.l d5,d0
    bhs.b .ended
    lea.l ranoutmsg2(pc),a0
    bra .fail
.ended
    cmpa.l a4,a2
    beq.b .sized
    lea.l shortmsg2(pc),a0
    bra .fail
.sized
    tst.l (sp)
    beq.b .good
    movea.l a3,a0
    move.l a4,d0
    sub.l a3,d0
    moveq.l #0,d1
    movea.l (sp),a1
    bsr crc32sliced
    move.l d0,d2
    movea.l INF_INEND(a6),a0
    bsr le32
    cmp.l d0,d2
    beq.b .good
    lea.l badcrcmsg(pc),a0
    bra.b .fail
.good
    addq.l #4,sp
    moveq.l #0,d0
    movem.l (sp)+,d1-d7/a1-a6
    rts
.notgzip
    lea.l notgzipmsg(pc),a0
.fail
    addq.l #4,sp
    moveq.l #-1,d0
    movem.l (sp)+,d1-d7/a1-a6
    rts
.stored
    move.w d7,d1
    andi.w #7,d1
    lsr.l d1,d6
    sub.w d1,d7
    moveq.l #16,d1
    bsr getbits
    move.l d0,d2
    moveq.l #16,d1
    bsr getbits
    not.w d0
    cmp.w d0,d2
    beq.b .length
    lea.l badstoredmsg(pc),a0
    moveq.l #-1,d0
    bra .blockdone
.length
    move.l a2,d0
    add.l d2,d0
    cmp.l a4,d0
    bls.b .bufferedin
    lea.l overflowmsg(pc),a0
    moveq.l #-1,d0
    bra .blockdone
;The bit buffer holds whole bytes now; they go first, and the rest comes straight from the input.
.buffered
    move.b d6,(a2)+
    lsr.l #8,d6
    subq.w #8,d7
    subq.l #1,d2
.bufferedin
    tst.l d2
    beq.b .copied
    cmpi.w #8,d7
    bhs.b .buffered
    move.l INF_INEND(a6),d0
    sub.l a0,d0
    cmp.l d2,d0
    bhs.b .copyin
    lea.l ranoutmsg2(pc),a0
    moveq.l #-1,d0
    bra .blockdone
.copy
    move.b (a0)+,(a2)+
.copyin
    dbra d2,.copy
.copied
    moveq.l #0,d0
    bra .blockdone
.fixed
    lea.l INF_LENGTHS(a6),a1
    move.w #144-1,d0
.l8
    move.b #8,(a1)+
    dbra d0,.l8
    moveq.l #112-1,d0
.l9
    move.b #9,(a1)+
    dbra d0,.l9
    moveq.l #24-1,d0
.l7
    move.b #7,(a1)+
    dbra d0,.l7
    moveq.l #8-1,d0
.l8b
    move.b #8,(a1)+
    dbra d0,.l8b
    moveq.l #32-1,d0
.l5
    move.b #5,(a1)+
    dbra d0,.l5
    move.l a3,-(sp)
    lea.l INF_LENGTHS(a6),a1
    move.w #288,d0
    lea.l INF_LITLEN(a6),a3
    bsr makecode
    lea.l INF_LENGTHS+288(a6),a1
    moveq.l #32,d0
    lea.l INF_DIST(a6),a3
    bsr makecode
    movea.l (sp)+,a3
    bsr blockdata
    bra .blockdone
.dynamic
    bsr dynheader
    tst.l d0
    bmi .blockdone
    bsr blockdata
    bra .blockdone
;Fills the bit buffer to at least 25 bits a byte at a time; past the input's end it shifts in zeros and counts them in d5.
refill:
    cmpi.w #24,d7
    bhi.b .full
    moveq.l #0,d0
    cmpa.l INF_INEND(a6),a0
    bhs.b .past
    move.b (a0)+,d0
    bra.b .in
.past
    addq.l #1,d5
.in
    lsl.l d7,d0
    or.l d0,d6
    addq.w #8,d7
    bra.b refill
.full
    rts
;d1 = how many bits, at most 16; d0 = them.
getbits:
    bsr.b refill
    moveq.l #1,d0
    lsl.l d1,d0
    subq.l #1,d0
    and.l d6,d0
    lsr.l d1,d6
    sub.w d1,d7
    rts
;a1 = a code makecode made; d0 = the next symbol, its bits taken from the buffer, or -1 when they are no code, with the flags of tst.l d0.
;d0 gathers the bits, the first most significant, and d1 is twice their count: they are a code of that length exactly when d0 is below the length's limit, its symbol sorted at d0 plus the length's bias.
;The count drops before lsr because subq sets X too, and roxl takes the bit from X.
nextsymbol:
    move.l d1,-(sp)
    bsr.b refill
    moveq.l #0,d0
    moveq.l #2,d1
.bit
    subq.w #1,d7
    lsr.l #1,d6
    roxl.w #1,d0
    cmp.w HUF_LIMIT(a1,d1.w),d0
    blo.b .found
    addq.w #2,d1
    cmpi.w #2*15,d1
    bls.b .bit
    moveq.l #-1,d0
    bra.b .done
.found
    add.w HUF_BIAS(a1,d1.w),d0
    add.w d0,d0
    move.w HUF_SORTED(a1,d0.w),d0
.done
    move.l (sp)+,d1
    tst.l d0
    rts
;a1 = a code length per symbol, 0 for one not used; d0.w = how many symbols; a3 = the code to build, by RFC 1951 3.2.2's three steps. Every register is kept.
;A set asking for more codes than exist, a length's limit past 1<<length, gets every limit 0 and an empty table, so every lookup fails.
makecode:
    movem.l d0-d7/a0-a2,-(sp)
    lea.l INF_COUNT(a6),a0
    moveq.l #2*16/4-1,d1
.clearcount
    clr.l (a0)+
    dbra d1,.clearcount
;Step 1, bl_count: a0 = the counts, d7 = how many symbols; the unused ones count at length 0, which nothing reads.
    lea.l INF_COUNT(a6),a0
    movea.l a1,a2
    move.w d0,d7
    move.w d7,d2
    moveq.l #0,d1
    bra.b .countin
.count
    move.b (a2)+,d1
    add.w d1,d1
    addq.w #1,0(a0,d1.w)
.countin
    dbra d2,.count
    lea.l HUF_LOOK(a3),a2
    move.w #(1<<LOOKBITS)-1,d1
.clearlook
    clr.l (a2)+
    dbra d1,.clearlook
;Step 2, next_code: d1 = the length's first code and then its limit, d2 = where its symbols start in the sorted list, d3 = 1<<length, d4 = twice the length.
    moveq.l #0,d1
    moveq.l #0,d2
    moveq.l #2,d3
    moveq.l #2,d4
    moveq.l #0,d5
.length
    move.w 0(a0,d4.w),d5
    move.w d1,INF_NEXTCODE-INF_COUNT(a0,d4.w)
    move.w d2,d6
    sub.w d1,d6
    move.w d6,HUF_BIAS(a3,d4.w)
    add.w d5,d2
    add.l d5,d1
    move.w d1,HUF_LIMIT(a3,d4.w)
    cmp.l d3,d1
    bhi.b .over
    add.l d1,d1
    add.l d3,d3
    addq.w #2,d4
    cmpi.w #2*15,d4
    bls.b .length
;Step 3: each used symbol in order, d1, takes its length's next code, d2, and is sorted at that code plus the length's bias; d4 = twice the length, then the length.
;A code of at most LOOKBITS bits fills every table slot whose low bits are the code reversed, first bit lowest as the buffer holds it: d3 = the slot's offset, d6 = the step between slots, d5 = the entry.
    lea.l HUF_LOOK(a3),a2
    moveq.l #0,d1
    moveq.l #0,d4
    bra.b .symbolin
.symbol
    move.b (a1)+,d4
    beq.b .next
    add.w d4,d4
    move.w INF_NEXTCODE-INF_COUNT(a0,d4.w),d2
    addq.w #1,INF_NEXTCODE-INF_COUNT(a0,d4.w)
    move.w d2,d3
    add.w HUF_BIAS(a3,d4.w),d3
    add.w d3,d3
    move.w d1,HUF_SORTED(a3,d3.w)
    lsr.w #1,d4
    cmpi.w #LOOKBITS,d4
    bhi.b .next
    moveq.l #0,d3
    move.w d4,d5
    subq.w #1,d5
.reverse
    lsr.w #1,d2
    roxl.w #1,d3
    dbra d5,.reverse
    add.w d3,d3
    add.w d3,d3
    moveq.l #4,d6
    lsl.w d4,d6
    move.l d1,d5
    swap d5
    move.w d4,d5
.slot
    move.l d5,0(a2,d3.w)
    add.w d6,d3
    cmpi.w #4<<LOOKBITS,d3
    blo.b .slot
.next
    addq.w #1,d1
.symbolin
    dbra d7,.symbol
    bra.b .done
.over
    lea.l HUF_LIMIT(a3),a0
    moveq.l #2*16/4-1,d1
.nolimit
    clr.l (a0)+
    dbra d1,.nolimit
.done
    movem.l (sp)+,d0-d7/a0-a2
    rts
;A dynamic block's header, RFC 1951 3.2.7: its counts, the code length code, and the literal/length and distance code lengths, which the two codes are built from.
;d0 = 0 with the bit buffer at the block's first data bit, or -1 and a0 = badlengthsmsg.
;d2 = how many literal/length lengths, d4 = how many lengths in all, d3 = how many read, a3 = where the next goes, a1 = the code length code.
dynheader:
    movem.l d1-d4/a1/a3,-(sp)
    moveq.l #5,d1
    bsr getbits
;HLIT's five bits reach 288 codes, past the 286 that 3.2.7 allows; HDIST's and HCLEN's cannot leave their ranges.
    cmpi.w #286-257,d0
    bhi .bad
    move.w #257,d2
    add.w d0,d2
    moveq.l #5,d1
    bsr getbits
    move.w d0,d4
    addq.w #1,d4
    add.w d2,d4
    lea.l INF_LENGTHS(a6),a3
    moveq.l #19-1,d0
.clear
    clr.b (a3)+
    dbra d0,.clear
    moveq.l #4,d1
    bsr getbits
    move.w d0,d3
    addq.w #4-1,d3
    lea.l clorder(pc),a1
    lea.l INF_LENGTHS(a6),a3
;d1 is 3 from the moveq, so the order's byte makes all of its word.
.order
    moveq.l #3,d1
    bsr getbits
    move.b (a1)+,d1
    move.b d0,0(a3,d1.w)
    dbra d3,.order
    lea.l INF_LENGTHS(a6),a1
    moveq.l #19,d0
    lea.l INF_CODELEN(a6),a3
    bsr makecode
    movea.l a3,a1
    lea.l INF_LENGTHS(a6),a3
    moveq.l #0,d3
.length
    bsr lookupsymbol
    bmi.b .bad
    cmpi.w #16,d0
    bhs.b .repeat
    move.b d0,(a3)+
    addq.w #1,d3
.next
    cmp.w d4,d3
    blo.b .length
    lea.l INF_LENGTHS(a6),a1
    move.w d2,d0
    lea.l INF_LITLEN(a6),a3
    bsr makecode
    adda.w d2,a1
    move.w d4,d0
    sub.w d2,d0
    lea.l INF_DIST(a6),a3
    bsr makecode
    moveq.l #0,d0
    movem.l (sp)+,d1-d4/a1/a3
    rts
;16 repeats the previous length 3 to 6 times, 17 a zero 3 to 10 times, 18 a zero 11 to 138 times; d0 = how many, d1 = the length.
.repeat
    beq.b .previous
    cmpi.w #17,d0
    bne.b .zeros18
    moveq.l #3,d1
    bsr getbits
    addq.w #3,d0
    bra.b .zeros
.zeros18
    moveq.l #7,d1
    bsr getbits
    addi.w #11,d0
.zeros
    moveq.l #0,d1
    bra.b .run
.previous
    tst.w d3
    beq.b .bad
    moveq.l #2,d1
    bsr getbits
    addq.w #3,d0
    move.b -1(a3),d1
.run
    add.w d0,d3
    cmp.w d4,d3
    bhi.b .bad
    subq.w #1,d0
.copy
    move.b d1,(a3)+
    dbra d0,.copy
    bra.b .next
.bad
    lea.l badlengthsmsg(pc),a0
    moveq.l #-1,d0
    movem.l (sp)+,d1-d4/a1/a3
    rts
;A fixed or dynamic block's data, RFC 1951 3.2.5, through its end-of-block symbol, by the codes at INF_LITLEN and INF_DIST; d0 = 0, or -1 and a0 = why not.
;a1 = the literal/length code's first-level table, borrowed in a match; a5 = the input's end less 3; d3 = 256, the first non-literal; d4 = the first-level index mask; d2 = a copy's length.
;A lookup needs LOOKBITS bits in the buffer; below that, at 8 or fewer, three bytes fit and come in at once while the input has three left, and refill feeds the last.
blockdata:
    movem.l d1-d4/a1/a5,-(sp)
    lea.l INF_LITLEN+HUF_LOOK(a6),a1
    movea.l INF_INEND(a6),a5
    subq.l #3,a5
    move.w #256,d3
    move.w #(1<<LOOKBITS)-1,d4
.symbol
    cmpi.w #LOOKBITS,d7
    blo.b .topup
.look
    move.w d6,d0
    and.w d4,d0
    add.w d0,d0
    add.w d0,d0
    move.l 0(a1,d0.w),d0
    beq.b .long
    lsr.l d0,d6
    sub.w d0,d7
    swap d0
.decoded
    cmp.w d3,d0
    bhs.b .notliteral
    cmpa.l a4,a2
    bhs .overflow
    move.b d0,(a2)+
    cmpi.w #LOOKBITS,d7
    bhs.b .look
;A byte pushed on the stack is its word's high byte, so the word popped is the second byte above the first.
.topup
    cmpa.l a5,a0
    bhi.b .near
    moveq.l #0,d0
    move.b 2(a0),d0
    swap d0
    move.b 1(a0),-(sp)
    move.w (sp)+,d0
    move.b (a0),d0
    addq.l #3,a0
    lsl.l d7,d0
    or.l d0,d6
    addi.w #24,d7
    bra.b .look
.near
    bsr refill
    bra.b .look
.long
    lea.l -HUF_LOOK(a1),a1
    bsr nextsymbol
    lea.l HUF_LOOK(a1),a1
    bpl.b .decoded
    bra .badcode
;A length symbol's extra bits and then the distance's lookup want 5+LOOKBITS bits; a table entry is first<<16 plus extra bits, so it shifts like a lookup entry.
.notliteral
    sub.w d3,d0
    beq .done
    cmpi.w #285-256,d0
    bhi .badcode
    add.w d0,d0
    add.w d0,d0
    lea.l lengthtab-4(pc),a1
    move.l 0(a1,d0.w),d1
    cmpi.w #5+LOOKBITS,d7
    bhs.b .lengthbits
    bsr topup
.lengthbits
    moveq.l #1,d2
    lsl.l d1,d2
    subq.l #1,d2
    and.l d6,d2
    lsr.l d1,d6
    sub.w d1,d7
    swap d1
    add.w d1,d2
    lea.l INF_DIST+HUF_LOOK(a6),a1
    move.w d6,d0
    and.w d4,d0
    add.w d0,d0
    add.w d0,d0
    move.l 0(a1,d0.w),d0
    beq.b .distlong
    lsr.l d0,d6
    sub.w d0,d7
    swap d0
.distance
    cmpi.w #29,d0
    bhi .badcode
    add.w d0,d0
    add.w d0,d0
    lea.l disttab(pc),a1
    move.l 0(a1,d0.w),d1
    cmp.w d1,d7
    bhs.b .distbits
    bsr topup
.distbits
    moveq.l #1,d0
    lsl.l d1,d0
    subq.l #1,d0
    and.l d6,d0
    lsr.l d1,d6
    sub.w d1,d7
    swap d1
    add.w d1,d0
;d0 = the distance, d2 = the length: the source must lie at or after a3 and the copy end by a4.
    move.l a2,d1
    sub.l a3,d1
    cmp.l d0,d1
    blo .before
    move.l a4,d1
    sub.l a2,d1
    cmp.l d2,d1
    blo .overflow
    movea.l a2,a1
    suba.l d0,a1
    subq.w #1,d2
.copy
    move.b (a1)+,(a2)+
    dbra d2,.copy
    lea.l INF_LITLEN+HUF_LOOK(a6),a1
    bra .symbol
.distlong
    lea.l INF_DIST(a6),a1
    bsr nextsymbol
    bpl.b .distance
.badcode
    lea.l badcodemsg(pc),a0
    bra.b .fail
.before
    lea.l beforestartmsg(pc),a0
    bra.b .fail
.overflow
    lea.l overflowmsg(pc),a0
.fail
    moveq.l #-1,d0
    movem.l (sp)+,d1-d4/a1/a5
    rts
.done
    moveq.l #0,d0
    movem.l (sp)+,d1-d4/a1/a5
    rts
;Three bytes into a bit buffer of 8 bits or fewer, two into one of 9 to 16, while the input has three left, and refill's way after; a5 = the input's end less 3, d0 is lost.
topup:
    cmpa.l a5,a0
    bhi refill
    moveq.l #0,d0
    cmpi.w #8,d7
    bhi.b .two
    move.b 2(a0),d0
    swap d0
    move.b 1(a0),-(sp)
    move.w (sp)+,d0
    move.b (a0),d0
    addq.l #3,a0
    lsl.l d7,d0
    or.l d0,d6
    addi.w #24,d7
    rts
.two
    move.b 1(a0),-(sp)
    move.w (sp)+,d0
    move.b (a0),d0
    addq.l #2,a0
    lsl.l d7,d0
    or.l d0,d6
    addi.w #16,d7
    rts
;a1 = a code; d0 = its next symbol as nextsymbol gives it, by one lookup in the first-level table when its code has at most LOOKBITS bits.
lookupsymbol:
    bsr refill
    move.w d6,d0
    andi.w #(1<<LOOKBITS)-1,d0
    add.w d0,d0
    add.w d0,d0
    addi.w #HUF_LOOK,d0
    move.l 0(a1,d0.w),d0
    beq nextsymbol
    lsr.l d0,d6
    sub.w d0,d7
    clr.w d0
    swap d0
    rts
;Length symbols 257 to 285 as first length<<16 plus extra bits, RFC 1951 3.2.5's first table.
lengthtab:
    dc.l 3<<16,4<<16,5<<16,6<<16,7<<16,8<<16,9<<16,10<<16
    dc.l (11<<16)+1,(13<<16)+1,(15<<16)+1,(17<<16)+1
    dc.l (19<<16)+2,(23<<16)+2,(27<<16)+2,(31<<16)+2
    dc.l (35<<16)+3,(43<<16)+3,(51<<16)+3,(59<<16)+3
    dc.l (67<<16)+4,(83<<16)+4,(99<<16)+4,(115<<16)+4
    dc.l (131<<16)+5,(163<<16)+5,(195<<16)+5,(227<<16)+5
    dc.l 258<<16
;Distance symbols 0 to 29 as first distance<<16 plus extra bits, RFC 1951 3.2.5's second table.
disttab:
    dc.l 1<<16,2<<16,3<<16,4<<16,(5<<16)+1,(7<<16)+1,(9<<16)+2,(13<<16)+2
    dc.l (17<<16)+3,(25<<16)+3,(33<<16)+4,(49<<16)+4,(65<<16)+5,(97<<16)+5
    dc.l (129<<16)+6,(193<<16)+6,(257<<16)+7,(385<<16)+7,(513<<16)+8,(769<<16)+8
    dc.l (1025<<16)+9,(1537<<16)+9,(2049<<16)+10,(3073<<16)+10,(4097<<16)+11,(6145<<16)+11
    dc.l (8193<<16)+12,(12289<<16)+12,(16385<<16)+13,(24577<<16)+13
;The order the code length code's lengths come in, RFC 1951 3.2.7.
clorder:
    dc.b 16,17,18,0,8,7,9,6,10,5,11,4,12,3,13,2,14,1,15
notgzipmsg:
    dc.b "not a gzip file this can inflate",0
badblockmsg:
    dc.b "a deflate block of the reserved type 3",0
ranoutmsg2:
    dc.b "the deflate stream runs past the end of the file",0
shortmsg2:
    dc.b "the stream inflates to less than its trailer says",0
badcrcmsg:
    dc.b "what it inflates to fails the trailer's CRC-32",0
badstoredmsg:
    dc.b "a stored block whose LEN and NLEN disagree",0
overflowmsg:
    dc.b "the stream inflates past the size its trailer says",0
badlengthsmsg:
    dc.b "a dynamic block's code lengths are not a code",0
beforestartmsg:
    dc.b "a distance reaches back before the start of the output",0
badcodemsg:
    dc.b "the bits are no code of the block's",0
    even
