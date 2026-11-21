;A module that faults on purpose, to prove kickfault catches something that goes wrong INSIDE the resident chain rather than seconds later in user mode. Priority 105 puts it below kickfault's 118, so the vectors are already hooked when this runs, and below expansion.library's 110 so nothing the kick needs is skipped.
;Not part of the build's normal output: `make faultymodules` builds one per vector, and each is loaded deliberately with softkick loadmodule.
;-DFAULTVEC=0 raises no exception and calls Alert() with a deadend code instead. On 1.3 it is the only way to leave a pending alert: the trap entry masks an exception to its bare vector ($FC300C), which takes the recoverable branch, and that branch clears 'HELP' and LastAlert on the crashing boot ($FC31AE).
;-DFAULTVEC=n picks which vector to raise. The reproducible set is 3, 4, 5, 6, 7, 10, 11 and 14; vector 2 needs a real BERR and only the 84berry can assert one, and 15 and 24 are raised by the interrupt acknowledge cycle rather than by anything a program can execute.
    include "stublayout.i"
;A byte out of SERDAT, the same channel kickfault uses, because at RTF_COLDSTART there is no other witness that this ran at all. Without it a boot that does not crash is indistinguishable from one where the module was never reached, which cost four emulator cells to learn.
SERDAT equ $dff030
SERDATR equ $dff018
ThisTask equ 276
_LVOAlert equ -108
_LVOSupervisor equ -30
;Bit 31 for deadend, and 'Y' again in the low word so the pending alert is recognisably this module's.
FAULTALERT equ $80000000+FAULTYMARK
FAULTYMARK equ $59 ;'Y', chosen outside kickfault's F and G and outside the hex digits ROM-Wack echoes
    ifnd FAULTVEC
FAULTVEC equ 3
    endc
start:
    dc.l BKMODULE_ID
    dc.w 0
romtag:
    dc.w $4afc
    dc.l 0
    dc.l endskip-romtag
    dc.b 1
    dc.b 1
    dc.b 0
    dc.b 105
    dc.l name-romtag
    dc.l idstring-romtag
    dc.l init-romtag
endskip:
;Every register gets a known value before the fault, so the record's register capture can be CHECKED rather than merely read. The old build's registers were two bytes out of step and nobody noticed across 32 records, because nothing in them was known in advance.
;The address pattern is deliberately ODD, so the same planted value that identifies a7-less a0 is also the address the vector 3 crasher faults on: one number, checkable twice.
;ONE SHOT. The KickTag array and this module both survive the reset the alert causes, so without this the crasher runs again on the boot after and the machine never gets anywhere -- and once kickfault suppresses the guru there is nothing left to stop the loop either. A zero rt_Flags is what InitCode masks before it will run a module, which is the same way kickclaim neuters one it could not give memory to.
init:
    lea romtag(pc),a0
    clr.b 10(a0)
    moveq #FAULTYMARK,d0
    bsr.b sendmark
    movem.l pattern(pc),d0-d7/a0-a6
    ifeq FAULTVEC
;a5 is Alert()'s second argument on 1.3 and is read through, so it points where exec's own trap entry points it: at ThisTask.
    movea.l 4.w,a6
    lea ThisTask(a6),a5
    move.l #FAULTALERT,d7
    jsr _LVOAlert(a6)
    endc
    ifeq FAULTVEC-2
;Bait for the 84berry: nothing a program executes raises a bus error on this machine, so spin at a known PC with the pattern loaded and let the rig assert BERR, which the host does once 'Y' has arrived.
.bait
    bra.b .bait
    endc
    ifeq FAULTVEC-3
;An odd word read. The 68000 and 68010 both detect this on the address, before any bus cycle, so it is an address error on a machine with nothing at $A0000001 just as much as on one that decodes it.
    move.w (a0),d0
    endc
    ifeq FAULTVEC-4
    dc.w $4afc ;ILLEGAL, the one opcode Motorola guarantees will never be anything else
    endc
    ifeq FAULTVEC-5
    divu.w #0,d0
    endc
    ifeq FAULTVEC-6
;d0's low word is negative in the pattern, so the bound never has to be chosen to make this trap.
    chk.w #0,d0
    endc
    ifeq FAULTVEC-7
    move.w #2,ccr ;V, which is the only thing trapv looks at
    trapv
    endc
    ifeq FAULTVEC-10
    dc.w $a000
    endc
    ifeq FAULTVEC-11
    dc.w $f000
    endc
    ifeq FAULTVEC-14
;68010 ONLY. Format 7 is not a frame the 68010 knows how to unstack, which is exactly what vector 14 is for. A 68000 has no format word at all, so this rte would return to a wild PC instead of faulting, and the 68000 half of the grid must not load this one.
;RTE is privileged and checks the CURRENT S bit before it looks at anything it is about to pop, so throwing the frame from wherever init runs is not enough by itself -- go through Supervisor() first, the one door open to a caller that is not already supervisor, same shape as softreset.S.
    movea.l 4.w,a6
    lea.l .fromsuper(pc),a5
    jsr _LVOSupervisor(a6)
.fromsuper
;Supervisor() needed a5 and a6 for the call itself; the pattern goes back in before the fault, so the record still shows every register known.
    movea.l #$a000000b,a5
    movea.l #$a000000d,a6
    move.w #$7000,-(sp)
    pea .taken(pc)
    move.w #$2700,-(sp)
    rte
.taken
    endc
    moveq #0,d0
    rts
sendmark:
    move.w SERDATR,d1
    btst #13,d1
    beq.b sendmark
    and.w #$ff,d0
    or.w #$0100,d0
    move.w d0,SERDAT
    rts
;Found by the host through the movem above rather than duplicated there, so the two cannot drift apart.
pattern:
    dc.l $d00dff00,$d00dff01,$d00dff02,$d00dff03,$d00dff04,$d00dff05,$d00dff06,$d00dff07
    dc.l $a0000001,$a0000003,$a0000005,$a0000007,$a0000009,$a000000b,$a000000d
name:
    dc.b "faultymodule",0
idstring:
    dc.b "faultymodule 1.0",13,10,0
    even
