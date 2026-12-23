    include "stublayout.i"
;Points the CPU's fault vectors at the debugger, so a crash parks the machine with its own frame still on the supervisor stack instead of reaching Alert.
;The DEL-during-blink route cannot reach such a frame at all: a dead-end alert resets SSP to the top of the system stack before blinking. See task #35.
;The group is every fault vector exec leaves on its own generic ladder of two-byte stubs, which is what the host's traps subcommand hooks by default. Vector 24 as well as 2 because of MC68000UM 6.3.4: a BERR asserted during an interrupt acknowledge cycle takes the spurious interrupt vector, not the bus error one, and exec ignores those, which is why most BERRs at an idle prompt appear to do nothing.
;Each stub pushes its own vector number, so XCPT afterwards says which one happened.
;ROM-Wack's shared exception entry begins move.l #$F1E2D3C4,-(sp) and expects the vector number pushed already, exactly as for setnmi's level-7 stub.
;No debounce, unlike setnmi: none of these chatter the way a mechanical button does, and per MC68000UM 5.4.4 a second bus error during exception processing is a double bus fault no stub could survive.
;SAD kickstarts need no stub: SAD's crash entry already begins move.l #$53414421,-(sp), so every vector points straight at it, at the cost of not telling the causes apart.
;One AllocMem per stub rather than one block for all of them, so the host's "traps unhook" can free them one at a time.
_LVOFindResident equ -96
_LVOAllocMem equ -198
rt_EndSkip equ 6
SCANPAST equ $400
SCANWORDS equ ($2000+SCANPAST)/2
MEMF_PUBLIC equ 1
;ERROR when nothing could be installed, as setnmi.
RETURN_ERROR equ 10
AttnFlags equ 296
FPUBITS equ $00F0 ;68881, 68882, FPU40, and the 68060's built-in one
LINEF equ 11 ;the FPU's escape rather than a fault where one is fitted, so it is left alone there
;AROS IS REFUSED RATHER THAN GUESSED AT. The arossad stub's three entries carry FIXED causes -- 31 for NMI, 47 for the borrowed TRAP #15, 9 for trace -- so there is no general exception entry that could record which trap actually fired. Pointing the trap group at it would reach the debugger while reporting the wrong cause, which the host's classification and gdbserver's signal mapping both believe. Refusing is honest; misreporting is not.
;Giving AROS real trap coverage needs a fourth stub entry that saves the vector number, which is a change to arossad.S and to the host that reads it.
start:
    movea.l $4,a6
    bsr isaros
    beq .fail
    bsr getvbr
    movea.l d0,a5
    moveq.l #0,d4
    move.w AttnFlags(a6),d0
    andi.w #FPUBITS,d0
    beq.b .nofpu
    moveq.l #1,d4
.nofpu
    lea.l execname(pc),a1
    jsr _LVOFindResident(a6)
    tst.l d0
    beq .fail
    movea.l d0,a0
;The scan starts SCANPAST above exec's rt_EndSkip and walks down SCANWORDS words: 3.0's exec keeps SAD behind its resident, its NMI entry $19A above (39.106 and 39.65), where every other kickstart's entry lies below.
    movea.l rt_EndSkip(a0),a0
    lea.l SCANPAST(a0),a0
    move.l #SCANWORDS-1,d2
.scan
    subq.l #2,a0
    cmp.l #$2f3cf1e2,(a0)
    bne.b .scannext
    cmp.w #$d3c4,4(a0)
    beq.b .foundwack
.scannext
    dbra d2,.scan
    lea.l SCANWORDS*2(a0),a0 ;the scan walked back exactly SCANWORDS words; retry from the top
    move.l #SCANWORDS-1,d2
.sadscan
    subq.l #2,a0
    cmp.l #$2f3c5341,(a0)
    bne.b .sadnext
    cmp.w #$4421,4(a0)
    beq.b .foundsad
.sadnext
    dbra d2,.sadscan
    bra .fail
.foundsad
    movea.l a0,a3
    lea.l vectors(pc),a4
    moveq.l #VECCOUNT-1,d5
.sadloop
    move.l (a4)+,d2
    cmp.l #LINEF,d2
    bne.b .sadtake
    tst.l d4
    bne.b .sadskip
.sadtake
    move.l d2,d1
    lsl.l #2,d1
    move.l a3,d0
    bsr vecput
.sadskip
    dbra d5,.sadloop
    moveq.l #0,d0
    rts
.foundwack
    movea.l a0,a3
    lea.l vectors(pc),a4
    moveq.l #VECCOUNT-1,d5
.wackloop
    move.l (a4)+,d2
    cmp.l #LINEF,d2
    bne.b .wacktake
    tst.l d4
    bne.b .wackskip
.wacktake
    move.l d2,d1
    lsl.l #2,d1
    move.l 0(a5,d1.l),d3
    beq.b .wackalloc
    btst #0,d3
    bne.b .wackalloc ;odd: not ours, and not safe to dereference either
    movea.l d3,a1
    cmp.l #TRAP_MAGIC,TRAP_OFF_MAGIC(a1)
    beq.b .wackskip
.wackalloc
    move.l #TRAP_STUBSIZE,d0
    move.l #MEMF_PUBLIC,d1
    jsr _LVOAllocMem(a6)
    tst.l d0
    beq.b .fail
    movea.l d0,a1
    lea.l stub(pc),a0
    move.l #TRAP_STUBSIZE-1,d1
.copy
    move.b (a0)+,(a1)+
    dbra d1,.copy
    movea.l d0,a1
    move.l d2,TRAP_OFF_CAUSE(a1)
    move.l a3,TRAP_OFF_ENTRY(a1)
    move.l d3,TRAP_OFF_ORIG(a1)
    move.l d0,-(sp)
    bsr cacheclear
    move.l (sp)+,d0
    ;The vector last, so a fault part way through cannot land on a half-built stub.
    move.l d2,d1
    lsl.l #2,d1
    bsr vecput
.wackskip
    dbra d5,.wackloop
    moveq.l #0,d0
    rts
.fail
    moveq.l #RETURN_ERROR,d0
    rts
execname:
    dc.b "exec.library",0
    even
vectors:
    dc.l 2,3,4,5,6,7,10,11,14,15,24
VECCOUNT equ 11
;The template, copied once per vector. The cause and the jump target are patched afterwards; the rest is position independent.
;The cause longword is the bare vector number, matching what the guru path leaves as XCPT rather than the $80000002 alert code the blink-loop entry shows.
stub:
stubcauseop:
    move.l #0,-(sp)
stubentryop:
    jmp $deadbeef
stubmagic:
    dc.l TRAP_MAGIC
stuborig:
    dc.l 0
stubend:
    include "arosdetect.i"
    include "getvbr.i"
    include "vecput.i"
    include "cacheclear.i"
