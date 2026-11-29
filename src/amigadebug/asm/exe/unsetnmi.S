    include "stublayout.i"
;Restores the level-7 (NMI) autovector to whatever it was before setnmi ran, for either of the two things setnmi can install.
;ROM-Wack kickstarts, and SAD ones on a 68020 or later: the vector points at a setnmi-built stub, identified by the NMI_MAGIC just past its code, and the original vector was saved inside it, so put that back and free the stub.
;SAD kickstarts on a 68000 or 68010: the vector points straight at SAD's own NMI entry in ROM and nothing was allocated, the default being the do-nothing RTE two bytes earlier, so check that is really what sits there and point the vector back at it.
;AROS: the vector points at the arossad stub, identified by AROS_MAGIC, and its own saved original goes back the same way. Only the NMI vector is ours to give back here: the stub's trap and trace originals are hooked transiently around a call and the host unhooks those itself.
;Anything else is left untouched, and answers WARN, as unsetrbf with nothing to remove.
RETURN_WARN equ 5
_LVOFreeMem equ -210
;Stub layout, built by setnmi.S and bootblock_optdebug.S -- keep in step with theirs.
start:
    movea.l $4,a6
    bsr getvbr
    movea.l d0,a5
    move.l $7c(a5),d0
    beq.b .notset
    movea.l d0,a1
    cmp.l #NMI_MAGIC,NMI_OFF_MAGIC(a1)
    beq.b .wackstub
    cmp.l #AROS_MAGIC,AROS_OFF_MAGIC(a1)
    beq.b .arosstub
    cmp.l #$2f3c5341,(a1)
    bne.b .notset
    cmp.w #$44bf,4(a1)
    bne.b .notset
    cmp.w #$4e73,-2(a1) ;refuse unless the ROM default really is right in front of it
    bne.b .notset
    subq.l #2,d0
    moveq.l #$7c,d1
    bsr vecput
    moveq.l #0,d0
    rts
.wackstub
    move.l NMI_OFF_ORIG(a1),d1
    move.l NMI_OFF_STACK(a1),d2
    move.l NMI_OFF_STACKSIZE(a1),d3
    move.l #NMI_STUBSIZE,d4
;The chain names what was allocated: a jmp to the probe means it follows the stub, and the VBR restorer follows both wherever the chain passes it.
    movea.l NMI_OFF_ENTRY(a1),a0
    lea.l NMI_OFF_PROBE(a1),a2
    cmpa.l a2,a0
    bne.b .chained
    move.l #NMI_PROBESIZE,d4
    movea.l NMI_OFF_NEXT(a1),a0
.chained
    lea.l NMI_OFF_ARM(a1),a2
    cmpa.l a2,a0
    bne.b .release
    move.l #NMI_ARMSIZE,d4
    bra.b .release
.arosstub
    move.l AROS_OFF_ORIGNMI(a1),d1
    move.l AROS_OFF_STACK(a1),d2
    move.l AROS_OFF_STACKSIZE(a1),d3
    move.l #AROS_STUBSIZE,d4
.release
    move.l d1,d0
    moveq.l #$7c,d1
    bsr vecput
    movea.l a1,a2 ;FreeMem takes a1, so keep the stub somewhere it survives
    tst.l d2
    beq.b .nostack
    movea.l d2,a1
    move.l d3,d0
    jsr _LVOFreeMem(a6)
.nostack
    movea.l a2,a1
    move.l d4,d0 ;whichever stub it was, its own size
    jsr _LVOFreeMem(a6)
    moveq.l #0,d0
    rts
.notset
    moveq.l #RETURN_WARN,d0
    rts
    include "getvbr.i"
    include "vecput.i"
