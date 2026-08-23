;Pulses STEP on one drive a fixed number of times in one direction, and nothing else.
;The motor is left alone: stepping does not need it, and a drive latches that line on the falling edge of its own select, so driving both in the one write the CIA gives us would be a race.
;FlashFloppy refuses a step that would carry the cylinder past max-cyl or below zero, so stepping the whole range in one direction lands on that end whatever cylinder the head started on, and no recalibrate is needed first.
;Host round trips are what made this slow: two pokes per edge at tens of milliseconds each, against about a millisecond per step here.
;d0 unit, d1 step count, d2 direction (0 outward, anything else inward), d3 raster lines to wait per step.
CIABPRB = $bfd100
VHPOSR = $dff006
DIRBIT = 2
SEL0BIT = 8
floppystep:
    movem.l d2-d6/a0,-(sp)
    lea CIABPRB,a0
    move.b #$ff,(a0) ;deselected, motor line high, so the select below latches the motor off rather than racing it
    moveq #SEL0BIT,d4
    lsl.b d0,d4 ;the SEL line for this unit
    tst.l d2
    beq.b .settle
    or.b #DIRBIT,d4 ;inward is DIR driven low as well
.settle
    not.b d4 ;every line is active low, so what we drive is the complement
    move.b d4,(a0)
    bsr.b .delay ;the direction has to be settled before the first edge
.steploop
    tst.l d1
    beq.b .done
    move.b d4,d6
    bclr #0,d6 ;STEP low
    move.b d6,(a0)
    move.b d4,(a0) ;and back high, which is the edge the drive counts
    bsr.b .delay
    subq.l #1,d1
    bra.b .steploop
.done
    move.b #$ff,(a0) ;deselect everything
    movem.l (sp)+,d2-d6/a0
    rts
;The step rate is a real deadline on both sides, so it is counted in raster lines rather than in loop iterations: the high byte of VHPOSR is the vertical position, one change is 63.5us, and that holds whatever the CPU is.
.delay
    move.w d3,d5
    beq.b .delayed
    subq.w #1,d5
.line
    move.w VHPOSR,d6
    and.w #$ff00,d6
.wait
    move.w VHPOSR,d2
    and.w #$ff00,d2
    cmp.w d6,d2
    beq.b .wait
    dbra d5,.line
.delayed
    rts
