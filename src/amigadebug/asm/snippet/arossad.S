    include "stublayout.i"
    include "nmiprobe.i"
;An entry stub for AROS m68k's own debugger, which it calls SAD. Nothing to do with Commodore's SAD: that one speaks a binary $AF protocol at 9600, this is line-oriented ASCII at 115200.
;AROS gives the host no way to reach a register frame. Its RI command prints et_RegFrame, the SAVED frame, which is all zeros for a task that has never been switched out, and there is no GET_CONTEXT_FRAME equivalent. So this stub builds the frame the host reads, and deposits a pointer to it.
;Vector 31 is ours for the asking: m68k_exception.c leaves it unset on both the 68000 and the 68010+ init paths, commented "for debuggers".
;The trap entry exists because the base class's call pad returns through TRAP #15, which under AROS belongs to M68KTrapHelper_10 and would reach an Alert rather than the debugger. The host borrows vector 47 for the duration of a call, exactly as sad.py already does.
;Position independent with nothing patched at install: the host writes these bytes verbatim, so the only artifact check needed is the magic at its offset.
;The jump table and the data lead, so every offset the host knows is fixed and editing the body below cannot move them.
_LVODebug equ -114
AttnFlags equ 296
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
;A held VBR goes back only on the exit the host marks as its hand-back: every call and step leaves through here too, and comes back through the table at 0.
    move.l AROS_OFF_GIVEVBR(a0),d0
    beq.b .kept
    clr.l AROS_OFF_GIVEVBR(a0)
    clr.l AROS_OFF_HELDVBR(a0)
    machine 68010
    movec d0,vbr
    machine 68000
.kept
    movea.l AROS_OFF_USP(a0),a1
    move a1,usp
    clr.l AROS_OFF_FRAME(a0)
    movem.l (sp)+,d0-d7/a0-a6
    rte
;The cause goes in d0 after the movem, so the frame keeps the interrupted d0 and the live one names the entry.
nmientry:
;Only a 68020 or later probes: measured, a 68010 in the socket takes no edge nobody sent and a TF534's 68030 does.
    move.l a0,-(sp)
    movea.l $4.w,a0
    btst.b #1,AttnFlags+1(a0)
    movea.l (sp)+,a0
    beq.b .bounce
    nmiprobe probing,0
    movea.l (sp)+,a0
.bounce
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
    bsr.b stay
    bra common
trapentry:
    movem.l d0-d7/a0-a6,-(sp)
    moveq #47,d0
    bsr.b stay
    bra common
traceentry:
    movem.l d0-d7/a0-a6,-(sp)
    moveq #9,d0
    bsr.b stay
    bra common
;AROS's SAD runs at whatever mask it is entered with, and after a session's Enable() setrbf's RBF handler, still armed under an NMI stay, takes every byte the host sends; the exit's rte gives the mask back.
stay:
    ori.w #$0700,sr
;It also keeps VBR, while the host borrows TRAP #15 and trace at 0, so a VBR found moved is held and zeroed; an entry that finds it 0 is a call or step coming back, and keeps what is held.
    movea.l $4.w,a0
    btst.b #0,AttnFlags+1(a0)
    beq.b .rts
    machine 68010
    movec vbr,d1
    machine 68000
    tst.l d1
    beq.b .rts
    lea start(pc),a0
    move.l d1,AROS_OFF_HELDVBR(a0)
    moveq #0,d1
    machine 68010
    movec d1,vbr
    machine 68000
.rts
    rts
;The probe's state byte and a spare one, and behind them the edges it dropped.
probing:
    dc.b 0
    dc.b 0
gone:
    dc.l 0
;After the code rather than in the fixed block, so AROS_OFF_RETURN stays where an older build's stub has it; the tag is how the host tells this build from one with neither slot.
heldvbr:
    dc.l 0
givevbr:
    dc.l 0
vbrtag:
    dc.l AROS_VBRTAG
stubend:
