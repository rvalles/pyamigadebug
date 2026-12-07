;Memory to serial transfer.
;Starts sending when there's an incoming character on serial.
;a0 addr, d0 size, d1w SERPER, d1hw original SERPER.
;The wait for that character is not for good: it gets GAP flips of bit 7 of the beam's line count, two a frame, and past them nothing is sent.
;The end character is then one that comes by itself: a run of up to four with QUIET flips of silence behind it, which a debugger's resync is as well. A longer run is a sender that does not know, and is taken and dropped.
GAP equ 512
QUIET equ 10
memsend:
    move.l #$DFF018,a1 ;SERDATR
    btst #12,(a1) ;SERDATR TSRE, as we change serper
    beq memsend
    move.w d1,26(a1) ;SERPER
    move.w #GAP,d2
    bsr.b .wait
    beq.b .late
    move.w #$0800,132(a1) ;INTREQ RBF clear
    cmp.l #0,d0
    beq .done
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
