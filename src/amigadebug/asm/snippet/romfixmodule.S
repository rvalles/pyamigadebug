;romfix: our own fixes for faults in Commodore's kickstarts 1.2 to 3.1, each written from the fault in the ROM, none from SetPatch's code.
;One body, two deliveries: a resident by `softkick loadmodule out/romfixmodule.o`, and C:romfix, which incbins this and calls init itself.
;It also plants the markers every Commodore SetPatch looks for before patching, so none of theirs lands on ours; on exec 41 and up it plants none, since Hyperion's SetPatch loads those ROMs' updates, and runs only what fixes no ROM code: the AA chip set and a 68030's stale TT registers.
;Never written at run time: kickguard re-checks a module body at every reset, so what a boot makes lives in memory that boot allocates.
    include "stublayout.i"
    include "romfix.i"
_LVOSupervisor equ -30
_LVOForbid equ -132
_LVOPermit equ -138
_LVOAllocMem equ -198
_LVOFreeMem equ -210
_LVOAddTail equ -246
_LVOEnqueue equ -270
_LVOFindName equ -276
_LVOAddPort equ -354
_LVORemPort equ -360
_LVOFindPort equ -390
_LVOSetFunction equ -420
_LVOInitSemaphore equ -558
_LVOFindSemaphore equ -594
_LVOCopyMem equ -624
_LVOCacheClearU equ -636
LN_TYPE equ 8
LN_PRI equ 9
LN_NAME equ 10
LIB_VERSION equ 20
LIB_REVISION equ 22
AttnFlags equ 296
ResourceList equ 336
DeviceList equ 350
LibList equ 378
SemaphoreList equ 532
NT_MSGPORT equ 4
PA_IGNORE equ 2
MP_FLAGS equ 14
MP_SIGTASK equ 16
MP_MSGLIST equ 20
MEMF_PUBLIC equ 1
MEMF_CLEAR equ $10000
;The Makefile's romfixmodule-noaga.o is the resident that keeps an AA machine on the chip set it booted with, as C:romfix NOAGA does.
    ifd ROMFIX_NOAGA
ROMFIX_OPTIONS equ 1<<RFB_NOAGA
    else
ROMFIX_OPTIONS equ 0
    endc
start:
    dc.l BKMODULE_ID
    dc.w 0
romtag:
    dc.w $4afc
    dc.l 0
    dc.l endskip-romtag
;Every exec from 1.2 to 3.1 initialises a tag in each class it shares a flag with, so 2.0 and up run init a second time once dos.library is up.
    dc.b 1|4 ;RTF_COLDSTART|RTF_AFTERDOS
    dc.b ROMFIX_VERSION
    dc.b 0
;After console.device (5), the last module a fix patches; before syscheck (-35) and the boot.
    dc.b ROMFIX_PRI
    dc.l name-romtag
    dc.l idstring-romtag
    dc.l init-romtag
endskip:
;a0 = 0 from InitResident, or C:romfix's request, which gets both passes at once.
init:
    movem.l d2-d7/a2-a6,-(sp)
    movea.l a0,a4
    movea.l $4.w,a6
    moveq.l #RF_KICKSTART,d7
    cmpi.w #33,LIB_VERSION(a6)
    blo.b .out
    jsr _LVOForbid(a6)
    lea.l LibList(a6),a0
    lea.l dosname(pc),a1
    jsr _LVOFindName(a6)
    move.l d0,d6
    lea.l semname(pc),a1
    jsr _LVOFindSemaphore(a6)
    tst.l d0
    beq.b .unmarked
    cmpi.w #40,LIB_VERSION(a6)
    bhi.b .other
    movea.l d0,a5
    bsr isours
    bne.b .other
    moveq.l #RF_OURS,d7
    move.l a4,d0
    bne.b .again
    tst.l d6
    beq.b .permit
    moveq.l #RF_DONE,d7
    moveq.l #PASS_DOS,d0
    bsr runfixes
    bra.b .permit
.again
    moveq.l #PASS_AGAIN,d0
    bsr runfixes
    bra.b .permit
.unmarked
    lea.l portname(pc),a1
    jsr _LVOFindPort(a6)
    tst.l d0
    bne.b .other
    lea.l port01name(pc),a1
    jsr _LVOFindPort(a6)
    tst.l d0
    beq.b .free
;kickmark's, marked by an mp_SigTask that is its own address inverted, is no other SetPatch: it comes down where ours go up, and stays on exec 41 and up, where none do.
    movea.l d0,a1
    not.l d0
    cmp.l MP_SIGTASK(a1),d0
    bne.b .other
    cmpi.w #40,LIB_VERSION(a6)
    bhi.b .free
    move.l a1,-(sp)
    jsr _LVORemPort(a6)
    movea.l (sp)+,a1
    moveq.l #KICKMARK_PORTSIZE,d0
    jsr _LVOFreeMem(a6)
.free
    cmpi.w #40,LIB_VERSION(a6)
    bhi.b .newexec
    moveq.l #RF_NOMEM,d7
    bsr plant
    beq.b .permit
    moveq.l #RF_DONE,d7
    moveq.l #PASS_COLD,d0
    bsr runfixes
    tst.l d6
    beq.b .permit
    moveq.l #PASS_DOS,d0
    bsr runfixes
    bra.b .permit
;No markers, so a5 = 0 lists no fix, and nothing tells a second call from a first: each runs one pass, the cold one until dos.library is up.
.newexec
    suba.l a5,a5
    moveq.l #RF_AAONLY,d7
    moveq.l #PASS_COLD41,d0
    tst.l d6
    beq.b .pass41
    moveq.l #PASS_DOS41,d0
.pass41
    bsr runfixes
    bra.b .permit
.other
    moveq.l #RF_OTHER,d7
.permit
    jsr _LVOPermit(a6)
.out
    move.l a4,d0
    beq.b .done
    move.w d7,RFQ_RESULT(a4)
.done
    movem.l (sp)+,d2-d7/a2-a6
    moveq.l #0,d0
    rts
;a5 = a semaphore of SetPatch's name; Z set when romfix made it, its first node naming romfix.
isours:
    movea.l RS_SEMLIST(a5),a0
    tst.l (a0)
    beq.b .no
    addq.l #8,a0
    lea.l name(pc),a1
.same
    cmpm.b (a0)+,(a1)+
    bne.b .done
    tst.b -1(a0)
    bne.b .same
.done
    rts
.no
    moveq.l #1,d0
    rts
;The three markers, in one block that a5 points at; Z set, and a5 = 0, when there was no memory.
plant:
    move.l #RS_SIZE,d0
    bsr rf_alloc
    movea.l d0,a5
    beq.b .done
    movea.l a5,a0
    jsr _LVOInitSemaphore(a6)
    movea.l a5,a2
    lea.l RS_SEMNAME(a5),a1
    lea.l semname(pc),a0
    bsr.b .name
    move.b #-127,LN_PRI(a5)
    lea.l RS_SEMLIST(a5),a0
    bsr.b newlist
    lea.l RS_NODENAME(a5),a1
    lea.l name(pc),a0
.node
    move.b (a0)+,(a1)+
    bne.b .node
    lea.l RS_SEMLIST(a5),a0
    lea.l RS_NODE(a5),a1
    jsr _LVOAddTail(a6)
    move.w #ROMFIX_VERSION,RS_SEMVER(a5)
    move.w #ROMFIX_REVISION,RS_SEMREV(a5)
