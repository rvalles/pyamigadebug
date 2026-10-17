    include "stublayout.i"
;Reports whether Paula's RBF vector holds a setrbf entry. Returns 0 when it does and WARN (5) when it does not, which If WARN sees on every ROM's shell, as CPU CHECK answers.
;The counterpart of checknmi and checktrap, and silent for the same reason: a script wants a result code, rbfstatus is there for a report.
;Identity is the magic leading the data area, which is what the Interrupt's is_Data points at, so the whole check reaches everything from the vector alone.
RETURN_WARN equ 5
start:
    movea.l $4,a0
    move.l RBF_IVECT(a0),d0 ;iv_Data leads the IntVector, so this is our data area if anyone's
    beq.b .notset
    btst #0,d0
    bne.b .notset ;odd: not ours, and not safe to dereference either
    movea.l d0,a1
    cmp.l #RBF_MAGIC,RBF_OFF_MAGIC(a1)
    bne.b .notset
    moveq.l #0,d0
    rts
.notset
    moveq.l #RETURN_WARN,d0
    rts
