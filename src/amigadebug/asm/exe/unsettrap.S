    include "stublayout.i"
;Puts back whatever settrap replaced and frees its stubs, the Amiga-side counterpart of `amigadebug traps unhook`.
;Returns 0 when it has done what it can, and WARN when a vector holds SAD's own crash entry: settrap points the vectors straight at ROM there, recording nothing to put back, so only a reboot restores those. Our own stubs are still removed.
;Doing nothing is not an error. A machine with nothing hooked answers 0, and checktrap is the tool for asking what is installed.
_LVOFreeMem equ -210
RETURN_WARN equ 5
SADCRASHOP equ $2f3c5341
SADCRASHID equ $4421
start:
    movea.l $4,a6
    bsr getvbr
    movea.l d0,a5
    moveq.l #0,d7
    lea.l vectors(pc),a4
    moveq.l #VECCOUNT-1,d5
.loop
    move.l (a4)+,d1
    lsl.l #2,d1
    move.l 0(a5,d1.l),d3
    beq.b .next
    btst #0,d3
    bne.b .next ;odd: not ours, and not safe to dereference either
    movea.l d3,a1
    cmp.l #TRAP_MAGIC,TRAP_OFF_MAGIC(a1)
    beq.b .ours
    cmp.l #SADCRASHOP,(a1)
    bne.b .next
    cmp.w #SADCRASHID,4(a1)
    bne.b .next
    moveq.l #RETURN_WARN,d7 ;SAD's entry: nothing of ours to free, and nothing recorded to restore
    bra.b .next
.ours
;Restored before the free, so the vector never points at memory that is back on the free list.
    move.l TRAP_OFF_ORIG(a1),d0
    bsr vecput
    move.l #TRAP_STUBSIZE,d0
    jsr _LVOFreeMem(a6)
.next
    dbra d5,.loop
    move.l d7,d0
    rts
;The same group settrap installs into, so the two cannot disagree about what to undo.
vectors:
    dc.l 2,3,4,5,6,7,10,11,14,15,24
VECCOUNT equ 11
    include "getvbr.i"
    include "vecput.i"
