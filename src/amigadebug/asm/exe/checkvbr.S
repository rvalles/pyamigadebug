;Reports whether the vector table has been moved away from 0.
;Returns 0 when VBR is not 0, WARN when it is or the CPU is a 68000, as checkrbf.
RETURN_WARN equ 5
start:
    movea.l $4.w,a6
    bsr getvbr
    tst.l d0
    beq.b .zero
    moveq.l #0,d0
    rts
.zero
    moveq.l #RETURN_WARN,d0
    rts
    include "vbr.i"
