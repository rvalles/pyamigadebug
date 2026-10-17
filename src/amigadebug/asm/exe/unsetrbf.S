    include "stublayout.i"
;Undoes setrbf: puts back the interrupt handler it displaced, removes the Process it spawned, gives the serial port back to misc.resource and frees the block that held all of it.
;Returns 0 when it removed an installation, WARN when there was none: doing nothing is not an error, so it stops no script, but If WARN sees it.
RETURN_WARN equ 5
;RBF IS DISABLED FIRST because the vector we restore may be a null one, where nothing owned the port before us, and a byte arriving between restore and disable would jump through it.
;Then the vector, then the task, then the resource, then the memory -- each step removing a way back into code that the next step invalidates.
_LVOSetIntVector equ -162
_LVOFreeMem equ -210
_LVORemTask equ -288
_LVOOpenResource equ -498
_LVOFreeMiscResource equ -12 ;misc.resource, not exec
MR_SERIALPORT equ 0
INTB_RBF equ 11
INTENA equ $dff09a
INTF_RBF equ $0800 ;bit 15 clear, so writing it CLEARS rather than sets
start:
    movea.l $4,a6
    move.l RBF_IVECT(a6),d0
    beq.b .notset
    btst #0,d0
    bne.b .notset
    movea.l d0,a2
    cmp.l #RBF_MAGIC,RBF_OFF_MAGIC(a2)
    bne.b .notset
    move.w #INTF_RBF,INTENA
    moveq.l #INTB_RBF,d0
    movea.l RBF_OFF_ORIG(a2),a1
    jsr _LVOSetIntVector(a6)
;RemTask rather than a quit signal, which this daemon has no path for. Safe HERE because the Process owns nothing dos must unwind: no open files, no outstanding messages, and the seglist is the installer's.
    movea.l RBF_OFF_TASK(a2),a1
    jsr _LVORemTask(a6)
    lea.l miscname(pc),a1
    jsr _LVOOpenResource(a6)
    tst.l d0
    beq.b .nores
    movea.l d0,a5
    movea.l a5,a6
    moveq.l #MR_SERIALPORT,d0
    jsr _LVOFreeMiscResource(a6)
    movea.l $4,a6
.nores
;Read out of the block before it is handed back, since a2 points inside what is about to be freed.
    movea.l RBF_OFF_BLOCK(a2),a1
    move.l RBF_OFF_SIZE(a2),d0
    jsr _LVOFreeMem(a6)
    moveq.l #0,d0
    rts
.notset
    moveq.l #RETURN_WARN,d0
    rts
miscname:
    dc.b "misc.resource",0
