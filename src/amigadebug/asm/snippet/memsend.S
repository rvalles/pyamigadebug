;Memory to serial transfer.
;Starts sending when there's an incoming character on serial.
;a0 addr, d0 size, d1w SERPER, d1hw original SERPER, a2 the first of crc32.o's tables or 0, d2w $100 plus an escape byte for the escape form, else 0.
;With a table the memory's CRC-32 is taken as it is sent, in the clocks the loop would wait for the transmitter, and follows the stream as four bytes, high first: a checked read in one call and one pass. Without one the bytes go as they always did.
;The escape form: a byte as itself, all but the escape; the escape, a count n of 1 to 255 and a byte for that byte n + 3 times; the escape and 0 for the escape itself. Only with a table.
;The CRC is kept byte-reversed, as crc32sliced.i keeps it, and the table's entries are byte-reversed too.
;The wait for that character is not for good: it gets GAP flips of bit 7 of the beam's line count, two a frame, and past them nothing is sent.
;The end character is then one that comes by itself: a run of up to four with QUIET flips of silence behind it, which a debugger's resync is as well. A longer run is a sender that does not know, and is taken and dropped.
GAP equ 512
QUIET equ 10
;The byte in d1 taken into the CRC in d5; d3 is lost.
crc macro
    rol.l #8,d5
    moveq.l #0,d3
    move.b d1,d3
    eor.b d5,d3
    clr.b d5
    add.w d3,d3
    add.w d3,d3
    move.l 0(a2,d3.w),d3
    eor.l d3,d5
    endm
memsend:
    move.l #$DFF018,a1 ;SERDATR
    btst #12,(a1) ;SERDATR TSRE, as we change serper
    beq memsend
    move.w d1,26(a1) ;SERPER
    move.w d2,d7
    move.w #GAP,d2
    bsr .wait
    beq .late
    move.w #$0800,132(a1) ;INTREQ RBF clear
    cmp.l #0,d0
    beq .done
    move.l a2,d3
    bne.b .checked
    move.w #$01FF,d1
    sub.l #1,d0 ;dbra setup
    bra .loop
.oloop
    swap d0
.loop
    btst #13,(a1) ;SERDATR TBE
    beq .loop
    move.b (a0)+,d1
    move.w d1,24(a1) ;SERDAT
    dbra d0,.loop
    swap d0
    dbra d0,.oloop
    bra .done
.checked
    moveq.l #-1,d5
    move.w #$0100,d1
    btst.l #8,d7
    bne.b .escaped
    subq.l #1,d0 ;dbra setup
    bra.b .cloop
.coloop
    swap d0
;124 clocks a byte on a 68000, under the 140 a character takes at SERPER 6
.cloop
    btst #13,(a1) ;SERDATR TBE
    beq.b .cloop
    move.b (a0)+,d1
    move.w d1,24(a1) ;SERDAT
    crc
    dbra d0,.cloop
    swap d0
    dbra d0,.coloop
    bra .trailer
.escaped
    lea.l 0(a0,d0.l),a4
    ;Four alike can begin below a3 only
    lea.l -3(a4),a3
.next
    cmpa.l a3,a0
    bcc .tail
    move.b (a0)+,d1
    cmp.b (a0),d1
    beq.b .pair
.lit
    crc
    cmp.b d7,d1
    beq.b .esc
.put
    btst #13,(a1) ;SERDATR TBE
    beq.b .put
    move.w d1,24(a1) ;SERDAT
    bra.b .next
.esc
    bsr .send
    clr.b d1
    bra.b .put
.pair
    cmp.b 1(a0),d1
    bne.b .lit
    cmp.b 2(a0),d1
    bne.b .lit
    ;Four alike from the byte before a0: counted on, to 258 in all or the end
    lea.l 3(a0),a5
    move.l a4,d3
    sub.l a5,d3
    cmpi.l #254,d3
    bls.b .capped
    move.w #254,d3
.capped
    subq.w #1,d3
    bcs.b .counted
.count
    cmp.b (a5)+,d1
    dbne d3,.count
    beq.b .counted
    subq.l #1,a5
.counted
    ;Every byte of the run goes into the CRC
    move.l a5,d4
    sub.l a0,d4
.runcrc
    crc
    dbra d4,.runcrc
    move.l a5,d3
    sub.l a0,d3
    subq.w #2,d3
    movea.l a5,a0
    move.b d1,d4
    move.b d7,d1
    bsr.b .send
    move.b d3,d1
    bsr.b .send
    move.b d4,d1
    bra.b .put
.tail
    cmpa.l a4,a0
    bcc.b .trailer
    move.b (a0)+,d1
    crc
    cmp.b d7,d1
    bne.b .last
    bsr.b .send
    clr.b d1
.last
    bsr.b .send
    bra.b .tail
.trailer
    ror.w #8,d5
    swap d5
    ror.w #8,d5
    not.l d5
    moveq.l #3,d4
.sum
    rol.l #8,d5
    move.b d5,d1
    bsr.b .send
    dbra d4,.sum
    bra.b .done
.send
    btst #13,(a1) ;SERDATR TBE
    beq.b .send
    move.w d1,24(a1) ;SERDAT
    rts
.done
    btst #12,(a1) ;SERDATR TSRE, as we will change serper.
    beq .done
    swap d1
    move.w d1,26(a1) ;SERPER
.waitforserialend
    btst #14,(a1) ;SERDATR RBF
    beq .waitforserialend
    move.w #$0800,132(a1) ;INTREQ RBF clear
.ended
    rts
.late
    swap d1
    move.w d1,26(a1) ;SERPER
    moveq #0,d3
.run
    move.w #$0800,132(a1) ;INTREQ RBF clear
    moveq #QUIET,d2
    bsr.b .wait
    beq.b .still
    cmp.w #5,d3
    beq.b .run
    addq.w #1,d3
    bra.b .run
.still
    subq.w #1,d3
    cmp.w #4,d3
    blo.b .ended
    moveq #0,d3
    bra.b .run
;d2 = flips to wait for a character; back with Z set where none came.
.wait
    btst #14,(a1) ;SERDATR RBF
    bne.b .waited
    tst.b -18(a1) ;VHPOSR V7
    bpl.b .wait
    subq.w #1,d2
    beq.b .waited
.waithi
    btst #14,(a1) ;SERDATR RBF
    bne.b .waited
    tst.b -18(a1) ;VHPOSR V7
    bmi.b .waithi
    subq.w #1,d2
    bne.b .wait
.waited
    rts
