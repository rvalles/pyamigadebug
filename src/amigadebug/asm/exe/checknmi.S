    include "stublayout.i"
;Reports whether the level-7 (NMI) vector points at an installed NMI entry: a setnmi-built stub on ROM-Wack kickstarts, SAD's own entry in ROM on v39+ ones, or the arossad stub under AROS.
;Returns 0 when one of them is in place and WARN (5) otherwise, which If WARN sees on every ROM's shell, as CPU CHECK answers.
RETURN_WARN equ 5
;Recognition needs no AROS detection: each stub carries its own magic, so the magic alone says which one is there.
start:
    movea.l $4,a6
    bsr getvbr
    movea.l d0,a0
    move.l $7c(a0),d0
    beq.b .notset
    movea.l d0,a1
    cmp.l #NMI_MAGIC,NMI_OFF_MAGIC(a1)
    beq.b .set
    cmp.l #AROS_MAGIC,AROS_OFF_MAGIC(a1)
    beq.b .set
    cmp.l #$2f3c5341,(a1)
    bne.b .notset
    cmp.w #$44bf,4(a1)
    bne.b .notset
.set
    moveq.l #0,d0
    rts
.notset
    moveq.l #RETURN_WARN,d0
    rts
    include "getvbr.i"
