;checkcpu 68000|68010|68020 answers as 3.1's CPU CHECK: 0 when the CPU is at least the one named, WARN (5) when it is not, for If WARN.
;Only these three: exec sets AFB_68010 and AFB_68020 on every kickstart, but 1.3's never sets the 68030 and 68040 bits, so naming those would answer wrong there.
;Silent, as checkrbf: any other line fails with 20, stopping a script at the default FailAt, its reason in Result2 for Why.
AttnFlags equ 296
ThisTask equ 276
pr_Result2 equ 148
RETURN_WARN equ 5
RETURN_FAIL equ 20
ERROR_BAD_NUMBER equ 115
ERROR_REQUIRED_ARG_MISSING equ 116
start:
    lea.l (a0,d0.l),a1
    movea.l $4.w,a6
    moveq.l #RETURN_FAIL,d2
    bsr.b blanks
    moveq.l #ERROR_REQUIRED_ARG_MISSING,d1
    cmpa.l a1,a0
    beq.b .done
    moveq.l #ERROR_BAD_NUMBER,d1
    move.l a1,d0
    sub.l a0,d0
    subq.l #5,d0
    bcs.b .done
    cmpi.b #'6',(a0)+
    bne.b .done
    cmpi.b #'8',(a0)+
    bne.b .done
    cmpi.b #'0',(a0)+
    bne.b .done
    move.b (a0)+,d3
    subi.b #'0',d3
    cmpi.b #2,d3
    bhi.b .done
    cmpi.b #'0',(a0)+
    bne.b .done
    bsr.b blanks
    cmpa.l a1,a0
    bne.b .done
    moveq.l #0,d1
    moveq.l #0,d2
    subq.b #1,d3
    bmi.b .done
    btst.b d3,AttnFlags+1(a6)
    bne.b .done
    moveq.l #RETURN_WARN,d2
.done
    movea.l ThisTask(a6),a0
    move.l d1,pr_Result2(a0)
    move.l d2,d0
    rts
;a0 past blanks, tabs and the line's LF, stopping at a1
blanks:
    cmpa.l a1,a0
    beq.b .end
    move.b (a0),d0
    cmpi.b #' ',d0
    beq.b .skip
    cmpi.b #9,d0
    beq.b .skip
    cmpi.b #10,d0
    bne.b .end
.skip
    addq.l #1,a0
    bra.b blanks
.end
    rts
