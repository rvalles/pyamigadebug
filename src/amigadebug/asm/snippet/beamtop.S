;d0 = the highest line the beam reaches in a whole frame, which only PAL's frame takes past 262, or 0 if no frame ends within $40000 reads.
;Read here and not by the host, whose reads over the wire can land at one phase of the frame every time.
VPOSR equ $dff004
beamtop:
    movem.l d2-d4,-(sp)
    moveq.l #0,d0
    ;V8's falls to see: the first starts a whole frame and the second ends it.
    moveq.l #2,d2
    moveq.l #0,d3
    move.l #$40000,d4
.read
    ;VPOSR is the long's first word, so V8 is never torn, and a line that changes between the words never reads past the frame's top.
    move.l VPOSR,d1
    lsr.l #8,d1
    and.w #$1ff,d1
    btst.l #8,d1
    bne.b .high
    tst.b d3
    beq.b .next
    moveq.l #0,d3
    subq.l #1,d2
    beq.b .done
    bra.b .next
.high
    moveq.l #1,d3
    cmp.w d0,d1
    bls.b .next
    move.w d1,d0
.next
    subq.l #1,d4
    bne.b .read
    moveq.l #0,d0
.done
    movem.l (sp)+,d2-d4
    rts
