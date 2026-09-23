;Program a block of words into flash, one Embedded Program per word.
;Must run from RAM: the die stops returning array data while a word programs.
;a0 source, a1 destination in the flash window, d0 word count, d1 window base, d2 delay count between bus cycles in custom register reads (0 for none).
;Returns d0 status: 0 ok, 1 DQ5 failure, 2 poll timeout, 3 readback mismatch.
;d1 holds the flash address that failed.
VHPOSR = $dff006
flashprog:
    movem.l d2-d6/a2-a3,-(sp)
    movea.l d1,a2
    adda.l #$aaa,a2
    movea.l d1,a3
    adda.l #$554,a3
    tst.l d0
    beq .ok
.word:
    move.w (a0)+,d3
    move.w #$aaaa,(a2)
    bsr .delay
    move.w #$5555,(a3)
    bsr .delay
    move.w #$a0a0,(a2)
    bsr .delay
    move.w d3,(a1)
    bsr .delay
    move.l #$10000,d5 ;poll bound, well past the 500us max word program time
.poll:
    move.w (a1),d4 ;datasheet polls DQ7-DQ0 twice
    move.w (a1),d4
    move.w d4,d1
    eor.w d3,d1
    btst #7,d1 ;DQ7 returns the complement of the data until the word is programmed
    beq .programmed
    btst #5,d4 ;DQ5 exceeded timing limits
    bne .dq5
    subq.l #1,d5
    bne .poll
    moveq #2,d0
    bra .fail
.dq5:
    move.w (a1),d4 ;DQ7 can change together with DQ5, so one more look decides it
    move.w d4,d1
    eor.w d3,d1
    btst #7,d1
    beq .programmed
    moveq #1,d0
    bra .fail
.programmed:
    cmp.w (a1),d3 ;DQ7 polling alone reports success when programming over non-erased data
    bne .mismatch
    addq.l #2,a1
    subq.l #1,d0
    bne .word
.ok:
    moveq #0,d0
    bra .done
.mismatch:
    moveq #3,d0
.fail:
    move.l a1,d1
.done:
    move.w #$f0f0,(a2) ;back to reading array data
    movem.l (sp)+,d2-d6/a2-a3
    rts
;A dbra loop is the wrong primitive: on an 020/030 it runs out of the instruction cache without touching the bus at all, and real bus cycles are what the device needs between accesses.
;A custom register read is never cached and is paced by the chip bus, so one count means the same on any CPU.
;A CIA read has those properties too but synchronises to the E clock, costing a whole E period of jitter per count.
.delay:
    move.w d2,d6
    beq .delayed
    subq.w #1,d6
.dly:
    tst.w VHPOSR
    dbra d6,.dly
.delayed:
    rts