;AddSemaphore does not work on exec 33 and 34, as its autodoc says, so the semaphore is queued by hand.
    lea.l SemaphoreList(a6),a0
    movea.l a5,a1
    jsr _LVOEnqueue(a6)
    lea.l RS_PORT(a5),a2
    lea.l RS_PORTNAME(a5),a1
    lea.l portname(pc),a0
    bsr.b .port
    move.w #ROMFIX_VERSION,RS_PORTVER(a5)
    move.w #ROMFIX_REVISION,RS_PORTREV(a5)
    lea.l RS_PORTENTRY(a5),a0
    move.l a0,RS_PORTTABLE(a5)
    moveq.l #4,d0
    move.l d0,RS_PORTSTRIDE(a5)
    movea.l a2,a1
    jsr _LVOAddPort(a6)
    lea.l RS_PORT01(a5),a2
    lea.l RS_PORT01NAME(a5),a1
    lea.l port01name(pc),a0
    bsr.b .port
    movea.l a2,a1
    jsr _LVOAddPort(a6)
    move.l a5,d0
.done
    rts
;a2 = a cleared port, a0 = its name, a1 = where in the block the name goes.
.port
    bsr.b .name
    move.b #NT_MSGPORT,LN_TYPE(a2)
    move.b #PA_IGNORE,MP_FLAGS(a2)
    lea.l MP_MSGLIST(a2),a0
    bra.b newlist
;a2 = a node, a0 = its name, a1 = where in the block the name goes.
.name
    move.l a1,LN_NAME(a2)
    bra.b copyname
;a0 = a list to make empty, as NDK 1.3's NEWLIST macro expands.
newlist:
    move.l a0,(a0)
    addq.l #4,(a0)
    clr.l 4(a0)
    move.l a0,8(a0)
    rts
copyname:
    move.b (a0)+,(a1)+
    bne.b copyname
    rts
;d0 = PASS_COLD, PASS_DOS or PASS_AGAIN: every fix of that pass, gated, installed and named in the semaphore's list; a4 = the request, or 0. a5 and a6 kept.
runfixes:
    movem.l d2-d7/a2-a4,-(sp)
    move.w d0,d5
    lea.l fixtable(pc),a2
.fix
    tst.w FT_GATE(a2)
    beq.b .end
    move.w FT_PASS(a2),d0
    and.w d5,d0
    beq.b .next
    lea.l fixtable(pc),a0
    adda.w FT_GATE(a2),a0
    bsr.b .call
    bne.b .outcome
    lea.l fixtable(pc),a0
    adda.w FT_INSTALL(a2),a0
    bsr.b .call
    bne.b .outcome
    move.l a5,d0
    beq.b .listed
    lea.l fixtable(pc),a0
    adda.w FT_NAME(a2),a0
    bsr.b addnode
.listed
    moveq.l #FX_INSTALLED,d0
    move.l a4,d1
    beq.b .next
    addq.w #1,RFQ_INSTALLED(a4)
.outcome
    move.l a4,d1
    beq.b .next
    move.w RFQ_COUNT(a4),d1
    cmpi.w #RFQ_MAXFIXES,d1
    bhs.b .next
    addq.w #1,RFQ_COUNT(a4)
    lsl.w #3,d1
    lea.l RFQ_FIXES(a4,d1.w),a1
    move.w d0,RFQ_OUTCOME(a1)
    lea.l fixtable(pc),a0
    adda.w FT_NAME(a2),a0
    move.l a0,RFQ_NAME(a1)
.next
    addq.l #FT_SIZE,a2
    bra.b .fix
.end
    bsr rf_cacheclear
    movem.l (sp)+,d2-d7/a2-a4
    rts
;A fix's gate or install at a0, which may change any register but a5, a6 and sp; d0 its outcome, with Z set for FX_INSTALLED.
.call
    movem.l d5/a2/a4,-(sp)
    jsr (a0)
    movem.l (sp)+,d5/a2/a4
    tst.l d0
    rts
;a0 = a fix's name, given a node of its own on the semaphore's list, which is how SetPatch's own report and romfix STATUS read what is in.
addnode:
    movem.l a2-a3,-(sp)
    movea.l a0,a2
