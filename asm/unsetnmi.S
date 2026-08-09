;Restores the level-7 (NMI) autovector to whatever it was before setnmi ran, for either of the two things setnmi can install.
;ROM-Wack kickstarts: the vector points at a setnmi-built stub, identified by the MAGIC just past its code, and the original vector was saved inside it, so put that back and free the stub.
;SAD kickstarts: the vector points straight at SAD's own NMI entry in ROM and nothing was allocated, the default being the do-nothing RTE two bytes earlier, so check that is really what sits there and point the vector back at it.
;Anything else is left untouched.
_LVOFreeMem equ -210
MAGIC equ $4E4D4921 ;NMI!
;Stub layout, built by setnmi.S and bootblock_optdebug.S -- keep in step with theirs.
STUBSIZE equ 58
OFF_MAGIC equ 38
OFF_ORIG equ 42
OFF_STACK equ 50
OFF_STACKSIZE equ 54
start:
    movea.l $4,a6
    move.l $7c,d0
    beq.b .notset
    movea.l d0,a1
    cmp.l #MAGIC,OFF_MAGIC(a1)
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
    move.l OFF_ORIG(a1),d1
    move.l d1,$7c.w
    movea.l a1,a2 ;FreeMem takes a1, so keep the stub somewhere it survives
    move.l OFF_STACK(a1),d2
    move.l OFF_STACKSIZE(a1),d3
    tst.l d2
    beq.b .nostack
    movea.l d2,a1
    move.l d3,d0
    jsr _LVOFreeMem(a6)
.nostack
    movea.l a2,a1
    move.l #STUBSIZE,d0
    jsr _LVOFreeMem(a6)
    moveq.l #0,d0
    rts
.notset
    moveq.l #-1,d0
    rts
