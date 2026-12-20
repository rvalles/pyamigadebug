;LOADMODULE, cli/softkick.py's runloadmodule: a resident module registered to run on every kicked boot, or against the ROM in the socket on every boot behind the module guard.
;Three homes: the kick block's free space when a kick is armed, a chip chunk of its own carrying a MemList and tag array against the ROM, or with MEMTYPE a body apart, claimed at boot by kickclaim.
;Several modules in one run, each registered as it would be alone; one whose name and IdString the tag array holds already is left as it is, so a Startup-Sequence can run the same line at every boot.
;A file of several Residents registers them all, as a ROM update's does, unless RESIDENT names one; against the ROM each one after the first gets a chunk of its own naming it.
moduleopts:
    dc.b OPT_NUMBER,0
    dc.w o_pri
    dc.b "PRI",0
    even
    dc.b OPT_NUMBER,0
    dc.w o_type
    dc.b "TYPE",0
    even
    dc.b OPT_STRING,0
    dc.w o_resident
    dc.b "RESIDENT",0
    even
    dc.b OPT_STRING,0
    dc.w o_memtype
    dc.b "MEMTYPE",0
    even
    dc.b OPT_SWITCH,0
    dc.w o_downgrade
    dc.b "DOWNGRADE",0
    even
    dc.b OPT_SWITCH,0
    dc.w o_reset
    dc.b "RESET",0
    even
    dc.b OPT_SWITCH,0
    dc.w o_quiet
    dc.b "QUIET",0
    even
    dc.b OPT_SWITCH,0
    dc.w o_dryrun
    dc.b "DRYRUN",0
    even
    dc.b OPT_SWITCH,0
    dc.w o_stubdebug
    dc.b "STUBDEBUG",0
    even
    dc.b OPT_SWITCH,0
    dc.w o_nocheck
    dc.b "NOCHECK",0
    even
    dc.b OPT_SWITCH,0
    dc.w o_crc32
    dc.b "CRC32",0
    even
    dc.b OPT_SWITCH,0
    dc.w o_fletcher
    dc.b "FLETCHER",0
    even
    dc.b 0
    even
runloadmodule:
    movem.l d2/a2,-(sp)
    move.w o_nmodules(a5),d2
    bne.b .named
    lea.l nomodulemsg(pc),a0
    bra refuse0
.named
    moveq.l #0,d0
    add.w o_nocheck(a5),d0
    add.w o_crc32(a5),d0
    add.w o_fletcher(a5),d0
    cmpi.w #1,d0
    bls.b .onecheck
    lea.l threechecksmsg(pc),a0
    bra refuse0
.onecheck
    tst.l o_resident(a5)
    seq.b d0
    ext.w d0
    move.w d0,o_allres(a5)
    cmpi.w #1,d2
    beq.b .single
    tst.w o_prigiven(a5)
    bne.b .forone
    tst.w o_typegiven(a5)
    bne.b .forone
    tst.l o_resident(a5)
    beq.b .single
.forone
    moveq.l #0,d0
    move.w d2,d0
    move.l d0,g_args(a5)
    lea.l foronemsg(pc),a0
    bra refuseargs
.single
    bsr memtypeoption
    move.l d0,k_want(a5)
    clr.w m_added(a5)
    clr.w m_waiting(a5)
;The triple as this run leaves it, which a dry run keeps only here: each module chains onto the one before it.
    move.l KickMemPtr(a6),g_kmem(a5)
    move.l KickTagPtr(a6),g_ktags(a5)
    move.l KickCheckSum(a6),g_ksum(a5)
    lea.l o_modules(a5),a2
    bra.b .modulein
.module
    move.l (a2)+,o_pos(a5)
    bsr loadone
.modulein
    dbra d2,.module
;RESET only where a module named does not run yet, so the line that registered them finds them all running after the reset it made.
    move.w m_added(a5),d0
    add.w m_waiting(a5),d0
    bne.b .pending
;Every module named runs already, as a Startup-Sequence finds them at every boot but the first: what QUIET keeps silent, since a console opened before IPrefs holds up its screen.
    move.w #1,g_idle(a5)
    tst.w o_reset(a5)
    beq.b .done
    lea.l allranmsg(pc),a0
    bsr puts
    bra.b .done
.pending
    tst.w o_reset(a5)
    beq.b .done
    bsr settle
    bne.b .notnow
    lea.l moduleresetmsg(pc),a0
    bsr puts
    bsr rebootnow
.notnow
    lea.l notnowmsg,a0
    bsr puts
    movem.l (sp)+,d2/a2
    moveq.l #RETURN_WARN,d0
    rts
.done
    movem.l (sp)+,d2/a2
    moveq.l #0,d0
    rts
;o_pos's module, registered as LOADMODULE registers one.
loadone:
    movem.l d2-d7/a2-a4,-(sp)
    lea.l m_block(a5),a0
    moveq.l #(m_added-m_block)/2-1,d0
.clear
    clr.w (a0)+
    dbra d0,.clear
    bsr snapheads
    bsr findstub
    move.l a0,m_block(a5)
    beq.b .wet
    tst.w o_dryrun(a5)
    beq.b .wet
    bsr dryblock
.wet
    movea.l o_pos(a5),a0
    bsr loadfile
    move.l a0,m_file(a5)
    move.l d0,m_filesize(a5)
    move.l d0,m_size(a5)
    cmpi.l #4,d0
    blo.b .sized
    cmpi.l #HUNK_HEADER,(a0)
    bne.b .flatfile
    move.w #1,m_ishunk(a5)
    move.l a0,k_src+SR_MEM(a5)
    move.l d0,k_src+SR_SIZE(a5)
    move.l o_pos(a5),k_src+SR_PATH(a5)
    bsr hunkscan
    move.l d0,m_size(a5)
;BlizKick documents that only its first hunk is used and must be PC-relative, so it is laid out alone.
    lea.l g_hunks(a5),a1
    cmpi.l #4,HK_DATALEN(a1)
    blo.b .sized
    movea.l m_file(a5),a0
    adda.l HK_DATA(a1),a0
    cmpi.l #BKMODULE_ID,(a0)
    bne.b .sized
    move.w #1,m_blizkick(a5)
    move.w #1,g_nhunks(a5)
    move.l HK_SIZE(a1),m_size(a5)
    bra.b .sized
;A flat file is a BlizKick module when it starts with the id, as the host's blizkicktag reads one.
.flatfile
    cmpi.l #BKMODULE_ID,(a0)
    bne.b .sized
    move.w #1,m_blizkick(a5)
.sized
    tst.l m_block(a5)
    bne.b .strong
    cmpi.w #33,LIB_VERSION(a6)
    bhs.b .strong
    move.l MaxLocMem(a6),d0
    cmpi.l #$80000,d0
    bls.b .strong
    lea.l g_args(a5),a1
    moveq.l #0,d1
    move.w LIB_VERSION(a6),d1
    move.l d1,(a1)+
    move.l d0,(a1)+
    lea.l weakmsg(pc),a0
    bsr printargs
.strong
    clr.l m_guard(a5)
    tst.l m_block(a5)
    bne.b .noguard
    bsr findguard
    move.l a0,m_guard(a5)
.noguard
    moveq.l #CHECK_CRC32,d0
    tst.w o_crc32(a5)
    bne.b .method
    moveq.l #CHECK_FLETCHER,d0
    tst.w o_fletcher(a5)
    bne.b .method
    bsr checkmethod
.method
    move.w d0,m_method(a5)
    move.l m_guard(a5),d1
    beq.b .samemethod
    move.w o_crc32(a5),d2
    or.w o_fletcher(a5),d2
    beq.b .samemethod
    movea.l d1,a0
    cmp.w KICKGUARD_OFF_METHOD(a0),d0
    beq.b .samemethod
    move.w KICKGUARD_OFF_METHOD(a0),d0
    bsr checkname
    move.l a0,g_args(a5)
    move.w m_method(a5),d0
    bsr checkname
    move.l a0,g_args+4(a5)
    lea.l guardmethodmsg(pc),a0
    bra refuseargs
.samemethod
    tst.l m_block(a5)
    bne.b .vector
    tst.l m_guard(a5)
    bne.b .vector
    bsr armed
    tst.l d0
    beq.b .vector
    move.l d0,g_args(a5)
    lea.l notguardmsg(pc),a0
    bsr printargs
    bsr setpatchnote
    bra giveup
.vector
    move.l g_ktags(a5),d0
    tst.l m_block(a5)
    beq.b .tags
    bsr hdr
    lea.l KICKBLOCK_TAGS(a1),a1
    move.l a1,d0
.tags
    move.l d0,m_tags(a5)
    move.l m_size(a5),d0
    move.l k_want(a5),d1
    bmi.b .home
    bsr allocmodule
    bra.b .placed
.home
    tst.l m_block(a5)
    bne.b .inblock
    addi.l #MODULECHUNK_IMAGE,d0
    moveq.l #3,d1
    bsr allocmodule
    move.l d0,m_chunk(a5)
    addi.l #MODULECHUNK_IMAGE,d0
    bra.b .placed
.inblock
    bsr blockalloc
.placed
    move.l d0,m_where(a5)
    tst.w m_ishunk(a5)
    beq.b .flat
    movea.l d0,a0
    move.l m_size(a5),d1
    bsr hunkflatten
    bra.b .laid
.flat
    movea.l m_file(a5),a0
    movea.l d0,a1
    move.l m_size(a5),d0
    jsr _LVOCopyMem(a6)
.laid
    bsr findresidents
    bsr pickresident
    bsr tagcount
    move.l d0,d4
    cmpi.l #1,d4
    beq.b .onetag
    tst.w o_prigiven(a5)
    bne.b .several
    tst.w o_typegiven(a5)
    bne.b .several
    tst.l k_want(a5)
    bmi.b .onetag
.several
    lea.l g_args(a5),a1
    move.l o_pos(a5),(a1)+
    move.l d4,(a1)+
    lea.l severalmsg(pc),a0
    bra refuseargs
;Left as it stands only where every Resident it would register is registered already.
.onetag
    moveq.l #0,d3
.known
    move.l d3,d0
    bsr tagat
    bsr registered
    tst.l d0
    beq.b .fresh
    addq.l #1,d3
    cmp.l d4,d3
    blo.b .known
    bsr unplace
;It ran at this boot's cold start where exec's ResModules still holds any of its Residents: 3.2.2's own boot later replaces System-Startup's workbench.library and icon.library there.
    moveq.l #0,d3
.anyran
    move.l d3,d0
    bsr tagat
    bsr registered
    bsr active
    bne.b .ran
    addq.l #1,d3
    cmp.l d4,d3
    blo.b .anyran
.ran
    sne.b d5
    moveq.l #0,d3
.sayall
    move.l d3,d0
    bsr tagat
    bsr registered
    lea.l g_args(a5),a1
    move.l o_pos(a5),(a1)+
    movea.l d0,a0
    move.l RT_NAME(a0),(a1)+
    move.l d0,(a1)+
    lea.l ranmsg(pc),a0
    tst.b d5
    bne.b .ranone
    addq.w #1,m_waiting(a5)
    lea.l waitsmsg(pc),a0
.ranone
    bsr printargs
    addq.l #1,d3
    cmp.l d4,d3
    blo.b .sayall
    bra .done
.fresh
    move.l m_chunk(a5),d0
    beq.b .said
    lea.l g_args(a5),a1
    bsr runningkick
    move.l d0,(a1)+
    move.l m_size(a5),d0
    addi.l #MODULECHUNK_IMAGE,d0
    move.l d0,(a1)+
    move.l m_chunk(a5),(a1)+
    lea.l onrommsg(pc),a0
    bsr printargs
.said
    movea.l m_tag(a5),a2
    tst.w o_prigiven(a5)
    beq.b .pri
    move.b o_pri+3(a5),RT_PRI(a2)
.pri
    tst.w o_typegiven(a5)
    beq.b .type
    move.b o_type+3(a5),RT_TYPE(a2)
.type
    bsr rivals
;The cost of the split: the body is free memory until the claimer has run, against the ROM its second pass, so a module above that priority would run on memory anything could still be handed.
    tst.l k_want(a5)
    bmi.b .register
    move.b RT_PRI(a2),d0
    ext.w d0
    moveq.l #KICKCLAIM_PRI,d1
    tst.l m_block(a5)
    bne.b .limit
    moveq.l #KICKCLAIM_LATEPRI,d1
.limit
    cmp.w d1,d0
    blt.b .claimable
    ext.l d0
    lea.l g_args(a5),a1
    move.l d0,(a1)+
    move.l d1,(a1)+
    lea.l splitprimsg(pc),a0
    bra refuseargs
.claimable
    move.l RT_NAME(a2),d0
    move.l m_where(a5),d1
    cmp.l d1,d0
    blo.b .nameout
    add.l m_size(a5),d1
    cmp.l d1,d0
    blo.b .namein
.nameout
    lea.l g_args(a5),a1
    move.l d0,(a1)+
    move.l m_size(a5),(a1)+
    move.l m_where(a5),(a1)+
    lea.l nameoutmsg(pc),a0
    bra refuseargs
.namein
    movea.l d0,a0
    moveq.l #RT_SIZEOF+1,d0
.length
    tst.b (a0)+
    beq.b .measured
    addq.l #1,d0
    bra.b .length
.measured
    move.l d0,m_copy(a5)
    bsr preregister
    bsr splitmodule
    bra.b .guard
.register
    bsr preregister
    tst.l m_block(a5)
    beq.b .guard
    move.l m_where(a5),d0
    move.l m_size(a5),d1
    bsr addmodule
    move.l m_tag(a5),d0
    bsr addkicktag
    bsr blocktags
.guard
    tst.l m_block(a5)
    bne .summary
;The triple is written last, once what it names is set up in full: the guard and the body's entry in it, then the chunks, then ColdCapture.
    tst.l m_guard(a5)
    bne.b .bodyentry
    move.l m_guardchunk(a5),d0
    addi.l #MODULECHUNK_IMAGE,d0
    move.l d0,m_guard(a5)
    movea.l d0,a0
    bsr installguard
    move.l d0,m_guardtag(a5)
    move.l m_guard(a5),g_newguard(a5)
.bodyentry
    bsr guardbody
    tst.l k_want(a5)
    bpl.b .attached
    move.l m_chunk(a5),d0
    move.l m_size(a5),d1
    addi.l #MODULECHUNK_IMAGE,d1
    move.l m_tag(a5),d2
    bsr attachmodule
    bsr holders
.attached
    move.l m_guardtag(a5),d2
    beq.b .guarded
    move.l m_guardchunk(a5),d0
    move.l m_guardsize(a5),d1
    bsr attachmodule
    lea.l g_args(a5),a1
    move.l m_guard(a5),(a1)+
    move.l #ESCAPECHAR,(a1)+
    move.l #ESCAPEFRAMES,(a1)+
    lea.l guardedmsg(pc),a0
    bsr printargs
.guarded
;A dry run leaves ColdCapture as it is, and the next module finds the guard through the triple it would have set.
    tst.w o_dryrun(a5)
    bne.b .summary
    bsr warmboot
    movea.l m_guard(a5),a0
    jsr _LVODisable(a6)
    lea.l KICKGUARD_OFF_CAPTURE(a0),a1
    move.l a1,ColdCapture(a6)
    bsr setsysvars
    jsr _LVOEnable(a6)
    bsr writetriple
.summary
;What this run reserved for the module is the triple's now: a later module's refusal must not free it, though a dry run gives it all back.
    tst.w o_dryrun(a5)
    bne.b .kept
    clr.w g_nundo(a5)
.kept
    addq.w #1,m_added(a5)
    movea.l m_tag(a5),a2
    lea.l g_args(a5),a1
    move.l o_pos(a5),(a1)+
    move.l m_size(a5),(a1)+
    move.l m_where(a5),(a1)+
    move.l a2,(a1)+
    moveq.l #0,d0
    move.b RT_VERSION(a2),d0
    move.l d0,(a1)+
    move.b RT_PRI(a2),d0
    ext.w d0
    ext.l d0
    move.l d0,(a1)+
    moveq.l #0,d0
    move.b RT_TYPE(a2),d0
    move.l d0,(a1)+
    lea.l loadedmsg(pc),a0
    bsr printargs
    bsr alsotags
    tst.w m_ishunk(a5)
    beq.b .nohunks
    lea.l g_args(a5),a1
    moveq.l #0,d0
    move.w g_nhunks(a5),d0
    move.l d0,(a1)+
    move.l m_where(a5),(a1)+
    lea.l hunksmsg(pc),a0
    bsr printargs
.nohunks
    tst.l m_block(a5)
    bne .blocknotes
    tst.w o_nocheck(a5)
    beq.b .check
    lea.l nocheckmsg(pc),a0
    bsr puts
    bra.b .romnotes
.check
    move.l k_want(a5),d0
    bmi.b .guardcheck
    lea.l memtypenames(pc),a0
    bsr pickname
    lea.l g_args(a5),a1
    move.l a0,(a1)+
    move.l m_check0(a5),(a1)+
    move.l m_check1(a5),(a1)+
    lea.l splitcheckmsg(pc),a0
    bsr printargs
    bra.b .romnotes
.guardcheck
    movea.l m_guard(a5),a2
    move.w KICKGUARD_OFF_METHOD(a2),d0
    bsr checkname
    lea.l g_args(a5),a1
    move.l a0,(a1)+
    move.l m_check0(a5),(a1)+
    move.l m_check1(a5),(a1)+
    move.l m_entry(a5),(a1)+
    move.l #KICKGUARD_ENTRIES,(a1)+
    lea.l checkedmsg(pc),a0
    bsr printargs
.romnotes
    movea.l g_ktags(a5),a0
    moveq.l #0,d2
.count
    bsr nexttag
    beq.b .counted
    addq.l #1,d2
    bra.b .count
.counted
    move.l d2,g_args(a5)
    lea.l romnotesmsg(pc),a0
    bsr printargs
    bra.b .done
.blocknotes
    movea.l m_tags(a5),a0
    moveq.l #0,d2
.blockcount
    bsr nexttag
    beq.b .blockcounted
    addq.l #1,d2
    bra.b .blockcount
.blockcounted
    lea.l g_args(a5),a1
    move.l d2,(a1)+
    moveq.l #0,d0
    bsr blockalloc
    move.l d0,(a1)+
    move.l m_block(a5),d0
    addi.l #KICKBLOCK_SIZE,d0
    move.l d0,(a1)+
    lea.l blocknotesmsg(pc),a0
    bsr printargs
.done
    movem.l (sp)+,d2-d7/a2-a4
    moveq.l #0,d0
    rts
;d0 = a Resident of this registration; d0 = the one the tag array it joins holds already with the same name and IdString, an earlier run's, or 0.
registered:
    movem.l d1/a0-a3,-(sp)
    movea.l d0,a2
    movea.l m_tags(a5),a0
.tag
    bsr nexttag
    beq.b .done
    movea.l d0,a3
    move.l RT_NAME(a3),d0
    move.l RT_NAME(a2),d1
    bsr samestring
    bne.b .tag
    move.l RT_IDSTRING(a3),d0
    move.l RT_IDSTRING(a2),d1
    bsr samestring
    bne.b .tag
    move.l a3,d0
.done
    movem.l (sp)+,d1/a0-a3
    rts
;d0 = how many Residents this registration takes: every one the module carries, or the one RESIDENT picked.
tagcount:
    moveq.l #1,d0
    tst.w o_allres(a5)
    beq.b .one
    move.w m_nfound(a5),d0
.one
    rts
;d0 = an index; d0 = that Resident of this registration, the one RESIDENT picked where it names one.
tagat:
    tst.w o_allres(a5)
    bne.b .all
    move.l m_tag(a5),d0
    rts
.all
    move.l a0,-(sp)
    lea.l m_found(a5),a0
    lsl.l #2,d0
    move.l 0(a0,d0.l),d0
    movea.l (sp)+,a0
    rts
;rival for each Resident this registration takes.
rivals:
    movem.l d0-d3,-(sp)
    move.l m_tag(a5),d2
    bsr.b tagcount
    move.l d0,d3
    moveq.l #0,d1
.each
    move.l d1,d0
    bsr.b tagat
    move.l d0,m_tag(a5)
    bsr rival
    addq.l #1,d1
    cmp.l d3,d1
    blo.b .each
    move.l d2,m_tag(a5)
    movem.l (sp)+,d0-d3
    rts
;Each Resident of the body after the first, named by the holder preregister took for it.
holders:
    movem.l d0-d4/a0,-(sp)
    bsr.b tagcount
    move.l d0,d4
    moveq.l #1,d3
    lea.l m_holders(a5),a0
    bra.b .in
.each
    move.l d3,d0
    bsr.b tagat
    move.l d0,d2
    move.l (a0)+,d0
    move.l #MODULECHUNK_IMAGE,d1
    bsr attachmodule
    addq.l #1,d3
.in
    cmp.l d4,d3
    blo.b .each
    movem.l (sp)+,d0-d4/a0
    rts
;Each Resident of the body after the first, in the block's KickTagPtr array.
blocktags:
    movem.l d0/d3-d4,-(sp)
    bsr.b tagcount
    move.l d0,d4
    moveq.l #1,d3
    bra.b .in
.each
    move.l d3,d0
    bsr.b tagat
    bsr addkicktag
    addq.l #1,d3
.in
    cmp.l d4,d3
    blo.b .each
    movem.l (sp)+,d0/d3-d4
    rts
;A line for each Resident of the body after the first.
alsotags:
    movem.l d0-d4/a0-a2,-(sp)
    bsr tagcount
    move.l d0,d4
    moveq.l #1,d3
    bra.b .in
.each
    move.l d3,d0
    bsr tagat
    movea.l d0,a2
    lea.l g_args(a5),a1
    move.l d0,(a1)+
    move.l RT_NAME(a2),(a1)+
    moveq.l #0,d0
    move.b RT_VERSION(a2),d0
    move.l d0,(a1)+
    move.b RT_PRI(a2),d0
    ext.w d0
    ext.l d0
    move.l d0,(a1)+
    moveq.l #0,d0
    move.b RT_TYPE(a2),d0
    move.l d0,(a1)+
    lea.l alsotagmsg(pc),a0
    bsr printargs
    addq.l #1,d3
.in
    cmp.l d4,d3
    blo.b .each
    movem.l (sp)+,d0-d4/a0-a2
    rts
;Z set when d0 and d1 point at the same string, or are both 0.
samestring:
    movem.l d0-d1/a0-a1,-(sp)
    cmp.l d0,d1
    beq.b .same
    tst.l d0
    beq.b .differ
    tst.l d1
    beq.b .differ
    movea.l d0,a0
    movea.l d1,a1
.char
    cmpm.b (a0)+,(a1)+
    bne.b .differ
    tst.b -1(a0)
    bne.b .char
.same
    moveq.l #0,d0
    bra.b .done
.differ
    moveq.l #1,d0
.done
    movem.l (sp)+,d0-d1/a0-a1
    rts
;d0 = a Resident; Z clear when exec's ResModules holds it, so it ran at this boot's cold start.
active:
    movem.l d1/a0,-(sp)
    movea.l ResModules(a6),a0
.walk
    move.l (a0)+,d1
    beq.b .done
    bclr.l #31,d1
    bne.b .chain
    cmp.l d0,d1
    bne.b .walk
    moveq.l #1,d1
    bra.b .done
.chain
    movea.l d1,a0
    bra.b .walk
.done
    movem.l (sp)+,d1/a0
    rts
;What .placed took for a module found registered already, handed back before anything names it: its chunk, or a MEMTYPE body; the kick block's room is taken only when written.
unplace:
    movem.l d0-d1/a0-a1,-(sp)
    move.l m_chunk(a5),d0
    beq.b .body
    move.l m_size(a5),d1
    addi.l #MODULECHUNK_IMAGE,d1
    bra.b .free
.body
    tst.l k_want(a5)
    bmi.b .done
    move.l m_where(a5),d0
    move.l m_size(a5),d1
.free
    movea.l d0,a1
    move.l d0,-(sp)
    move.l d1,d0
    jsr _LVOFreeMem(a6)
    move.l (sp)+,d1
    move.w g_nundo(a5),d0
    subq.w #1,d0
    bmi.b .done
    lsl.w #3,d0
    lea.l g_undo(a5),a0
    cmp.l 0(a0,d0.w),d1
    bne.b .done
    subq.w #1,g_nundo(a5)
.done
    movem.l (sp)+,d0-d1/a0-a1
    rts
;m_found and m_nfound = every Resident in the module as laid out at m_where, found as exec finds one: $4AFC whose rt_MatchTag names itself, on an even address; a BlizKick module's fields are biased to where it landed first.
findresidents:
    movem.l d0-d3/a0-a2,-(sp)
    clr.w m_nfound(a5)
    movea.l m_where(a5),a0
    move.l m_size(a5),d3
    tst.w m_blizkick(a5)
    beq.b .scan
    cmpi.l #BKMODULE_RESIDENT+RT_SIZEOF,d3
    blo.b .scan
    cmpi.w #RTC_MATCHWORD,BKMODULE_RESIDENT(a0)
    bne.b .scan
    lea.l BKMODULE_RESIDENT(a0),a1
    move.l a1,d0
;An auto-init module's table is reached through rt_Init, so one lying outside the module is refused before anything is written through it.
    tst.b RT_FLAGS(a1)
    bpl.b .fields
    move.l RT_INIT(a1),d1
    add.l d0,d1
    sub.l a0,d1
    move.l d3,d2
    subi.l #4*4,d2
    cmp.l d2,d1
    bls.b .fields
    lea.l g_args(a5),a1
    move.l o_pos(a5),(a1)+
    lea.l badtablemsg(pc),a0
    bra refuseargs
.fields
    add.l d0,RT_MATCHTAG(a1)
    add.l d0,RT_ENDSKIP(a1)
    add.l d0,RT_NAME(a1)
    add.l d0,RT_IDSTRING(a1)
    add.l d0,RT_INIT(a1)
;An auto-init module's table holds its function table, structure initialiser and init routine the same way; its first longword is a size, and a pointer left zero is one it does not have.
    tst.b RT_FLAGS(a1)
    bpl.b .plain
    movea.l RT_INIT(a1),a2
    moveq.l #3-1,d1
.pointer
    addq.l #4,a2
    tst.l (a2)
    beq.b .absent
    add.l d0,(a2)
.absent
    dbra d1,.pointer
.plain
    move.l a1,m_found(a5)
    move.w #1,m_nfound(a5)
    move.l d0,g_args(a5)
    lea.l blizkickmsg(pc),a0
    bsr printargs
    bra.b .done
.scan
    subi.l #RT_SIZEOF,d3
    bmi.b .done
    lea.l m_found(a5),a2
    moveq.l #0,d2
.word
    cmpi.w #RTC_MATCHWORD,0(a0,d2.l)
    bne.b .next
    lea.l 0(a0,d2.l),a1
    cmpa.l RT_MATCHTAG(a1),a1
    bne.b .next
    cmpi.w #64/4,m_nfound(a5)
    bhs.b .next
    move.l a1,(a2)+
    addq.w #1,m_nfound(a5)
.next
    addq.l #2,d2
    cmp.l d3,d2
    bls.b .word
.done
    movem.l (sp)+,d0-d3/a0-a2
    rts
;m_tag = the Resident RESIDENT names, or the first of them all.
pickresident:
    movem.l d0-d2/a0-a3,-(sp)
    move.w m_nfound(a5),d2
    bne.b .some
    lea.l g_args(a5),a1
    move.l o_pos(a5),(a1)+
    move.l m_where(a5),(a1)+
    lea.l noresidentmsg(pc),a0
    bra refuseargs
.some
    lea.l m_found(a5),a2
    move.l o_resident(a5),d0
    beq.b .picked
.byname
    movea.l (a2),a3
    movea.l RT_NAME(a3),a0
    movea.l o_resident(a5),a1
.char
    cmpm.b (a0)+,(a1)+
    bne.b .other
    tst.b -1(a0)
    bne.b .char
    bra.b .picked
.other
    addq.l #4,a2
    subq.w #1,d2
    bne.b .byname
    bsr.b .list
    lea.l g_args(a5),a1
    move.l o_pos(a5),(a1)+
    move.l o_resident(a5),(a1)+
    lea.l nonamedmsg(pc),a0
    bra refuseargs
.picked
    move.l (a2),m_tag(a5)
    movem.l (sp)+,d0-d2/a0-a3
    rts
.list
    lea.l m_found(a5),a3
    move.w m_nfound(a5),d2
    bra.b .listin
.line
    movea.l (a3)+,a0
    lea.l g_args(a5),a1
    move.l RT_NAME(a0),(a1)+
    move.l a0,(a1)+
    lea.l residentlinemsg(pc),a0
    bsr printargs
.listin
    dbra d2,.line
    rts
;The body apart, in MEMTYPE: its RomTag and name copied where exec reads them at cold start, the claimer installed or extended to claim the body before anything else is handed it.
splitmodule:
    movem.l d0-d4/a0-a2,-(sp)
    clr.l m_fresh(a5)
    tst.l m_claim(a5)
    bne .claimer
    tst.l m_block(a5)
    bne.b .blockclaim
    move.l m_claimchunk(a5),d0
    addi.l #MODULECHUNK_IMAGE,d0
    movea.l d0,a0
    bsr installclaim
    move.l d0,m_fresh(a5)
    move.l d0,d2
    bra.b .claimed
.blockclaim
    move.l #CLAIMSIZE,d0
    bsr blockalloc
    move.l d0,d3
    move.l #CLAIMSIZE,d1
    bsr addmodule
    movea.l d3,a0
    bsr installclaim
    move.l d0,m_fresh(a5)
    move.l d0,d2
.claimed
    subi.l #KICKCLAIM_OFF_ROMTAG,d2
    move.l d2,m_claim(a5)
    move.l d2,g_newclaim(a5)
    lea.l g_args(a5),a1
    move.l d2,(a1)+
    move.l #KICKCLAIM_PRI,(a1)+
    move.l #KICKCLAIM_LATEPRI,(a1)+
    lea.l blockclaimermsg(pc),a0
    tst.l m_block(a5)
    bne.b .said
    lea.l claimermsg(pc),a0
.said
    bsr printargs
.claimer
    tst.l m_block(a5)
    bne.b .blocktag
    move.l m_tagchunk(a5),d0
    addi.l #MODULECHUNK_IMAGE,d0
    move.l d0,m_tagat(a5)
    bsr tagcopy
    bra.b .entry
.blocktag
    move.l m_copy(a5),d0
    bsr blockalloc
    move.l d0,m_tagat(a5)
    move.l m_copy(a5),d1
    bsr addmodule
    bsr tagcopy
.entry
;The body as it stands, which the claimer reads back after claiming it, unless NOCHECK; summed before a dry run turns aside, so it prints the same.
    tst.w o_nocheck(a5)
    bne.b .nosum
    movea.l m_where(a5),a0
    move.l m_size(a5),d0
    moveq.l #CHECK_FLETCHER,d1
    bsr check
    move.l d0,m_check0(a5)
    move.l d1,m_check1(a5)
.nosum
    movea.l m_claim(a5),a0
    moveq.l #0,d4
    move.w KICKCLAIM_OFF_COUNT(a0),d4
    tst.w o_dryrun(a5)
    beq.b .write
    cmpa.l g_newclaim(a5),a0
    beq.b .write
;A dry run leaves a claimer already in place as it is, and numbers its entries past the ones it would have added.
    add.w g_claimskips(a5),d4
    addq.w #1,g_claimskips(a5)
    addq.l #1,d4
    bra.b .counted
.write
    move.w d4,d0
    mulu.w #KICKCLAIM_ENTRY,d0
    lea.l KICKCLAIM_OFF_TABLE(a0,d0.l),a1
    move.l m_where(a5),(a1)+
    move.l m_size(a5),(a1)+
    move.l m_tagat(a5),(a1)+
    move.l m_check0(a5),(a1)+
    move.l m_check1(a5),(a1)
    move.w KICKCLAIM_OFF_UNCHECKED(a0),d1
    bclr.l d4,d1
    tst.w o_nocheck(a5)
    beq.b .checked
    bset.l d4,d1
.checked
    move.w d1,KICKCLAIM_OFF_UNCHECKED(a0)
    addq.w #1,KICKCLAIM_OFF_COUNT(a0)
    move.w KICKCLAIM_OFF_COUNT(a0),d4
.counted
;Registered only once the entry that claims the body is in place: the chunks join the run's triple, or the block's tags take them.
    tst.l m_block(a5)
    bne.b .blocktags
    move.l m_fresh(a5),d2
    beq.b .oldclaim
    move.l m_claimchunk(a5),d0
    move.l #MODULECHUNK_IMAGE+CLAIMSIZE,d1
    bsr attachmodule
    move.l m_latechunk(a5),d0
    moveq.l #MODULECHUNK_IMAGE,d1
    addi.l #KICKCLAIM_OFF_LATETAG-KICKCLAIM_OFF_ROMTAG,d2
    bsr attachmodule
.oldclaim
    move.l m_tagchunk(a5),d0
    move.l m_copy(a5),d1
    addi.l #MODULECHUNK_IMAGE,d1
    move.l m_tagat(a5),d2
    bsr attachmodule
    bra.b .registered
.blocktags
    move.l m_fresh(a5),d0
    beq.b .nofresh
    bsr addkicktag
.nofresh
    move.l m_tagat(a5),d0
    bsr addkicktag
.registered
    move.l k_want(a5),d0
    lea.l memtypenames,a0
    bsr pickname
    lea.l g_args(a5),a1
    move.l a0,(a1)+
    move.l m_where(a5),d0
    move.l d0,(a1)+
    add.l m_size(a5),d0
    move.l d0,(a1)+
    move.l m_tagat(a5),(a1)+
    move.l d4,(a1)+
    move.l #KICKCLAIM_ENTRIES,(a1)+
    lea.l bodymsg(pc),a0
    bsr printargs
    movem.l (sp)+,d0-d4/a0-a2
    rts
;Everything a registration can refuse, met before it writes anything: the guard's and the claimer's room, and every chunk allocated, since a refusal frees them and the triple must never be left naming freed memory.
preregister:
    movem.l d0-d2/a0,-(sp)
    tst.l m_block(a5)
    bne.b .noholders
    bsr triplecheck
    tst.l k_want(a5)
    bpl.b .noholders
    bsr tagcount
    move.l d0,d2
    subq.l #2,d2
    bmi.b .noholders
    lea.l m_holders(a5),a0
.holder
    move.l #MODULECHUNK_IMAGE,d0
    moveq.l #3,d1
    bsr allocmodule
    move.l d0,(a0)+
    dbra d2,.holder
.noholders
    clr.l m_claim(a5)
    tst.l k_want(a5)
    bmi.b .guard
    movea.l m_tags(a5),a0
    bsr findclaim
    move.l a0,m_claim(a5)
    beq.b .noclaim
    move.w KICKCLAIM_OFF_COUNT(a0),d1
    cmpa.l g_newclaim(a5),a0
    beq.b .claims
    add.w g_claimskips(a5),d1
.claims
    cmpi.w #KICKCLAIM_ENTRIES,d1
    blo.b .guard
    move.l #KICKCLAIM_ENTRIES,g_args(a5)
    lea.l claimfullmsg(pc),a0
    bra refuseargs
.noclaim
    tst.l m_block(a5)
    bne.b .guard
    move.l #MODULECHUNK_IMAGE+CLAIMSIZE,d0
    moveq.l #3,d1
    bsr allocmodule
    move.l d0,m_claimchunk(a5)
;Its second pass's RomTag joins the triple in a chunk of its own, as a file's further Residents do.
    moveq.l #MODULECHUNK_IMAGE,d0
    moveq.l #3,d1
    bsr allocmodule
    move.l d0,m_latechunk(a5)
.guard
    tst.l m_block(a5)
    bne.b .done
    tst.l k_want(a5)
    bmi.b .chipbody
    move.l m_copy(a5),d0
    addi.l #MODULECHUNK_IMAGE,d0
    moveq.l #3,d1
    bsr allocmodule
    move.l d0,m_tagchunk(a5)
.chipbody
    move.l m_guard(a5),d0
    bne.b .room
    move.w m_method(a5),d0
    bsr guardspace
    addi.l #MODULECHUNK_IMAGE,d0
    move.l d0,m_guardsize(a5)
    moveq.l #3,d1
    bsr allocmodule
    move.l d0,m_guardchunk(a5)
    bra.b .done
.room
    tst.w o_nocheck(a5)
    bne.b .done
    tst.l k_want(a5)
    bpl.b .done
    movea.l d0,a0
    move.w KICKGUARD_OFF_COUNT(a0),d1
    cmpa.l g_newguard(a5),a0
    beq.b .counted
    add.w g_guardskips(a5),d1
.counted
    cmpi.w #KICKGUARD_ENTRIES,d1
    blo.b .done
    move.l #KICKGUARD_ENTRIES,g_args(a5)
    lea.l guardfullmsg(pc),a0
    bra refuseargs
.done
    movem.l (sp)+,d0-d2/a0
    rts
;The Resident and its name copied to m_tagat, memory exec has from the start of its cold start: its KickTag walk hands rt_Name to FindName before the claim has run. rt_IdString and rt_Init stay in the body.
tagcopy:
    movem.l d0/a0-a2,-(sp)
    movea.l m_tag(a5),a0
    movea.l m_tagat(a5),a1
    movea.l a1,a2
    moveq.l #RT_SIZEOF-1,d0
.copy
    move.b (a0)+,(a1)+
    dbra d0,.copy
    movea.l m_tag(a5),a0
    movea.l RT_NAME(a0),a0
.name
    move.b (a0)+,(a1)+
    bne.b .name
    move.l a2,RT_MATCHTAG(a2)
    lea.l RT_SIZEOF(a2),a0
    move.l a0,RT_NAME(a2)
    movem.l (sp)+,d0/a0-a2
    rts
;d0 = bytes, d1 = the MEMTYPE index; d0 = where they were AllocAbs'd: the top of the highest free run of the highest region of that kind, 8-aligned and clear of the stack margin in memory the motherboard decodes.
;From the top: a chunk AllocMem gave low in chip came back after the reset with the triple zeroed, as the incoming exec builds its early structures there.
allocmodule:
    movem.l d1-d7/a0-a2,-(sp)
    move.l d0,d7
    move.l d1,d6
    suba.l a2,a2
    lea.l g_heads(a5),a0
    move.w g_nheads(a5),d2
    bra.b .headin
.head
    cmp.b HD_TYPE(a0),d6
    bne.b .nexthead
    tst.l HD_NODE(a0)
    beq.b .nexthead
    move.l a2,d0
    beq.b .better
    move.l HD_UPPER(a0),d0
    cmp.l HD_UPPER(a2),d0
    bls.b .nexthead
.better
    movea.l a0,a2
.nexthead
    lea.l HD_SIZE(a0),a0
.headin
    dbra d2,.head
    move.l a2,d0
    bne.b .region
    move.l d6,d0
    lea.l memtypenames,a0
    bsr pickname
    move.l a0,g_args(a5)
    lea.l noregionmsg(pc),a0
    bra refuseargs
.region
    move.l HD_LOWER(a2),d0
    bsr earlyram
    move.l HD_UPPER(a2),d4
    tst.l d1
    beq.b .ramend
    subi.l #STACKMARGIN,d4
    bra.b .limited
;Outside chip and slow, the RAM's end, a 4K boundary: a TF534's header 8 bytes in puts its mh_Upper 8 bytes into an alias of the board's start.
.ramend
    andi.w #$F000,d4
.limited
    moveq.l #0,d5
    jsr _LVOForbid(a6)
    movea.l HD_NODE(a2),a0
    movea.l MH_FIRST(a0),a0
.run
    move.l a0,d0
    beq.b .runs
    move.l a0,d1
    add.l 4(a0),d1
    cmp.l d4,d1
    bls.b .capped
    move.l d4,d1
.capped
    move.l a0,d0
    add.l d7,d0
    cmp.l d1,d0
    bhi.b .nextrun
    cmp.l d5,d1
    bls.b .nextrun
    move.l d1,d5
.nextrun
    movea.l (a0),a0
    bra.b .run
.runs
    tst.l d5
    bne.b .fits
    jsr _LVOPermit(a6)
    move.l d6,d0
    lea.l memtypenames,a0
    bsr pickname
    lea.l g_args(a5),a1
    move.l a0,(a1)+
    move.l d4,(a1)+
    move.l d7,(a1)+
    lea.l norunmsg(pc),a0
    bra refuseargs
.fits
    sub.l d7,d5
    andi.w #-8,d5
    movea.l d5,a1
    move.l d7,d0
    jsr _LVOAllocAbs(a6)
    jsr _LVOPermit(a6)
    cmp.l d5,d0
    beq.b .got
    move.l d0,d3
    move.l d6,d0
    lea.l memtypenames,a0
    bsr pickname
    lea.l g_args(a5),a1
    move.l d7,(a1)+
    move.l d5,(a1)+
    move.l a0,(a1)+
    move.l d3,(a1)+
    lea.l allocabsmsg(pc),a0
    bra refuseargs
.got
    move.l d7,d1
    bsr reserved
    movem.l (sp)+,d1-d7/a0-a2
    rts
;d0 = bytes; d0 = where in the kick block's free space they go: past everything its module directory holds, 4-aligned, refused past the CRC tables.
blockalloc:
    movem.l d1-d3/a0-a1,-(sp)
    movea.l m_block(a5),a0
    move.l a0,d1
    addi.l #KICKBLOCK_FREE,d1
    bsr hdr
    move.l a1,d3
    addi.l #KICKBLOCK_FREE,d3
    lea.l KICKBLOCK_MODULES(a1),a1
.entry
    cmpa.l d3,a1
    bhs.b .top
    move.l (a1)+,d2
    beq.b .top
    add.l (a1)+,d2
    cmp.l d2,d1
    bhs.b .entry
    move.l d2,d1
    bra.b .entry
.top
    addq.l #3,d1
    andi.w #-4,d1
    move.l d1,d2
    add.l d0,d2
    move.l a0,d3
    addi.l #KICKBLOCK_TABLES,d3
    cmp.l d3,d2
    bls.b .fits
    lea.l g_args(a5),a1
    move.l d0,(a1)+
    move.l d3,(a1)+
    move.l d1,(a1)+
    lea.l nofitmsg(pc),a0
    bra refuseargs
.fits
    move.l d1,d0
    movem.l (sp)+,d1-d3/a0-a1
    rts
;d0 = an address, d1 = bytes; the kick block's module directory names them too, the terminator written first so a reset mid-write never walks an entry that is not there.
addmodule:
    movem.l d2/a0-a1,-(sp)
    bsr hdr
    lea.l KICKBLOCK_MODULES(a1),a0
    moveq.l #(KICKBLOCK_FREE-KICKBLOCK_MODULES)/KICKMODULE_ENTRY-2,d2
.entry
    tst.l (a0)
    beq.b .end
    addq.l #KICKMODULE_ENTRY,a0
    dbra d2,.entry
    lea.l g_args(a5),a1
    move.l #(KICKBLOCK_FREE-KICKBLOCK_MODULES)/KICKMODULE_ENTRY,(a1)+
    move.l #(KICKBLOCK_FREE-KICKBLOCK_MODULES)/KICKMODULE_ENTRY-1,(a1)+
    lea.l dirfullmsg(pc),a0
    bra refuseargs
.end
    clr.l KICKMODULE_ENTRY(a0)
    clr.l KICKMODULE_ENTRY+4(a0)
    move.l d1,4(a0)
    move.l d0,(a0)
    movem.l (sp)+,d2/a0-a1
    rts
;d0 = a Resident; the kick block's KickTagPtr array names it after the rest, its terminator written first.
addkicktag:
    movem.l d2/a0-a1,-(sp)
    bsr hdr
    lea.l KICKBLOCK_TAGS(a1),a0
    moveq.l #(KICKBLOCK_RESIDENT-KICKBLOCK_TAGS)/4-2,d2
.tag
    tst.l (a0)
    beq.b .end
    addq.l #4,a0
    dbra d2,.tag
    lea.l g_args(a5),a1
    move.l #(KICKBLOCK_RESIDENT-KICKBLOCK_TAGS)/4,(a1)+
    move.l #(KICKBLOCK_RESIDENT-KICKBLOCK_TAGS)/4-1,(a1)+
    lea.l tagsfullmsg(pc),a0
    bra refuseargs
.end
    clr.l 4(a0)
    move.l d0,(a0)
    movem.l (sp)+,d2/a0-a1
    rts
;a1 = the kick block's module directory and tag array as this run reads and writes them: a dry run's copy, else the block's own.
hdr:
    movea.l m_block(a5),a1
    tst.l g_hdr(a5)
    beq.b .own
    movea.l g_hdr(a5),a1
.own
    rts
;A dry run into a kick's block: its directory and tag array copied, to stand in for them, and its free space kept, which exit puts back over the modules this run laid there.
dryblock:
    movem.l d0-d3/a0-a1,-(sp)
    tst.l g_hdr(a5)
    bne.b .done
    move.l #KICKBLOCK_FREE,d0
    moveq.l #0,d1
    bsr tempalloc
    move.l d0,g_hdr(a5)
    movea.l d0,a1
    movea.l m_block(a5),a0
    move.l #KICKBLOCK_FREE,d0
    jsr _LVOCopyMem(a6)
;Kept from the free mark up, where this run lays its modules: the modules below it may be running, and their data stays theirs.
    moveq.l #0,d0
    bsr blockalloc
    move.l d0,d3
    move.l m_block(a5),d0
    addi.l #KICKBLOCK_TABLES,d0
    sub.l d3,d0
    beq.b .done
    move.l d0,g_savesize(a5)
    moveq.l #0,d1
    bsr tempalloc
    move.l d0,d2
    movea.l d0,a1
    movea.l d3,a0
    move.l d3,g_savedfrom(a5)
    move.l g_savesize(a5),d0
    jsr _LVOCopyMem(a6)
    move.l d2,g_savefree(a5)
.done
    movem.l (sp)+,d0-d3/a0-a1
    rts
;d0 = a chunk allocmodule gave, d1 = its bytes, d2 = the Resident in it; the triple chained onto rather than replaced: the MemList through ln_Succ, the tag array through the bit-31 continuation.
attachmodule:
    movem.l d0-d5/a0-a1,-(sp)
    move.l d0,d3
    move.l d1,d4
    move.l d2,d5
    bsr triplecheck
    movea.l d3,a1
    addq.l #MODULECHUNK_MEMLIST,a1
    move.l g_kmem(a5),(a1)+
    clr.l (a1)+
    move.b #NT_MEMORY,(a1)+
    clr.b (a1)+
    clr.l (a1)+
    move.w #1,(a1)+
    move.l d3,(a1)+
    move.l d4,(a1)+
    move.l d5,(a1)+
    move.l g_ktags(a5),d0
    beq.b .last
    bset.l #31,d0
.last
    move.l d0,(a1)
    movea.l d3,a0
    lea.l MODULECHUNK_TAGS(a0),a0
    movea.l d3,a1
    addq.l #MODULECHUNK_MEMLIST,a1
    bsr sumkick
    move.l a1,g_kmem(a5)
    move.l a0,g_ktags(a5)
    move.l d0,g_ksum(a5)
    move.l a1,g_args(a5)
    move.l a0,g_args+4(a5)
    move.l d0,g_args+8(a5)
    lea.l triplemsg,a0 ;in status.i, past a word's reach from here
    bsr printargs
    movem.l (sp)+,d0-d5/a0-a1
    rts
;The ROM rebuilds ExecBase at the next reset unless its sysvars sum, and drops a triple that does not check out: both met before anything is written.
triplecheck:
    movem.l d0-d1/a0-a1,-(sp)
    bsr sysvarsum
    cmp.w ChkSum(a6),d0
    beq.b .valid
    lea.l g_args(a5),a1
    moveq.l #0,d1
    move.w ChkSum(a6),d1
    move.l d1,(a1)+
    andi.l #$FFFF,d0
    move.l d0,(a1)+
    lea.l sysvarsmsg(pc),a0
    bra refuseargs
.valid
    movea.l g_ktags(a5),a0
    move.l a0,d0
    beq.b .fresh
    movea.l g_kmem(a5),a1
    bsr sumkick
    cmp.l g_ksum(a5),d0
    beq.b .fresh
    lea.l g_args(a5),a1
    move.l d0,(a1)+
    move.l g_ksum(a5),(a1)+
    lea.l chaintriplemsg(pc),a0
    bra refuseargs
.fresh
    movem.l (sp)+,d0-d1/a0-a1
    rts
;The run's triple into ExecBase as a module's last write, KickCheckSum last: a reset between the three leaves a sum exec rejects, never half a registration.
writetriple:
    jsr _LVODisable(a6)
    move.l g_kmem(a5),KickMemPtr(a6)
    move.l g_ktags(a5),KickTagPtr(a6)
    move.l g_ksum(a5),KickCheckSum(a6)
    jsr _LVOEnable(a6)
    rts
;A chip body's entry in the guard, written before the triple names the body, unless NOCHECK; the check and the entry are kept for its line.
guardbody:
    movem.l d0-d3/a0-a2,-(sp)
    tst.w o_nocheck(a5)
    bne.b .done
    tst.l k_want(a5)
    bpl.b .done
    movea.l m_guard(a5),a2
    movea.l m_where(a5),a0
    move.l m_size(a5),d0
    move.w KICKGUARD_OFF_METHOD(a2),d1
    movea.l KICKGUARD_OFF_TABLES(a2),a1
    bsr check
    move.l d0,m_check0(a5)
    move.l d1,m_check1(a5)
    move.l d0,d2
    move.l d1,d3
    move.l m_where(a5),d0
    move.l m_size(a5),d1
    bsr guardentry
    move.l d0,m_entry(a5)
.done
    movem.l (sp)+,d0-d3/a0-a2
    rts
;a0 = the module guard, from ColdCapture while it is armed, else through the triple, which still names it on a boot whose ColdCapture exec has cleared; 0 when there is none.
findguard:
    movem.l d0-d1,-(sp)
    move.l ColdCapture(a6),d0
    beq.b .tags
    movea.l d0,a0
    suba.w #KICKGUARD_OFF_CAPTURE,a0
    bsr guardinfo
    bne.b .done
.tags
    movea.l g_ktags(a5),a0
.tag
    bsr nexttag
    beq.b .none
    move.l a0,-(sp)
    movea.l d0,a0
    suba.w #KICKGUARD_OFF_ROMTAG,a0
    bsr guardinfo
    beq.b .notguard
    addq.l #4,sp
    bra.b .done
.notguard
    movea.l (sp)+,a0
    bra.b .tag
.none
    suba.l a0,a0
.done
    movem.l (sp)+,d0-d1
    rts
;a0 = a KickTag array or 0; a0 = the claimer one of its tags belongs to, or 0, with the flags set from it.
findclaim:
    movem.l d0-d1/a1,-(sp)
.tag
    bsr nexttag
    beq.b .none
    movea.l a0,a1
    movea.l d0,a0
    bsr claiminfo
    bne.b .done
    movea.l a1,a0
    bra.b .tag
.none
    suba.l a0,a0
.done
    movem.l (sp)+,d0-d1/a1
    move.l a0,-(sp)
    tst.l (sp)+
    rts
;a0 = where; kickclaim.o put there with its strings after it; d0 = its RomTag.
installclaim:
    movem.l d1/a0-a2,-(sp)
    movea.l a0,a2
    lea.l kickclaimstub(pc),a0
    movea.l a2,a1
    move.l #KICKCLAIM_STUBSIZE,d0
    jsr _LVOCopyMem(a6)
    lea.l claimname(pc),a0
    lea.l KICKCLAIM_STUBSIZE(a2),a1
    moveq.l #claimnameend-claimname-1,d0
.string
    move.b (a0)+,(a1)+
    dbra d0,.string
    moveq.l #0,d0
    tst.w o_stubdebug(a5)
    beq.b .quiet
    bset.l #KICKCLAIM_DEBUG,d0
.quiet
;Only against the ROM is its second pass registered, so only there may the first leave a body to it.
    tst.l m_block(a5)
    bne.b .inblock
    bset.l #KICKCLAIM_LATEFLAG,d0
.inblock
    move.w d0,KICKCLAIM_OFF_FLAGS(a2)
    move.w #RAWIOSERPER,KICKCLAIM_OFF_SERPER(a2)
    lea.l KICKCLAIM_OFF_ROMTAG(a2),a0
    move.l a0,KICKCLAIM_OFF_MATCHTAG(a2)
    lea.l CLAIMSIZE(a2),a0
    move.l a0,KICKCLAIM_OFF_ENDSKIP(a2)
    move.l a0,KICKCLAIM_OFF_LATETAG+RT_ENDSKIP(a2)
    lea.l KICKCLAIM_STUBSIZE(a2),a0
    move.l a0,KICKCLAIM_OFF_NAME(a2)
    lea.l latename-claimname(a0),a1
    move.l a1,KICKCLAIM_OFF_LATETAG+RT_NAME(a2)
    lea.l claimid-claimname(a0),a0
    move.l a0,KICKCLAIM_OFF_IDSTRING(a2)
    move.l a0,KICKCLAIM_OFF_LATETAG+RT_IDSTRING(a2)
    lea.l KICKCLAIM_OFF_ENTRY(a2),a0
    move.l a0,KICKCLAIM_OFF_INIT(a2)
    lea.l KICKCLAIM_OFF_LATETAG(a2),a0
    move.l a0,KICKCLAIM_OFF_LATETAG+RT_MATCHTAG(a2)
    lea.l KICKCLAIM_OFF_LATE(a2),a0
    move.l a0,KICKCLAIM_OFF_LATETAG+RT_INIT(a2)
    lea.l KICKCLAIM_OFF_ROMTAG(a2),a0
    move.l a0,d0
    movem.l (sp)+,d1/a0-a2
    rts
;d0 = a CHECK_ method; d0 = the bytes a guard takes with its strings, and for CRC-32 its tables after them on a longword boundary.
guardspace:
    move.l d0,-(sp)
    move.l #(GUARDSIZE+3)&-4,d0
    tst.w 2(sp)
    beq.b .done
    addi.l #4096,d0
.done
    addq.l #4,sp
    rts
;a0 = where; kickguard.o put there with its strings and, for m_method CRC-32, its tables; d0 = its RomTag.
installguard:
    movem.l d1/a0-a2,-(sp)
    movea.l a0,a2
    lea.l kickguardstub(pc),a0
    movea.l a2,a1
    move.l #KICKGUARD_STUBSIZE,d0
    jsr _LVOCopyMem(a6)
    lea.l guardname(pc),a0
    lea.l KICKGUARD_STUBSIZE(a2),a1
    moveq.l #guardnameend-guardname-1,d0
.string
    move.b (a0)+,(a1)+
    dbra d0,.string
    move.w m_method(a5),KICKGUARD_OFF_METHOD(a2)
    moveq.l #0,d0
    tst.w m_method(a5)
    beq.b .tables
    lea.l (GUARDSIZE+3)&-4(a2),a0
    bsr crctables
    move.l a0,d0
.tables
    move.l d0,KICKGUARD_OFF_TABLES(a2)
    moveq.l #0,d0
    tst.w o_stubdebug(a5)
    beq.b .quiet
    bset.l #KICKGUARD_DEBUG,d0
.quiet
    move.w d0,KICKGUARD_OFF_FLAGS(a2)
    move.w #RAWIOSERPER,KICKGUARD_OFF_SERPER(a2)
    move.w #ESCAPEFRAMES,KICKGUARD_OFF_FRAMES(a2)
    move.w #ESCAPECHAR,KICKGUARD_OFF_ESCAPE(a2)
    lea.l KICKGUARD_OFF_ROMTAG(a2),a0
    move.l a0,KICKGUARD_OFF_MATCHTAG(a2)
    lea.l GUARDSIZE(a2),a0
    move.l a0,KICKGUARD_OFF_ENDSKIP(a2)
    lea.l KICKGUARD_STUBSIZE(a2),a0
    move.l a0,KICKGUARD_OFF_NAME(a2)
    lea.l guardid-guardname(a0),a0
    move.l a0,KICKGUARD_OFF_IDSTRING(a2)
    lea.l KICKGUARD_OFF_ENTRY(a2),a0
    move.l a0,KICKGUARD_OFF_INIT(a2)
    lea.l KICKGUARD_OFF_ROMTAG(a2),a0
    move.l a0,d0
    movem.l (sp)+,d1/a0-a2
    rts
;d0 = a body, d1 = its bytes, d2 and d3 = its check; the guard checks it at every boot; d0 = its entry. The count is raised last, so a reset mid-write never sums an entry that is not there.
guardentry:
    movem.l d4/a0-a1,-(sp)
    movea.l m_guard(a5),a0
    moveq.l #0,d4
    move.w KICKGUARD_OFF_COUNT(a0),d4
    tst.w o_dryrun(a5)
    beq.b .write
    cmpa.l g_newguard(a5),a0
    beq.b .write
;A dry run leaves a guard already in place as it is, and numbers its entries past the ones it would have added.
    add.w g_guardskips(a5),d4
    addq.w #1,g_guardskips(a5)
    move.l d4,d0
    addq.l #1,d0
    bra.b .done
.write
    move.l d4,-(sp)
    lsl.l #4,d4
    lea.l KICKGUARD_OFF_TABLE(a0,d4.l),a1
    move.l d0,(a1)+
    move.l d1,(a1)+
    move.l d2,(a1)+
    move.l d3,(a1)
    move.l (sp)+,d0
    addq.l #1,d0
    move.w d0,KICKGUARD_OFF_COUNT(a0)
.done
    movem.l (sp)+,d4/a0-a1
    rts
;Whether the running kickstart keeps its own Resident of this name: exec keeps one per name, and a newcomer wins with a higher rt_Version, or the same and an rt_Pri at least as high, both signed bytes.
;One that would lose is refused, or with DOWNGRADE given the ROM one's rt_Version and at least its rt_Pri.
rival:
    movem.l d0-d3/a0-a2,-(sp)
    movea.l m_tag(a5),a2
    move.l m_block(a5),d0
    beq.b .running
    movea.l d0,a0
    movea.l COLDKICK_OFF_BASE(a0),a1
;A mapped or protected kick's stub names the MMU area 4K below its image, a window lower than the image's.
    lea.l KICKMMU_ENTRY(a1),a0
    cmpa.l 4(a1),a0
    bne.b .image
    lea.l KICKMMU_SIZE(a1),a1
.image
    move.l a1,d1
    andi.l #KICKMASK,d1
    bsr runningkick
    cmp.l d0,d1
    beq.b .running
    lea.l notrunningmsg(pc),a0
    bsr puts
    bra .done
.running
    movea.l RT_NAME(a2),a1
    jsr _LVOFindResident(a6)
    tst.l d0
    bne.b .rival
    move.l RT_NAME(a2),g_args(a5)
    lea.l norivalmsg(pc),a0
    bsr printargs
    bra.b .done
