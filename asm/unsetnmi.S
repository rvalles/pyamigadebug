;Restores the level-7 (NMI) autovector to whatever it was before setnmi ran, for
;either of the two things setnmi can install.
;ROM-Wack kickstarts: the vector points at a setnmi-built stub, identified by the
;MAGIC signature just past its code. The original vector was saved inside it, so
;put that back and free the stub.
;SAD kickstarts: the vector points straight at SAD's own NMI entry in ROM and
;nothing was allocated. The default is the do-nothing RTE two bytes earlier, so
;check that is really what sits there and point the vector back at it.
;Anything else is left untouched.
_LVOFreeMem equ -210
MAGIC equ $4E4D4921 ;NMI!
start:
    movea.l $4,a6
    move.l $7c,d0
    beq.b .notset
    movea.l d0,a1
    cmp.l #MAGIC,12(a1)
    beq.b .wackstub
    cmp.l #$2f3c5341,(a1)
    bne.b .notset
    cmp.w #$44bf,4(a1)
    bne.b .notset
    cmp.w #$4e73,-2(a1) ;refuse unless the ROM default really is right in front of it
    bne.b .notset
    subq.l #2,d0
    move.l d0,$7c.w
    moveq.l #0,d0
    rts
.wackstub
    move.l 16(a1),d1
    move.l d1,$7c.w
    move.l #20,d0
    jsr _LVOFreeMem(a6)
    moveq.l #0,d0
    rts
.notset
    moveq.l #-1,d0
    rts
