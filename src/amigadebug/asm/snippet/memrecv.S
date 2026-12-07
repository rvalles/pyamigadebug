;Serial to memory transfer.
;Waits for incoming character, sends S, then starts receiving the data.
;a0 addr, d0 size, d1w SERPER, d1hw original SERPER.
;Only the last wait is for good: the first character and each one after it get GAP flips of bit 7 of the beam's line count, two a frame, and past them the answer is T where it would have been A.
;After a T the end character is one that comes by itself: a run of up to four with QUIET flips of silence behind it, which a debugger's resync is as well. A longer run is a sender still writing what it had, or writing again after a stop of its own, and is taken and dropped.
GAP equ 512
QUIET equ 10
memrecv:
    move.l #$DFF018,a1 ;SERDATR
    btst #12,(a1) ;SERDATR TSRE, as we change serper
    beq memrecv
    move.w d1,26(a1) ;SERPER
    move.w #GAP,d3
    move.w d3,d2
    bsr.b .wait
    beq.b .late
    move.w #$0800,132(a1) ;INTREQ RBF clear
    move.w #$0153,24(a1) ;'S', SERDAT
.waitforcharsent
    btst #13,(a1) ;SERDATR TBE
    beq .waitforcharsent
    move.w d3,d2
    cmp.l #0,d0
    beq .done
;Two copies, one for each state of the beam's bit 7, so that a flip costs the loop a branch and no register; a character is looked for once more between a flip and its count.
;RBF is tested by shifting it into the sign, which leaves the clear the first thing after the branch: a character has waited 80 cycles of a 68000 at most when the clear is done, of the 140 it lasts at SERPER 6.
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
    bra.b .late
;Back into the first copy whatever the beam's bit is: the worst that costs is one flip counted against a wait that has just begun again.
.took
    move.w #$0800,132(a1) ;INTREQ RBF clear
    lsr.w #1,d1
    move.b d1,(a0)+
    move.w d3,d2
    sub.l #1,d0
    bne .lo
.done
    move.w #$0141,d2 ;'A'
    bra.b .answer
.late
    move.w #$0154,d2 ;'T'
.answer
    swap d1
    move.w d2,24(a1) ;SERDAT
.waitforcharsentend
    btst #12,(a1) ;SERDATR TSRE, as we change serper
    beq .waitforcharsentend
    move.w d1,26(a1) ;SERPER
    cmp.b #'A',d2
    beq.b .waitforserialend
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
.waitforserialend
    btst #14,(a1) ;SERDATR RBF
    beq .waitforserialend
    move.w #$0800,132(a1) ;INTREQ RBF clear
.ended
    rts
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
