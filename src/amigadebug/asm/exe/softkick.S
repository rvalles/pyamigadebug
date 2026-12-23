;softkick: the soft kick `amigadebug softkick` does through the debugger, done on the Amiga with no host.
;The kick block is the contract between the two: this incbins and patches the stubs the host installs, through stublayout.i, so either side reads and undoes the other's kick.
;CLI only. It runs on a stack of its own, since the 1.3 Initial CLI has 1600 bytes and 1.3's dos frames every call 1500 below sp; 1.3 has no StackSwap, so tc_SPLower and tc_SPUpper are set by hand.
;a5 = the globals and a6 = ExecBase throughout; every routine keeps both.
    include "stublayout.i"
    include "softkick/sys.i"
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
    lea.l dosname,a1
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
    move.l sp,g_failsp(a5)
    movea.l a2,a0
    move.l d2,d0
    bsr tokenize
    tst.w g_argc(a5)
    beq.b .usage
    lea.l verbs,a2
.verb
    move.l (a2),d0
    beq.b .usage
    movea.l d0,a1
    movea.l g_argv(a5),a0
    bsr sameword
    beq.b .found
    lea.l 16(a2),a2
    bra.b .verb
.found
    movea.l 4(a2),a0
    move.l 8(a2),d0
    bsr parseopts
    move.w o_quiet(a5),g_hold(a5)
    tst.w o_dryrun(a5)
    beq.b .wet
;A dry run shows everything, so QUIET holds nothing back.
    clr.w g_hold(a5)
    lea.l dryrunmsg,a0
    bsr puts
.wet
    movea.l 12(a2),a0
    jsr (a0)
    bra.b exit
.usage
    lea.l usagemsg,a0
    bsr puts
    moveq.l #RETURN_WARN,d0
;d0 = the return code. Closes what the run opened, a directory lock among them, and frees its temporary memory, and on a refusal the memory it had reserved too; then the CLI's own stack back.
exit:
    move.l d0,g_rc(a5)
;QUIET's hold ends here: dropped where the run had nothing to do, written where it did something or failed.
    tst.l d0
    bne.b .told
    tst.w g_idle(a5)
    beq.b .told
    clr.w g_hold(a5)
.told
    bsr release
;A dry run keeps nothing: what it reserved goes back as a refusal's does.
    tst.w o_dryrun(a5)
    beq.b .keep
    st.b g_failed(a5)
    cmpi.l #RETURN_ERROR,g_rc(a5)
    bhs.b .keep
    lea.l drydonemsg,a0
    bsr puts
.keep
    movea.l $4.w,a6
    move.l g_savefree(a5),d0
    beq.b .restored
;A dry run puts the kick block's free space above the mark back as it found it, over the modules it laid there.
    movea.l d0,a0
    movea.l g_savedfrom(a5),a1
    move.l g_savesize(a5),d0
    jsr _LVOCopyMem(a6)
.restored
    bsr cleanup
    movea.l g_task(a5),a0
    movea.l g_oldsp(a5),sp
    move.l g_splower(a5),TC_SPLOWER(a0)
    move.l g_spupper(a5),TC_SPUPPER(a0)
    movea.l g_dos(a5),a1
    jsr _LVOCloseLibrary(a6)
    move.l g_rc(a5),d0
    rts
cleanup:
    movem.l d2/a2,-(sp)
    move.l g_lock(a5),d1
    beq.b .unlocked
    clr.l g_lock(a5)
    movea.l g_dos(a5),a6
    jsr _LVOUnLock(a6)
    movea.l $4.w,a6
.unlocked
    lea.l g_files(a5),a2
    moveq.l #MAXTRACK-1,d2
.file
    move.l (a2),d1
    beq.b .nofile
    clr.l (a2)
    movea.l g_dos(a5),a6
    jsr _LVOClose(a6)
    movea.l $4.w,a6
.nofile
    addq.l #4,a2
    dbra d2,.file
    lea.l g_temps(a5),a2
    move.w g_ntemps(a5),d2
    bsr.b .free
    clr.w g_ntemps(a5)
    tst.b g_failed(a5)
    beq.b .kept
    lea.l g_undo(a5),a2
    move.w g_nundo(a5),d2
    bsr.b .free
    clr.w g_nundo(a5)
.kept
    movem.l (sp)+,d2/a2
    rts
.free
    bra.b .freein
.region
    movea.l (a2)+,a1
    move.l (a2)+,d0
    jsr _LVOFreeMem(a6)
.freein
    dbra d2,.region
    rts
    include "softkick/print.i"
    include "softkick/args.i"
    include "softkick/kickstate.i"
    include "softkick/status.i"
    include "softkick/unkick.i"
    include "softkick/files.i"
    include "softkick/tables.i"
    include "softkick/patches.i"
    include "softkick/place.i"
    include "softkick/arm.i"
    include "softkick/kick.i"
    include "softkick/prepare.i"
    include "softkick/module.i"
    include "softkick/maprom.i"
    include "softkick/hunks.i"
    include "softkick/inflate.i"
    include "softkick/sums.i"
    include "mmuprobe.i"
    include "socketsnap.i"
    include "mmutest.i"
    ifd inflatetest
    include "softkick/inflatetest.i"
    endc
