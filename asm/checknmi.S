;Reports whether the level-7 (NMI) vector currently points at an installed NMI
;entry: a setnmi-built stub on ROM-Wack kickstarts, or SAD's own NMI entry in ROM
;on v39+ ones. Returns 0 when one of them is in place, -1 otherwise.
MAGIC equ $4E4D4921 ;NMI!
start:
    move.l $7c,d0
    beq.b .notset
    movea.l d0,a1
    cmp.l #MAGIC,12(a1)
    beq.b .set
    cmp.l #$2f3c5341,(a1)
    bne.b .notset
    cmp.w #$44bf,4(a1)
    bne.b .notset
.set
    moveq.l #0,d0
    rts
.notset
    moveq.l #-1,d0
    rts
