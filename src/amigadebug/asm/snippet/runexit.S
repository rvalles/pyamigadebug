;A run's exit, one copy per run in a block of its own: dos calls it with the program's return code in d0, as NP_ExitCode or from the launch wrapper below dos 37, and gets back every register but d0.
;It calls the call proxy's hook entry, which greets the host from this process and holds the machine there until a host lets go; a non-zero answer asks for the debugger.
;Debug() is called here and not by the proxy, as setrbf calls it for the same answer, since a session there may free callproxy.o.
;Around it, what C:debug does: the receive interrupt off and back as it was, and VBR held as vbrhold.i describes, its snapshot past the copied image.
    include "stublayout.i"
_LVODebug equ -114
INTENAR equ $dff01c
INTENA equ $dff09a
INTREQ equ $dff09c
INTF_SETCLR equ $8000
INTF_RBF equ $0800
;bra.b start, as data: the offsets below are checked as they assemble, which a span holding an instruction cannot be.
runexit:
    dc.w $6000+start-runexit-2
;Set where setrbf is resident: a debugger entered at the launch left the receive interrupt off, and the magic byte is dead until this puts it back.
arm:
    dc.w 0
;callproxy.o's hook entry and the workspace it greets from, both patched at launch.
hook:
    dc.l 0
work:
    dc.l 0
;VBR as vbrhold found it, across Debug().
held:
    dc.l 0
;What the proxy's greeting names this run by, and where its hook leaves the return code.
record:
    dc.l 0
    ifne arm-runexit-RUNEXIT_OFF_ARM
    fail "arm is not at RUNEXIT_OFF_ARM"
    endif
    ifne hook-runexit-RUNEXIT_OFF_HOOK
    fail "hook is not at RUNEXIT_OFF_HOOK"
    endif
    ifne work-runexit-RUNEXIT_OFF_WORK
    fail "work is not at RUNEXIT_OFF_WORK"
    endif
    ifne record-runexit-RUNEXIT_OFF_RECORD
    fail "record is not at RUNEXIT_OFF_RECORD"
    endif
start:
    movem.l d1-d7/a0-a6,-(sp)
    lea.l record(pc),a0
    movea.l work(pc),a1
    movea.l hook(pc),a2
    jsr (a2)
    tst.l d0
    beq.b .out
    movea.l $4.w,a6
    lea.l runexitend(pc),a0
    bsr vbrhold
    lea.l held(pc),a0
    move.l d0,(a0)
    move.w INTENAR,-(sp)
    move.w #INTF_RBF,INTENA
;#74: a byte still pending makes the ROM's RawPutChar take it for a break-in and re-enter from inside its own banner.
    move.w #INTF_RBF,INTREQ
    jsr _LVODebug(a6)
    move.w (sp)+,d1
    andi.w #INTF_RBF,d1
    beq.b .off
    move.w #INTF_SETCLR|INTF_RBF,INTENA
.off
    movea.l $4.w,a6
    move.l held(pc),d0
    lea.l runexitend(pc),a0
    bsr vbrrestore
.out
    move.w arm(pc),d0
    beq.b .left
    move.w #INTF_SETCLR|INTF_RBF,INTENA
.left
    movem.l (sp)+,d1-d7/a0-a6
    move.l record(pc),d0
    rts
    include "vbrhold.i"
runexitend:
