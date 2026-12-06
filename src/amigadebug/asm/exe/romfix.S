;romfix [STATUS] [QUIET] [NOAGA]: our own fixes for faults in Commodore's kickstarts 1.2 to 3.1, and on later ones the AA chip set and a 68030's stale TT registers, run from a startup-sequence where SetPatch would be.
;It copies the resident's body, out/romfixmodule.o, into memory and runs its init with a request; the copy stays once a fix is in, as the fixes run from it, except after 3.1, where what it does leaves nothing in it.
;STATUS names what is in: rc 0 when romfix is, WARN when it is not. A run that does nothing (a kickstart before 1.2, a SetPatch or romfix already in, or after 3.1 nothing for it to do) is WARN; one that finds nothing to fix still plants the markers, rc 0.
;NOAGA leaves an AA machine on the chip set it booted with. Run with romfix already in, as after romfixmodule-noaga.o, it still turns AA on unless given NOAGA.
;After 3.1 romfix plants no markers, so a later SetPatch still runs and turns AA on unless it is given NOAGA too.
;CLI only. It runs on a stack of its own, since the 1.3 Initial CLI has 1600 bytes and 1.3's dos frames every call 1500 below sp.
    include "romfix.i"
_LVOSupervisor equ -30
_LVOForbid equ -132
_LVOPermit equ -138
_LVOAllocMem equ -198
_LVOFreeMem equ -210
_LVOGetMsg equ -372
_LVOReplyMsg equ -378
_LVOWaitPort equ -384
_LVOFindPort equ -390
_LVOCloseLibrary equ -414
_LVORawDoFmt equ -522
_LVOOpenLibrary equ -552
_LVOFindSemaphore equ -594
_LVOCopyMem equ -624
_LVOCacheClearU equ -636
_LVOWrite equ -48
_LVOOutput equ -60
LIB_VERSION equ 20
ThisTask equ 276
AttnFlags equ 296
TC_SPLOWER equ 58
TC_SPUPPER equ 62
PR_MSGPORT equ 92
PR_CLI equ 172
RT_INIT equ 22
MEMF_PUBLIC equ 1
RETURN_WARN equ 5
RETURN_ERROR equ 10
RETURN_FAIL equ 20
STACKSIZE equ 4096
LINESIZE equ 160
WORDSIZE equ 16
    rsreset
g_dos rs.l 1
g_out rs.l 1
g_task rs.l 1
g_oldsp rs.l 1
g_splower rs.l 1
g_spupper rs.l 1
g_rc rs.l 1
g_copy rs.l 1
g_args rs.l 4
g_status rs.w 1
g_quiet rs.w 1
g_request rs.b RFQ_SIZE
g_word rs.b WORDSIZE
g_line rs.b LINESIZE
g_size rs.b 0
    section code,code
start:
    movea.l a0,a2
    move.l d0,d2
    movea.l $4.w,a6
    lea.l globals,a5
    movea.l a5,a0
    move.w #g_size/2-1,d0
.clear
    clr.w (a0)+
    dbra d0,.clear
    movea.l ThisTask(a6),a3
    tst.l PR_CLI(a3)
    bne.b .cli
    lea.l PR_MSGPORT(a3),a0
    jsr _LVOWaitPort(a6)
    lea.l PR_MSGPORT(a3),a0
    jsr _LVOGetMsg(a6)
    move.l d0,d2
    jsr _LVOForbid(a6)
    movea.l d2,a1
    jsr _LVOReplyMsg(a6)
    moveq.l #RETURN_FAIL,d0
    rts
.cli
    lea.l dosname(pc),a1
    moveq.l #0,d0
    jsr _LVOOpenLibrary(a6)
    move.l d0,g_dos(a5)
    bne.b .dos
    moveq.l #RETURN_FAIL,d0
    rts
.dos
    movea.l d0,a6
    jsr _LVOOutput(a6)
    move.l d0,g_out(a5)
    movea.l $4.w,a6
    move.l a3,g_task(a5)
    move.l TC_SPLOWER(a3),g_splower(a5)
    move.l TC_SPUPPER(a3),g_spupper(a5)
    move.l sp,g_oldsp(a5)
    lea.l stack,a0
    move.l a0,TC_SPLOWER(a3)
    lea.l STACKSIZE(a0),sp
    move.l sp,TC_SPUPPER(a3)
    lea.l (a2,d2.l),a3
.arg
    bsr nextword
    beq.b .parsed
    lea.l statusword(pc),a1
    bsr sameword
    bne.b .quiet
    st.b g_status(a5)
    bra.b .arg
.quiet
    lea.l quietword(pc),a1
    bsr sameword
    bne.b .noaga
    st.b g_quiet(a5)
    bra.b .arg
.noaga
    lea.l noagaword(pc),a1
    bsr sameword
    bne.b .usage
    bset.b #RFB_NOAGA,g_request+RFQ_FLAGS+1(a5)
    bra.b .arg
.usage
    lea.l usagemsg(pc),a0
    bsr puts
    moveq.l #RETURN_FAIL,d0
    bra.b exit
.parsed
    tst.b g_status(a5)
    beq.b .install
    bsr status
    bra.b exit
.install
    bsr install
;d0 = the return code; then the CLI's own stack back.
exit:
    move.l d0,g_rc(a5)
    movea.l $4.w,a6
    movea.l g_task(a5),a0
    movea.l g_oldsp(a5),sp
    move.l g_splower(a5),TC_SPLOWER(a0)
    move.l g_spupper(a5),TC_SPUPPER(a0)
    movea.l g_dos(a5),a1
    jsr _LVOCloseLibrary(a6)
    move.l g_rc(a5),d0
    rts
;Copies the body, runs its init on our request and reports; d0 = the return code.
install:
    movem.l d2-d3/a2-a3,-(sp)
    move.l #bodyend-body,d0
    moveq.l #MEMF_PUBLIC,d1
    jsr _LVOAllocMem(a6)
    move.l d0,g_copy(a5)
    beq .nomem
    lea.l body(pc),a0
    movea.l d0,a1
    move.l #bodyend-body,d0
    jsr _LVOCopyMem(a6)
    bsr cacheclear
    movea.l g_copy(a5),a1
    addq.l #6,a1
    movea.l a1,a0
    adda.l RT_INIT(a1),a0
    lea.l g_request(a5),a1
    exg.l a0,a1
    jsr (a1)
    moveq.l #0,d3
    lea.l g_request+RFQ_FIXES(a5),a2
    move.w g_request+RFQ_COUNT(a5),d2
    bra.b .fixin
.fix
    move.l RFQ_NAME(a2),g_args(a5)
    move.w RFQ_OUTCOME(a2),d0
    lea.l fixedmsg(pc),a0
    cmpi.w #FX_INSTALLED,d0
    beq.b .say
    lea.l alonemsg(pc),a0
    cmpi.w #FX_NOTFAULTY,d0
    beq.b .say
    lea.l aaonmsg(pc),a0
    cmpi.w #FX_ON,d0
    beq.b .say
    cmpi.w #FX_NOMEM,d0
    bne.b .next
    moveq.l #RETURN_ERROR,d3
    lea.l fixmemmsg(pc),a0
    bsr sayargs
    bra.b .next
.say
    bsr quietargs
.next
    addq.l #RFQ_ENTRY,a2
.fixin
    dbra d2,.fix
    move.w g_request+RFQ_RESULT(a5),d0
    moveq.l #RETURN_WARN,d2
    lea.l kickstartmsg(pc),a0
    cmpi.w #RF_KICKSTART,d0
    beq.b .result
    lea.l oursmsg(pc),a0
    cmpi.w #RF_OURS,d0
    beq.b .ours
    lea.l othermsg(pc),a0
    cmpi.w #RF_OTHER,d0
    beq.b .result
    lea.l aaonlymsg(pc),a0
    cmpi.w #RF_AAONLY,d0
    beq.b .aaonly
    cmpi.w #RF_NOMEM,d0
    beq.b .freenomem
    moveq.l #0,d2
    tst.w g_request+RFQ_INSTALLED(a5)
    bne.b .kept
    lea.l nothingmsg(pc),a0
    bsr quiet
    bra.b .free
.ours
    bsr quiet
    tst.w g_request+RFQ_INSTALLED(a5)
    beq.b .free
    moveq.l #0,d2
    bra.b .kept
.aaonly
    tst.w g_request+RFQ_INSTALLED(a5)
    beq.b .result
    moveq.l #0,d2
    bra.b .free
.result
    bsr quiet
.free
    movea.l g_copy(a5),a1
    move.l #bodyend-body,d0
    jsr _LVOFreeMem(a6)
.kept
    move.l d2,d0
    tst.l d3
    beq.b .done
    move.l d3,d0
.done
    movem.l (sp)+,d2-d3/a2-a3
    rts
.freenomem
    movea.l g_copy(a5),a1
    move.l #bodyend-body,d0
    jsr _LVOFreeMem(a6)
.nomem
    lea.l nomemmsg(pc),a0
    bsr puts
    moveq.l #RETURN_ERROR,d0
    bra.b .done
;Names what is in; d0 = 0 when romfix is, WARN when it is not.
status:
    movem.l d2/a2,-(sp)
    jsr _LVOForbid(a6)
    lea.l semname(pc),a1
    jsr _LVOFindSemaphore(a6)
    movea.l d0,a2
    move.l d0,d2
    lea.l portname(pc),a1
    jsr _LVOFindPort(a6)
    or.l d0,d2
    lea.l port01name(pc),a1
    jsr _LVOFindPort(a6)
    or.l d0,d2
    jsr _LVOPermit(a6)
    lea.l nonemsg(pc),a0
    tst.l d2
    beq.b .warn
    lea.l notoursmsg(pc),a0
    move.l a2,d0
    beq.b .warn
    moveq.l #0,d0
    move.w RS_SEMVER(a2),d0
    move.l d0,g_args(a5)
    move.w RS_SEMREV(a2),d0
    move.l d0,g_args+4(a5)
    movea.l RS_SEMLIST(a2),a2
    tst.l (a2)
    beq.b .warn
    lea.l 8(a2),a0
    lea.l ourname(pc),a1
.same
    cmpm.b (a0)+,(a1)+
    bne.b .other
    tst.b -1(a0)
    bne.b .same
    lea.l insemmsg(pc),a0
    bsr sayargs
.node
    movea.l (a2),a2
    tst.l (a2)
    beq.b .listed
    lea.l 8(a2),a0
    move.l a0,g_args(a5)
    lea.l nodemsg(pc),a0
    bsr sayargs
    bra.b .node
.listed
    moveq.l #0,d0
    bra.b .done
.other
    lea.l notoursmsg(pc),a0
.warn
    bsr puts
    moveq.l #RETURN_WARN,d0
.done
    movem.l (sp)+,d2/a2
    rts
;a3 = the line's end; g_word = the next word, cut at WORDSIZE, and Z set when there is none.
nextword:
    lea.l g_word(a5),a1
    moveq.l #WORDSIZE-2,d1
.skip
    cmpa.l a3,a2
    bhs.b .end
    move.b (a2)+,d0
    cmpi.b #' ',d0
    bls.b .skip
.char
    move.b d0,(a1)+
    cmpa.l a3,a2
    bhs.b .end
    move.b (a2)+,d0
    cmpi.b #' ',d0
    dbls d1,.char
.end
    clr.b (a1)
    tst.b g_word(a5)
    rts
;a1 = a keyword in capitals; Z set when g_word is it, ASCII case ignored.
sameword:
    lea.l g_word(a5),a0
.byte
    move.b (a0)+,d0
    cmpi.b #'a',d0
    blo.b .upper
    cmpi.b #'z',d0
    bhi.b .upper
    subi.b #32,d0
.upper
    cmp.b (a1)+,d0
    bne.b .done
    tst.b d0
    bne.b .byte
.done
    rts
;Output: a0 = a format with no arguments (puts), or with its arguments in g_args (sayargs); quiet and quietargs say nothing under QUIET.
quiet:
    tst.b g_quiet(a5)
    bne.b sayend
puts:
    suba.l a1,a1
    bra.b say
quietargs:
    tst.b g_quiet(a5)
    bne.b sayend
sayargs:
    lea.l g_args(a5),a1
say:
    movem.l d2-d3/a2-a3/a6,-(sp)
    lea.l putch(pc),a2
    lea.l g_line(a5),a3
    movea.l $4.w,a6
    jsr _LVORawDoFmt(a6)
    lea.l g_line(a5),a0
    move.l a0,d2
.length
    tst.b (a0)+
    bne.b .length
    move.l a0,d3
    sub.l d2,d3
    subq.l #1,d3
    move.l g_out(a5),d1
    beq.b .done
    movea.l g_dos(a5),a6
    jsr _LVOWrite(a6)
.done
    movem.l (sp)+,d2-d3/a2-a3/a6
sayend:
    rts
putch:
    move.b d0,(a3)+
    rts
;Clears the CPU's caches over the copied body: CacheClearU from 2.04, by hand on a 68020/030 before it.
cacheclear:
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
dosname:
    dc.b "dos.library",0
semname:
    dc.b $ab," SetPatch ",$bb,0
portname:
    dc.b "SetPatch Port",0
port01name:
    dc.b "SetPatch-01",0
ourname:
    dc.b "romfix",0
statusword:
    dc.b "STATUS",0
quietword:
    dc.b "QUIET",0
noagaword:
    dc.b "NOAGA",0
usagemsg:
    dc.b "usage: romfix [STATUS] [QUIET] [NOAGA]",10,0
fixedmsg:
    dc.b "romfix: fixed %s",10,0
alonemsg:
    dc.b "romfix: left %s alone, its code not being the faulty ROM's",10,0
fixmemmsg:
    dc.b "romfix: no memory to fix %s",10,0
kickstartmsg:
    dc.b "romfix: nothing done, as it fixes no kickstart before 1.2",10,0
aaonlymsg:
    dc.b "romfix: nothing done, as after 3.1 it only turns the AA chip set on and clears a 68030's stale TT registers",10,0
aaonmsg:
    dc.b "romfix: found AGA already on",10,0
oursmsg:
    dc.b "romfix: already in",10,0
othermsg:
    dc.b "romfix: nothing done, as a SetPatch is already in",10,0
nothingmsg:
    dc.b "romfix: nothing to fix on this kickstart",10,0
nomemmsg:
    dc.b "romfix: not enough memory",10,0
nonemsg:
    dc.b "romfix: not in, nor any SetPatch",10,0
notoursmsg:
    dc.b "romfix: not in; a SetPatch is",10,0
insemmsg:
    dc.b "romfix %ld.%ld is in",10,0
nodemsg:
    dc.b "  %s",10,0
    even
;The resident's body, run from a copy: this one goes when the command is unloaded.
body:
    incbin "romfixmodule.o"
bodyend:
    section globals,bss
globals:
    ds.b g_size
    cnop 0,4
stack:
    ds.b STACKSIZE
