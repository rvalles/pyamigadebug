    include "stublayout.i"
;Reports whether the fault vectors point at a debugger entry: a settrap-built stub on ROM-Wack kickstarts, or SAD's own crash entry in ROM on v39+ ones.
;Returns 0 when at least one of the group is hooked, WARN when none is. The counterpart of checknmi, and silent for the same reason: a script wants a result code, trapstatus is there for a report.
;Recognition is by each entry's own signature -- our magic, or the move.l #'SAD!' that opens SAD's crash entry -- so no AROS detection is needed. AROS is refused by settrap in the first place.
SADCRASHOP equ $2f3c5341 ;move.l #$53414421,-(sp), the first longword of SAD's crash entry
SADCRASHID equ $4421 ;and the low half of the pushed 'SAD!'
RETURN_WARN equ 5
start:
    movea.l $4,a6
    bsr getvbr
    movea.l d0,a2
    lea.l vectors(pc),a0
    moveq.l #VECCOUNT-1,d1
.loop
    move.l (a0)+,d0
    lsl.l #2,d0
    move.l 0(a2,d0.l),d0
    beq.b .next
    btst #0,d0
    bne.b .next ;odd: not ours, and not safe to dereference either
    movea.l d0,a1
    cmp.l #TRAP_MAGIC,TRAP_OFF_MAGIC(a1)
    beq.b .hooked
    cmp.l #SADCRASHOP,(a1)
    bne.b .next
    cmp.w #SADCRASHID,4(a1)
    beq.b .hooked
.next
    dbra d1,.loop
    moveq.l #RETURN_WARN,d0
    rts
.hooked
    moveq.l #0,d0
    rts
;The same group settrap installs into, so the two cannot disagree about what "hooked" means.
vectors:
    dc.l 2,3,4,5,6,7,10,11,14,15,24
VECCOUNT equ 11
    include "getvbr.i"