.length
    tst.b (a0)+
    bne.b .length
    move.l a0,d0
    sub.l a2,d0
    addq.l #8,d0
    bsr.b rf_alloc
    beq.b .done
    movea.l d0,a3
    movea.l a2,a0
    lea.l 8(a3),a1
    bsr.b copyname
    lea.l RS_SEMLIST(a5),a0
    movea.l a3,a1
    jsr _LVOAddTail(a6)
.done
    movem.l (sp)+,a2-a3
    rts
;The helpers a fix may call. Each keeps every register but d0-d1/a0-a1, and a6 = ExecBase on entry.
;d0 = a size; d0 and a0 = that much public memory, cleared, or 0 (Z set).
rf_alloc:
    move.l #MEMF_PUBLIC|MEMF_CLEAR,d1
    jsr _LVOAllocMem(a6)
    movea.l d0,a0
    tst.l d0
    rts
;a0 = code and its data, d0 = their length; d0 and a0 = a copy in public memory, or 0 (Z set). The framework clears the caches once its pass is done.
rf_copy:
    movem.l d0/a0,-(sp)
    bsr.b rf_alloc
    beq.b .none
    movea.l d0,a1
    movea.l 4(sp),a0
    move.l (sp),d0
    move.l a1,4(sp)
    jsr _LVOCopyMem(a6)
    addq.l #4,sp
    move.l (sp)+,d0
    movea.l d0,a0
    rts
.none
    addq.l #8,sp
    rts
;a1 = a name; d0 and a0 = the library, device or resource of that name, or 0 (Z set). Called under the framework's Forbid.
rf_findlib:
    lea.l LibList(a6),a0
    bra.b rf_find
rf_finddev:
    lea.l DeviceList(a6),a0
    bra.b rf_find
rf_findres:
    lea.l ResourceList(a6),a0
rf_find:
    jsr _LVOFindName(a6)
    movea.l d0,a0
    tst.l d0
    rts
;d0 = the RFB_ options in force, from C:romfix's request in a4 as the gate or install was entered, else those the resident was built with.
rf_options:
    moveq.l #ROMFIX_OPTIONS,d0
    move.l a4,d1
    beq.b .done
    move.w RFQ_FLAGS(a4),d0
.done
    rts
;a0 = a library; d0 = the lowest version.revision with the fault, d1 = the highest, each as version<<16|revision. d0 = FX_INSTALLED inside the window, else FX_OTHERROM; Z set inside.
rf_window:
    move.l LIB_VERSION(a0),a1
    cmpa.l d0,a1
    blo.b .outside
    cmpa.l d1,a1
    bhi.b .outside
    moveq.l #FX_INSTALLED,d0
    rts
.outside
    moveq.l #FX_OTHERROM,d0
    rts
;a0 = a library, d0 = one of its LVOs (negative); a0 = where that vector jumps, or 0 (Z set) when it is not an absolute jmp.
rf_target:
    adda.w d0,a0
    cmpi.w #$4ef9,(a0)+
    bne.b .none
    movea.l (a0),a0
    move.l a0,d0
    rts
.none
    suba.l a0,a0
    moveq.l #0,d0
    rts
;a0 = an address, a1 = the bytes expected there, d0 = their count; Z set when every one is there. For bytes of our own: the ROM's are known by rf_sig.
rf_same:
    tst.w d0
    beq.b .done
    subq.w #1,d0
.byte
    cmpm.b (a0)+,(a1)+
    dbne d0,.byte
.done
    rts
;a0 = code, a1 = a signature; Z set when the code has it. A fix knows the ROM's code by this alone, and holds none of it.
;A signature is (offset,length) word pairs of the bytes that count, offsets from a0 and signed, a zero length ending them, then those bytes' CRC-32 in that order (reflected, all ones in and out), at an even address.
rf_sig:
    movem.l d2/a2,-(sp)
    movea.l a0,a2
    moveq.l #-1,d1
.chunk
    movea.l a2,a0
    adda.w (a1)+,a0
    move.w (a1)+,d2
    beq.b .end
    subq.w #1,d2
.byte
    move.b (a0)+,d0
    eor.b d0,d1
    moveq.l #7,d0