.rival
    movea.l d0,a0
    lea.l g_args(a5),a1
    move.l RT_NAME(a2),(a1)+
    move.b RT_VERSION(a2),d0
    ext.w d0
    ext.l d0
    move.b RT_PRI(a2),d1
    ext.w d1
    ext.l d1
    move.b RT_VERSION(a0),d2
    ext.w d2
    ext.l d2
    move.b RT_PRI(a0),d3
    ext.w d3
    ext.l d3
    lea.l replacesmsg(pc),a0
    cmp.l d2,d0
    bgt.b .wins
    blt.b .loses
    cmp.l d3,d1
    bge.b .wins
.loses
    tst.w o_downgrade(a5)
    bne.b .downgrade
    move.l d2,(a1)+
    move.l d3,(a1)+
    move.l d0,(a1)+
    move.l d1,(a1)+
    lea.l losesmsg(pc),a0
    bra refuseargs
.downgrade
    move.l d0,(a1)+
    move.l d1,(a1)+
    move.b d2,RT_VERSION(a2)
    cmp.l d3,d1
    bge.b .prikept
    move.b d3,RT_PRI(a2)
    move.l d3,d1
.prikept
    move.l d2,(a1)+
    move.l d1,(a1)+
    lea.l downgrademsg(pc),a0
    bra.b .say
.wins
    move.l d0,(a1)+
    move.l d1,(a1)+
    move.l d2,(a1)+
    move.l d3,(a1)+
.say
    bsr printargs
.done
    movem.l (sp)+,d0-d3/a0-a2
    rts
;The claimer's and the guard's strings ride after their stubs, since against a plain ROM there is no block to put them in.
claimname:
    dc.b "softkick.claim",0
claimid:
    dc.b "softkick.claim 1.0",13,10,0
latename:
    dc.b "softkick.lateclaim",0
claimnameend:
guardname:
    dc.b "softkick.guard",0
guardid:
    dc.b "softkick.guard 1.0",13,10,0
guardnameend:
nomodulemsg:
    dc.b "LOADMODULE needs the module's path",10,0
foronemsg:
    dc.b "PRI, TYPE and RESIDENT apply to one module: load these %ld files without them, or one at a time",10,0
severalmsg:
    dc.b "%s carries %ld Residents, registered together from one body in chip or a kick block, without PRI, TYPE or MEMTYPE: RESIDENT takes one alone",10,0
alsotagmsg:
    dc.b "  and RomTag $%08lx, %s, version %ld priority %ld type %ld",10,0
ranmsg:
    dc.b "%s: its %s, with this IdString, is registered already as the Resident at $%08lx and ran at this boot's cold start, so it is left as it is",10,0
waitsmsg:
    dc.b "%s: its %s, with this IdString, is registered already as the Resident at $%08lx, which runs from the next reset",10,0
allranmsg:
    dc.b "Every module named ran at this boot's cold start already, so no reset.",10,0
moduleresetmsg:
    dc.b "Resetting, so that the modules registered run.",10,0
threechecksmsg:
    dc.b "NOCHECK, CRC32 and FLETCHER do not go together",10,0
weakmsg:
    dc.b "WARNING: exec %ld with MaxLocMem $%lx rebuilds ExecBase at every reset, so this registration is lost at the next one: the guard's rejoin past that test knows only 1.2's and 1.3's cold start",10,0
guardmethodmsg:
    dc.b "the guard already checks every body by %s, one method for all of them; UNKICK and load again to check by %s",10,0
notguardmsg:
    dc.b "ColdCapture already points at $%08lx, which is not our module guard, and a module registered against the ROM needs that vector for its escape; refusing to overwrite it",10,0
onrommsg:
    dc.b "no kick is armed, so this registers against the ROM at $%08lx: %ld bytes of chip at $%08lx",10,0
badtablemsg:
    dc.b "%s is a BlizKick auto-init module whose init table lies outside it: the file is damaged",10,0
blizkickmsg:
    dc.b "  BlizKick module: its Resident is not relocated in the file, so its fields are biased to $%08lx",10,0
noresidentmsg:
    dc.b "%s carries no Resident that names itself: no $4AFC whose rt_MatchTag points at its own address once placed at $%08lx",10,0
residentlinemsg:
    dc.b "  Resident %s at $%08lx",10,0
nonamedmsg:
    dc.b "%s carries no Resident named %s",10,0
splitprimsg:
    dc.b "this module's rt_Pri is %ld, and a body outside the block may not be claimed until priority %ld: it would still be free memory when the module ran; lower it with PRI, or drop MEMTYPE",10,0
nameoutmsg:
    dc.b "this module's rt_Name points at $%08lx, outside the %ld bytes placed at $%08lx, so its name cannot travel with its tag into memory exec can read at cold start",10,0
claimermsg:
    dc.b "  claimer installed at $%08lx at priority %ld, and again at %ld for a body whose memory is listed later, registered as kick tags of their own",10,0
blockclaimermsg:
    dc.b "  claimer installed at $%08lx at priority %ld, registered as a kick tag of its own",10,0
claimfullmsg:
    dc.b "the claimer already holds %ld bodies, which is all its table has room for",10,0
bodymsg:
    dc.b "  body in %s at $%08lx..$%08lx, deliberately named by nothing the incoming exec AllocAbs's",10
    dc.b "  its RomTag copied to $%08lx with its name, and the body is body %ld of the %ld the claimer can hold",10,0
guardedmsg:
    dc.b "  module guard installed at $%08lx: hold the left mouse button alone, tap ESC, or send $%02lx, in the first %ld counts of a boot, two a frame, to drop every module registered against the ROM, as a body failing its check does; either way the guard resets into a cold start, ExecBase rebuilt",10,0
loadedmsg:
    dc.b "%s: %ld bytes at $%08lx, RomTag $%08lx, version %ld priority %ld type %ld",10,0
notrunningmsg:
    dc.b "  the armed image is not running yet, so whether this replaces one of its Residents is not checked",10,0
norivalmsg:
    dc.b "  the running kickstart has no %s, so this adds a Resident rather than replacing one",10,0
replacesmsg:
    dc.b "  replaces the running kickstart's %s at the next reset: version %ld priority %ld outranks its %ld and %ld",10,0
losesmsg:
    dc.b "the running kickstart's %s is version %ld priority %ld, which exec keeps over this one's %ld and %ld, so the next reset would drop it; DOWNGRADE registers it with its version and priority raised to win",10,0
downgrademsg:
    dc.b "  DOWNGRADE: %s's version %ld priority %ld raised to %ld and %ld, so it replaces the running kickstart's at the next reset",10,0
hunksmsg:
    dc.b "  %ld hunk(s) laid out contiguously from $%08lx",10,0
nocheckmsg:
    dc.b "  NOCHECK: its body is not checked at boot, and only the guard's escape covers it",10,0
splitcheckmsg:
    dc.b "  its body is in %s, outside the chunks the triple names, so the claimer checks it by Fletcher-64W $%08lx $%08lx when it claims it, rather than the guard",10,0
checkedmsg:
    dc.b "  its %s $%08lx $%08lx is checked at every boot before exec reads the triple, entry %ld of the guard's %ld",10,0
guardfullmsg:
    dc.b "the guard already checks %ld bodies, which is all its table has room for; load this one with NOCHECK",10,0
romnotesmsg:
    dc.b "  registered: %ld kick tag(s) reachable from KickTagPtr",10
    dc.b "  The ROM processes the triple on its own cold start, so this runs on the next reset with nothing else armed.",10
    dc.b "  NOTE this chip stays taken until a reboot, and UNKICK clears the triple and with it every module registered this way.",10,0
blocknotesmsg:
    dc.b "  registered: %ld kick tag(s), and the block's free space now reaches $%lx of $%lx",10
    dc.b "  The stub recomputes KickCheckSum at handover, so this needs no further arming; it runs on the next reset.",10,0
noregionmsg:
    dc.b "no %s RAM to put a module in",10,0
norunmsg:
    dc.b "no free run in %s below $%lx takes a %ld byte module",10,0
allocabsmsg:
    dc.b "AllocAbs of %ld at $%08lx, the top of the highest free %s run, answered $%08lx",10,0
nofitmsg:
    dc.b "a %ld byte module does not fit: the free space ends at $%08lx, below CRC-32's tables, and already reaches $%08lx",10,0
dirfullmsg:
    dc.b "%ld loaded modules will not fit the directory: it has room for %ld",10,0
tagsfullmsg:
    dc.b "%ld kick tags will not fit: the block has room for %ld",10,0
sysvarsmsg:
    dc.b "the running ExecBase's sysvars checksum is $%04lx where its contents sum to $%04lx, so the ROM will rebuild ExecBase at the next reset and discard the triple with it; an UNKICK does this on purpose, so reset once and try again",10,0
chaintriplemsg:
    dc.b "the triple already in ExecBase does not check out ($%08lx against $%08lx), so adding to it would only make a bad list longer",10,0
    even
