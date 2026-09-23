;Shared by floppystep.o, which is called on its own, and by floppyxfer, whose stepping commands reach this code rather than a second copy of it.
;Every floppy control line is on the CIAs and every one is active low, so what is driven is the complement. The names below are masks, not bit numbers.
CIABPRB = $bfd100
CIAAPRA = $bfe001
VHPOSR = $dff006
DIRBIT = 2
SEL0BIT = 8
MTRBIT = $80
TRK0BIT = $10
;d0 unit, d1 step count, d2 direction (0 outward, anything else inward), d3 raster lines to wait per step.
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
    bsr stepdelay ;the direction has to be settled before the first edge
.steploop
    tst.l d1
    beq.b .done
    move.b d4,d6
    bclr #0,d6 ;STEP low
    move.b d6,(a0)
    move.b d4,(a0) ;and back high, which is the edge the drive counts
    bsr stepdelay
    subq.l #1,d1
    bra.b .steploop
.done
    move.b #$ff,(a0) ;deselect everything
    movem.l (sp)+,d2-d6/a0
    rts
;The step rate is a real deadline on both sides, so it is counted in raster lines rather than in loop iterations: the high byte of VHPOSR is the vertical position, one change is 63.5us, and that holds whatever the CPU is.
;Saves what it uses, so a caller that is not floppystep can reach it without knowing which registers it scratches.
stepdelay: ;d3 raster lines to wait
    movem.l d2/d5-d6,-(sp)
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
    movem.l (sp)+,d2/d5-d6
    rts
;/CHNG latches on a media change and clears only on a step, so a drive nothing has stepped since power-on always claims one. Stepping away from whichever end the head is on and straight back leaves it where it was.
;Lives here rather than in floppyxfer so that every line of CIA banging is in the one file, and floppyxfer needs none of the hardware equs.
clearchange: ;d0 unit, d3 raster lines to wait per step
    movem.l d0-d2/d4/a0,-(sp)
    lea CIABPRB,a0
    move.b #$ff-MTRBIT,(a0) ;the motor level is settled while nothing is selected, since a drive latches it on the falling edge of its own select
    moveq #SEL0BIT,d4
    lsl.b d0,d4
    or.b #MTRBIT,d4
    not.b d4
    move.b d4,(a0)
    bsr stepdelay ;an external drive can gate its inputs while it is stopped, and there is no host round trip here to stand in for the settle
    moveq #0,d2
    move.b CIAAPRA,d1
    and.b #TRK0BIT,d1
    bne.b .offzero
    moveq #1,d2 ;asserted, so the head is at track 0 and the only way off it is inward
.offzero
    move.b #$ff,(a0) ;deselected again, because floppystep does its own select
    moveq #1,d1
    bsr floppystep
    eori.b #1,d2
    moveq #1,d1
    bsr floppystep
    movem.l (sp)+,d0-d2/d4/a0
    rts