;A verb is four longwords: its name, its option table, its positional's offset in the globals or -1, and its routine; absolute, since the code is past what a 16-bit offset reaches.
verbs:
    ifd inflatetest
    dc.l inflatename
    dc.l noopts
    dc.l o_pos
    dc.l runinflate
    endc
    dc.l kickname
    dc.l kickopts
    dc.l o_pos
    dc.l runkick
    dc.l loadmodulename
    dc.l moduleopts
    dc.l o_modules+POS_MANY
    dc.l runloadmodule
    dc.l mapromname
    dc.l mapromopts
    dc.l o_pos
    dc.l runmaprom
    dc.l preparename
    dc.l prepareopts
    dc.l -1
    dc.l runprepare
    dc.l statusname
    dc.l noopts
    dc.l -1
    dc.l runstatus
    dc.l unkickname
    dc.l noopts
    dc.l -1
    dc.l rununkick
    dc.l fastromverb
    dc.l kickopts
    dc.l -1
    dc.l runfastrom
    dc.l restorename
    dc.l noopts
    dc.l -1
    dc.l runrestore
    dc.l 0
noopts:
    dc.b 0
dosname:
    dc.b "dos.library",0
    ifd inflatetest
inflatename:
    dc.b "INFLATE",0
    endc
kickname:
    dc.b "KICK",0
loadmodulename:
    dc.b "LOADMODULE",0
mapromname:
    dc.b "MAPROM",0
preparename:
    dc.b "PREPARE",0
statusname:
    dc.b "STATUS",0
unkickname:
    dc.b "UNKICK",0
fastromverb:
    dc.b "FASTROM",0
restorename:
    dc.b "RESTOREMEM",0
usagemsg:
    dc.b "usage: softkick KICK <image> [TABLE f] [EXT f] [EXTTABLE f] [TABLES dir] [PATCH f]... [DEST a] [BLOCK a]",10
    dc.b "         [MEMTYPE CHIP|SLOW|FAST|FAST32]",10
    dc.b "         [FRAMES n] [ESCAPE c] [SERPER n] [RETRIES n] [RETRYFRAMES n] [ONESHOT] [NOADDMEM] [INHEADER] [NOFIX] [CRC32|FLETCHER]",10
    dc.b "         [STUBDEBUG] [COOLDEBUG] [RELOCATE | NOMMU | MMUMAP] [SAVE f | INPLACE] [EXEC f] [FORCE] [QUIET] [DRYRUN] [RESET]",10
    dc.b "       softkick KICK EXEC f [BLOCK a] [FRAMES n] [ESCAPE c] [SERPER n] [RETRIES n] [RETRYFRAMES n] [ONESHOT] [NOADDMEM]",10
    dc.b "         [INHEADER] [CRC32|FLETCHER] [STUBDEBUG] [COOLDEBUG] [DRYRUN] [RESET]",10
    dc.b "       softkick LOADMODULE <module>... [PRI n] [TYPE n] [RESIDENT name] [MEMTYPE CHIP|SLOW|FAST|FAST32] [DOWNGRADE] [RESET] [QUIET] [DRYRUN] [STUBDEBUG]",10
    dc.b "         [NOCHECK|CRC32|FLETCHER]",10
    dc.b "       softkick MAPROM <image> [PATCH f]... [NOFIX] [EXACT] [FORCE] [QUIET] [DRYRUN]",10
    dc.b "       softkick FASTROM [DEST a] [BLOCK a] [MEMTYPE FAST32] [FRAMES n] [ESCAPE c] [SERPER n] [ONESHOT] [STUBDEBUG] [DRYRUN] [RESET]",10
    dc.b "       softkick PREPARE [CHIP] [BLOCK a] [FRAMES n] [ESCAPE c] [SERPER n] [STUBDEBUG] [DRYRUN]",10
    dc.b "       softkick STATUS | UNKICK | RESTOREMEM",10,0
    even
;The modules a kick under the MMU puts in its block, carried whole and out of the code, which they would push beyond its 16-bit reach.
    section modules,data
    cnop 0,4
kickmarkstub:
    incbin "kickmark.o"
kickmarkend:
    cnop 0,4
romfixstub:
    incbin "romfixmodule.o"
romfixend:
;MAPROM's routine, run where it lies: nothing it writes is in the memory list.
    cnop 0,4
maprommodule:
    incbin "maprom.o"
    section globals,bss
globals:
    ds.b g_size
    cnop 0,4
stack:
    ds.b STACKSIZE