.bit
    lsr.l #1,d1
    bcc.b .zero
    eori.l #$edb88320,d1
.zero
    dbra d0,.bit
    dbra d2,.byte
    bra.b .chunk
.end
    not.l d1
    cmp.l (a1),d1
    movem.l (sp)+,d2/a2
    rts
;a0 = a copy rf_copy made, a1 = the ROM code a signature answered for, a2 = (to,from,length) word triples, a zero length ending them: each stretch of the ROM's own bytes goes into the copy. Changes only d0.
;So a replacement that is the ROM's routine with a change holds only the change. A fill takes only bytes its signature sums.
rf_fill:
    movem.l a2-a4,-(sp)
.next
    movea.l a0,a3
    adda.w (a2)+,a3
    movea.l a1,a4
    adda.w (a2)+,a4
    move.w (a2)+,d0
    beq.b .done
    subq.w #1,d0
.byte
    move.b (a4)+,(a3)+
    dbra d0,.byte
    bra.b .next
.done
    movem.l (sp)+,a2-a4
    rts
;Clears the CPU's caches over code a fix copied: CacheClearU from 2.04, by hand on a 68020/030 before it.
rf_cacheclear:
    cmpi.w #37,LIB_VERSION(a6)
    blo.b .old
    jmp _LVOCacheClearU(a6)
.old
    btst.b #1,AttnFlags+1(a6)
    beq.b .done
    move.l a5,-(sp)
    lea.l .clear(pc),a5
    jsr _LVOSupervisor(a6)
    movea.l (sp)+,a5
.done
    rts
.clear
    machine 68020
    movec cacr,d0
    ori.w #$0808,d0
    movec d0,cacr
    machine 68000
    rte
    include "romfix/shared-semaphores.i"
    include "romfix/exall-replacement.i"
    include "romfix/cia-priority.i"
    include "romfix/console-bell.i"
    include "romfix/dos-open.i"
    include "romfix/console-cmd-clear.i"
    include "romfix/set-loadrgb4.i"
    include "romfix/blitter-interrupts.i"
    include "romfix/intuition-iaddress.i"
    include "romfix/monitor-database.i"
    include "romfix/disk-resource-giveunit.i"
    include "romfix/alert.i"
    include "romfix/layers-deletelayer.i"
    include "romfix/allocentry.i"
    include "romfix/freemem-cache.i"
    include "romfix/userstate.i"
    include "romfix/findname.i"
    include "romfix/fpu-vectors.i"
    include "romfix/memory-pools.i"
    include "romfix/aga-modes.i"
    include "romfix/bltbitmap-d7.i"
    include "romfix/writechunkypixels.i"
    include "romfix/exall-errorreport.i"
    include "romfix/tt-registers.i"
;A fix is four words: its gate, install and name as offsets from fixtable, then its pass.
FT_GATE equ 0
FT_INSTALL equ 2
FT_NAME equ 4
FT_PASS equ 6
FT_SIZE equ 8
FIX macro
    dc.w \1_gate-fixtable
    dc.w \1_install-fixtable
    dc.w \1_name-fixtable
    dc.w \1_pass
    endm
fixtable:
    FIX ss
    FIX exa
    FIX cp
    FIX cb
    FIX dop
    FIX ccl
    FIX sl
    FIX bi
    FIX ia
    FIX mdb
    FIX dgu
    FIX alt
    FIX ldl
    FIX ae
    FIX fmc
    FIX ust
    FIX fnm
    FIX fpv
    FIX pl
    FIX agm
    FIX agb
    FIX bbd
    FIX wcp
    FIX xer
    FIX ttr
    dc.w 0
dosname:
    dc.b "dos.library",0
semname:
    dc.b $ab," SetPatch ",$bb,0
portname:
    dc.b "SetPatch Port",0
port01name:
    dc.b "SetPatch-01",0
name:
    dc.b "romfix",0
    dc.b "$VER: "
idstring:
    romfixid
    even
