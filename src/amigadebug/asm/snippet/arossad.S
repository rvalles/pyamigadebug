    include "stublayout.i"
;An entry stub for AROS m68k's own debugger, which it calls SAD. Nothing to do with Commodore's SAD: that one speaks a binary $AF protocol at 9600, this is line-oriented ASCII at 115200.
;AROS gives the host no way to reach a register frame. Its RI command prints et_RegFrame, the SAVED frame, which is all zeros for a task that has never been switched out, and there is no GET_CONTEXT_FRAME equivalent. So this stub builds the frame the host reads, and deposits a pointer to it.
;Vector 31 is ours for the asking: m68k_exception.c leaves it unset on both the 68000 and the 68010+ init paths, commented "for debuggers".
;The trap entry exists because the base class's call pad returns through TRAP #15, which under AROS belongs to M68KTrapHelper_10 and would reach an Alert rather than the debugger. The host borrows vector 47 for the duration of a call, exactly as sad.py already does.
;Position independent with nothing patched at install: the host writes these bytes verbatim, so the only artifact check needed is the magic at its offset.
;The jump table and the data lead, so every offset the host knows is fixed and editing the body below cannot move them.
_LVODebug equ -114
;jmp rather than bra: a bra is optimised to two bytes when the target is near, which would shift every offset below.
start:
    jmp nmientry(pc)
    jmp trapentry(pc)
    jmp traceentry(pc)
;Landing pad for promoting an entry that arrived with no frame, by pointing Debug's own return slot here: the trap builds one at the same stack depth the caller was using.
;The branch to self is only reached if the host resumes without setting a pc, and hanging is better than running into the data below.
promote:
    trap #15
    bra.b promote
    dc.l AROS_MAGIC
frame:
    dc.l 0
cause:
    dc.l 0
usp:
    dc.l 0
count:
    dc.l 0
bounce:
    dc.l 0
orignmi:
    dc.l 0
origtrap:
    dc.l 0
origtrace:
    dc.l 0
stack:
    dc.l 0
stacksize:
    dc.l 0
;Everything above is fixed size, so the jsr's return address is at a known offset too, and the host can tell its own frame from anyone else's by the longword just below it.
common:
    lea start(pc),a0
    move.l d0,AROS_OFF_CAUSE(a0)
    move.l sp,AROS_OFF_FRAME(a0)
    move usp,a1
    move.l a1,AROS_OFF_USP(a0)
    addq.l #1,AROS_OFF_COUNT(a0)
    movea.l $4.w,a6
    jsr _LVODebug(a6)
;USP is reloaded rather than left alone because an rte restores SR and PC but never A7, so a call the host set up in user mode would otherwise run on whatever stack the interrupted code had.
;Clearing the frame pointer on the way out is what lets the host tell "parked in this stub" from "running, or inside someone else's Debug()".
    lea start(pc),a0
    movea.l AROS_OFF_USP(a0),a1
    move a1,usp
    clr.l AROS_OFF_FRAME(a0)
    movem.l (sp)+,d0-d7/a0-a6
    rte
;The cause goes in d0 after the movem, so the frame keeps the interrupted d0 and the live one names the entry.
nmientry:
;A saved mask of 7 means the edge arrived while the previous NMI was still being handled, since taking one raises the mask. A mechanical button bounces; the rig's MCU does not, but the stub cannot tell them apart.
    btst #0,(sp)
    beq.b .enter
    btst #1,(sp)
    beq.b .enter
    btst #2,(sp)
    beq.b .enter
    move.l a0,-(sp)
    lea start(pc),a0
    addq.l #1,AROS_OFF_BOUNCE(a0)
    movea.l (sp)+,a0
    rte
.enter
    movem.l d0-d7/a0-a6,-(sp)
    moveq #31,d0
    bra.b common
trapentry:
    movem.l d0-d7/a0-a6,-(sp)
    moveq #47,d0
    bra.b common
traceentry:
    movem.l d0-d7/a0-a6,-(sp)
    moveq #9,d0
    bra.b common
stubend:
