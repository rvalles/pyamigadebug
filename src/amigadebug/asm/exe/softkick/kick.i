;KICK, cli/softkick.py's runkick on the Amiga: a 256K, 512K or 1 MB ROM image, or a hunk ROM such as AROS's, gzipped or not; refused before anything is reserved wherever it can be.
;The table is matched to the image three ways: its checksum is the image's stored one, the image sums to -1, and every site holds an address in the ROM.
kickopts:
    dc.b OPT_STRING,0
    dc.w o_table
    dc.b "TABLE",0
    even
    dc.b OPT_STRING,0
    dc.w o_tables
    dc.b "TABLES",0
    even
    dc.b OPT_STRING,0
    dc.w o_ext
    dc.b "EXT",0
    even
    dc.b OPT_STRING,0
    dc.w o_exttable
    dc.b "EXTTABLE",0
    even
    dc.b OPT_MULTI,0
    dc.w o_patch
    dc.b "PATCH",0
    even
    dc.b OPT_NUMBER,0
    dc.w o_dest
    dc.b "DEST",0
    even
    dc.b OPT_NUMBER,0
    dc.w o_block
    dc.b "BLOCK",0
    even
    dc.b OPT_STRING,0
    dc.w o_memtype
    dc.b "MEMTYPE",0
    even
    dc.b OPT_NUMBER,0
    dc.w o_frames
    dc.b "FRAMES",0
    even
    dc.b OPT_NUMBER,0
    dc.w o_escape
    dc.b "ESCAPE",0
    even
    dc.b OPT_NUMBER,0
    dc.w o_serper
    dc.b "SERPER",0
    even
    dc.b OPT_NUMBER,0
    dc.w o_retries
    dc.b "RETRIES",0
    even
    dc.b OPT_NUMBER,0
    dc.w o_retryframes
    dc.b "RETRYFRAMES",0
    even
    dc.b OPT_SWITCH,0
    dc.w o_oneshot
    dc.b "ONESHOT",0
    even
    dc.b OPT_SWITCH,0
    dc.w o_noaddmem
    dc.b "NOADDMEM",0
    even
    dc.b OPT_SWITCH,0
    dc.w o_inheader
    dc.b "INHEADER",0
    even
    dc.b OPT_SWITCH,0
    dc.w o_nofix
    dc.b "NOFIX",0
    even
    dc.b OPT_SWITCH,0
    dc.w o_crc32
    dc.b "CRC32",0
    even
    dc.b OPT_SWITCH,0
    dc.w o_fletcher
    dc.b "FLETCHER",0
    even
    dc.b OPT_SWITCH,0
    dc.w o_stubdebug
    dc.b "STUBDEBUG",0
    even
    dc.b OPT_SWITCH,0
    dc.w o_cooldebug
    dc.b "COOLDEBUG",0
    even
    dc.b OPT_STRING,0
    dc.w o_save
    dc.b "SAVE",0
    even
    dc.b OPT_STRING,0
    dc.w o_exec
    dc.b "EXEC",0
    even
    dc.b OPT_SWITCH,0
    dc.w o_inplace
    dc.b "INPLACE",0
    even
    dc.b OPT_SWITCH,0
    dc.w o_relocate
    dc.b "RELOCATE",0
    even
    dc.b OPT_SWITCH,0
    dc.w o_nommu
    dc.b "NOMMU",0
    even
    dc.b OPT_SWITCH,0
    dc.w o_mmumap
    dc.b "MMUMAP",0
    even
    dc.b OPT_SWITCH,0
    dc.w o_reset
    dc.b "RESET",0
    even
    dc.b OPT_SWITCH,0
    dc.w o_force
    dc.b "FORCE",0
    even
    dc.b OPT_SWITCH,0
    dc.w o_quiet
    dc.b "QUIET",0
    even
    dc.b OPT_SWITCH,0
    dc.w o_dryrun
    dc.b "DRYRUN",0
    even
    dc.b 0
    even
;The window counts the beam reaching line 0 or 256, twice a frame: 25 are 0.25s at 50 Hz, which every boot waits, so a host sending the escape character must send it more often than that. 372 is what RawIOInit sets, so the debug link's rate. $E7 is above the $7F and $ED poked at boot for other reasons.
ESCAPEFRAMES equ 25
RAWIOSERPER equ 372
ESCAPECHAR equ $E7
RETRIES equ 5
RETRYFRAMES equ 25
runkick:
    movem.l d2-d7/a2-a4,-(sp)
    tst.l o_pos(a5)
    bne.b .image
    tst.l o_exec(a5)
    bne.b .romexec
    lea.l noimagemsg(pc),a0
    bra refuse0
.romexec
    bsr romoptions
.image
    tst.w g_fastrom(a5)
    beq.b .notfast
    tst.l o_exec(a5)
    beq.b .notfast
    lea.l fastexecmsg(pc),a0
    bra refuse0
.notfast
    tst.l o_save(a5)
    bne.b .needdest
    tst.w o_inplace(a5)
    beq.b .options
.needdest
    tst.w o_destgiven(a5)
    bne.b .options
    lea.l needdestmsg(pc),a0
    bra refuse0
.options
    tst.l o_save(a5)
    beq.b .onesave
    tst.w o_inplace(a5)
    beq.b .onesave
    lea.l saveinplacemsg(pc),a0
    bra refuse0
.onesave
    tst.w o_crc32(a5)
    beq.b .onecheck
    tst.w o_fletcher(a5)
    beq.b .onecheck
    lea.l twochecksmsg(pc),a0
    bra refuse0
.onecheck
    bsr memtypeoption
    move.l d0,k_want(a5)
    tst.l o_save(a5)
    bne.b .notarmed
    bsr armed
    tst.l d0
    beq.b .notarmed
    tst.l d1
    bne.b .notarmed
    move.l d0,g_args(a5)
;Our own module guard holds it for modules registered against the running ROM, which the kick's stub replaces with its block's own at handover anyway.
    movea.l d0,a0
    suba.w #KICKGUARD_OFF_CAPTURE,a0
    bsr guardinfo
    bne.b .ourguard
    lea.l notoursvectormsg(pc),a0
    bsr printargs
    bsr setpatchnote
    bra giveup
.ourguard
    move.l a0,g_args(a5)
    lea.l guardovermsg(pc),a0
    bsr printargs
.notarmed
    bsr snapheads
    clr.l k_xsize(a5)
    clr.w k_ishunk(a5)
    move.w #-1,g_nkeymap(a5)
    tst.l o_pos(a5)
    bne.b .opening
    bsr kickexec
    bra .armnow
.opening
    movea.l o_pos(a5),a0
    lea.l k_src(a5),a2
    tst.w g_fastrom(a5)
    beq.b .file
    bsr fastsource
    bra.b .opened
.file
    bsr opensource
.opened
    moveq.l #4,d2
    cmp.l SR_SIZE(a2),d2
    bhi.b .rom
    moveq.l #0,d1
    lea.l g_scratch(a5),a0
    bsr fetch
    cmpi.l #HUNK_HEADER,g_scratch(a5)
    bne.b .rom
    tst.l o_exec(a5)
    beq.b .hunk
    move.l o_pos(a5),g_args(a5)
    lea.l exechunkmsg(pc),a0
    bra refuseargs
.hunk
    lea.l whyaros(pc),a0
    move.l a0,k_why(a5)
    bsr mmureport
    bsr kickhunk
    bra.b .built
.rom
    bsr kickrom
.built
    bsr kickreport
    tst.l o_save(a5)
    beq.b .notsave
    tst.w o_dryrun(a5)
    bne.b .saysave
    movea.l o_save(a5),a0
    movea.l k_buf(a5),a1
    move.l k_total(a5),d0
    bsr writefile
.saysave
    lea.l g_args(a5),a1
    move.l o_save(a5),(a1)+
    move.l k_dest(a5),(a1)+
    movea.l k_buf(a5),a0
    adda.l k_total(a5),a0
    move.l -SUMOFFSET(a0),(a1)+
    lea.l savedmsg(pc),a0
    bsr printargs
    bra .done
.notsave
    tst.w o_inplace(a5)
    beq.b .armnow
    movea.l k_buf(a5),a0
    movea.l k_dest(a5),a1
    move.l k_total(a5),d0
    lsr.l #2,d0
    bra.b .comparein
.compare
    cmpm.l (a0)+,(a1)+
    bne.b .different
.comparein
    subq.l #1,d0
    bpl.b .compare
    move.l k_dest(a5),g_args(a5)
    lea.l inplacemsg(pc),a0
    bsr printargs
    bsr reserveboth
    bra.b .armnow
.different
    move.l k_dest(a5),g_args(a5)
    lea.l notinplacemsg(pc),a0
    bra refuseargs
.armnow
    bsr areaarm
    bsr execplace
    bsr armkick
    bsr kickmodules
    tst.w o_reset(a5)
    beq.b .done
    bsr settle
    bne.b .notnow
    lea.l resettingmsg(pc),a0
    bsr puts
    bsr rebootnow
.notnow
    lea.l notnowmsg,a0
    bsr puts
    movem.l (sp)+,d2-d7/a2-a4
    moveq.l #RETURN_WARN,d0
    rts
.done
    movem.l (sp)+,d2-d7/a2-a4
    moveq.l #0,d0
    rts
;A ROM image: a 256K or 512K kickstart, or the extended ROM and the kickstart of a 1 MB file or of IMAGE with EXT, each matched to its own table before anything is reserved.
;Then each is read into place in the Amiga's byte order and must sum to -1, then relocated; the patches are the kickstart ROM's alone, and each ROM sums on its own.
kickrom:
    movem.l d0-d3/a0-a2,-(sp)
    bsr kickmode
    bsr maponly
    lea.l k_src(a5),a2
    move.l SR_SIZE(a2),d0
    cmpi.l #$100000,d0
    beq.b .whole
    cmpi.l #$40000,d0
    beq.b .single
    cmpi.l #$80000,d0
    beq.b .single
    lea.l g_args(a5),a1
    move.l o_pos(a5),(a1)+
    move.l d0,(a1)+
    lea.l notromsizemsg(pc),a0
    bra refuseargs
.whole
    tst.l o_ext(a5)
    beq.b .split
    move.l o_pos(a5),g_args(a5)
    lea.l wholeextmsg(pc),a0
    bra refuseargs
.split
    lea.l x_src(a5),a1
    moveq.l #SR_SIZEOF/4-1,d0
.copy
    move.l (a2)+,(a1)+
    dbra d0,.copy
    lea.l k_src(a5),a2
    move.l #$80000,d0
    move.l d0,SR_OFF(a2)
    move.l d0,SR_SIZE(a2)
    move.l d0,x_src+SR_SIZE(a5)
    bra.b .ext
.single
    tst.w g_fastext(a5)
    bne.b .fastext
    move.l o_ext(a5),d0
    bne.b .extfile
    tst.l o_exttable(a5)
    beq .kick
    lea.l exttablemsg(pc),a0
    bra refuse0
;FASTROM's extended half, read where it lies as the kickstart is.
.fastext
    lea.l x_src(a5),a2
    clr.l SR_HANDLE(a2)
    move.l #EXTBASE,SR_MEM(a2)
    clr.l SR_OFF(a2)
    move.l #$80000,SR_SIZE(a2)
    lea.l fastextname(pc),a0
    move.l a0,SR_PATH(a2)
    bra.b .ext
.extfile
    movea.l d0,a0
    lea.l x_src(a5),a2
    bsr opensource
    cmpi.l #$80000,SR_SIZE(a2)
    beq.b .ext
    lea.l g_args(a5),a1
    move.l SR_PATH(a2),(a1)+
    move.l SR_SIZE(a2),(a1)+
    lea.l notextsizemsg(pc),a0
    bra refuseargs
.ext
    lea.l x_src(a5),a2
    move.l #$80000,k_size(a5)
    bsr romhead
    move.l #EXTBASE,k_base(a5)
    cmpi.w #KMODE_MAP,k_mode(a5)
    beq.b .exttableless
    bsr exttable
.exttableless
    move.l k_sum(a5),x_sum(a5)
    move.w k_order(a5),x_order(a5)
    move.l #$80000,k_xsize(a5)
.kick
    lea.l k_src(a5),a2
    move.l SR_SIZE(a2),k_size(a5)
    tst.l k_xsize(a5)
    beq.b .paired
    cmpi.l #$80000,k_size(a5)
    beq.b .paired
    move.l o_pos(a5),g_args(a5)
    lea.l notpairmsg(pc),a0
    bra refuseargs
.paired
    bsr romhead
    bsr imagerelease
    bsr execgate
;A map needs no table; one looked for only once the image is read, should the map come down to a relocation.
    move.w #1,k_tableless(a5)
    cmpi.w #KMODE_MAP,k_mode(a5)
    beq.b .tableless
    bsr kicktable
.tableless
    lea.l o_patch(a5),a1
    move.w o_npatch(a5),d2
    bra.b .patchin
.patch
    movea.l (a1)+,a0
    move.l k_sum(a5),d0
    bsr loadpatch
.patchin
    dbra d2,.patch
    bsr samekick
    move.l k_size(a5),d0
    move.l d0,k_align(a5)
    move.l k_xsize(a5),d1
    beq.b .alone
    move.l d1,k_align(a5)
.alone
    add.l d1,d0
    move.l d0,k_total(a5)
    bsr kickplace
    bsr execroom
    move.l k_xsize(a5),d2
    beq.b .kickread
    lea.l x_src(a5),a2
    moveq.l #0,d1
    movea.l k_buf(a5),a0
    bsr fetch
    move.l d2,d0
    move.w x_order(a5),d1
    bsr undo
    move.l x_sum(a5),d1
    bsr intact
.kickread
    lea.l k_src(a5),a2
    moveq.l #0,d1
    movea.l k_buf(a5),a0
    adda.l k_xsize(a5),a0
    move.l k_size(a5),d2
    bsr fetch
    move.l d2,d0
    bsr undoorder
    move.l k_sum(a5),d1
    bsr intact
    bsr readsums
    tst.w k_mode(a5)
    beq.b .settled
    bsr kickentry
    cmpi.w #KMODE_MAP,k_mode(a5)
    bne.b .settled
    bsr mmuloads
.settled
    bsr maponly
    tst.w k_tableless(a5)
    beq.b .tablesin
    cmpi.w #KMODE_MAP,k_mode(a5)
    beq.b .tablesin
    bsr latetables
.tablesin
    bsr mmureport
    bsr closesources
    move.l k_base(a5),d1
    bsr keymapsites
    move.w g_nkeymap(a5),d0
    bmi.b .nowack
    cmpi.w #1,d0
    beq.b .nowack
    ext.l d0
    move.l d0,g_args(a5)
    lea.l keymapmsg(pc),a0
    bra refuseargs
.nowack
    cmpi.w #KMODE_MAP,k_mode(a5)
    bne.b .relocating
    movea.l k_buf(a5),a0
    adda.l k_xsize(a5),a0
    move.l k_size(a5),d0
    bra .tied
.relocating
    lea.l g_ranges(a5),a0
    tst.l k_xsize(a5)
    bne.b .pair
    move.l k_base(a5),d0
    move.l d0,RG_LO(a0)
    add.l k_size(a5),d0
    addi.l #PASTTOP,d0
    move.l d0,RG_HI(a0)
    move.l k_dest(a5),d0
    sub.l k_base(a5),d0
    move.l d0,RG_DELTA(a0)
    move.w #1,g_nranges(a5)
    bra.b .ranged
;Either ROM points into either, so a site moves by the delta of the ROM its value lies in, as kickimage.relocatepair moves it.
.pair
    move.l #EXTBASE,d0
    move.l d0,RG_LO(a0)
    add.l k_xsize(a5),d0
    move.l d0,RG_HI(a0)
    move.l k_dest(a5),d0
    subi.l #EXTBASE,d0
    move.l d0,RG_DELTA(a0)
    move.l k_base(a5),d0
    move.l d0,RG_SIZEOF+RG_LO(a0)
    add.l k_size(a5),d0
    move.l d0,RG_SIZEOF+RG_HI(a0)
    move.l k_dest(a5),d0
    add.l k_xsize(a5),d0
    sub.l k_base(a5),d0
    move.l d0,RG_SIZEOF+RG_DELTA(a0)
    move.w #2,g_nranges(a5)
    movea.l k_buf(a5),a0
    lea.l g_exttable(a5),a1
    move.l k_xsize(a5),d0
    move.l #EXTBASE,d1
    move.l k_dest(a5),d2
    sub.l d1,d2
    bsr relocate
    bsr resum
.ranged
    movea.l k_buf(a5),a0
    adda.l k_xsize(a5),a0
    lea.l g_table(a5),a1
    move.l k_size(a5),d0
    move.l k_base(a5),d1
    move.l k_dest(a5),d2
    add.l k_xsize(a5),d2
    sub.l d1,d2
    bsr relocate
;A table made for the kickstart ROM kicked alone leaves its pointers into the extended ROM where they are, and the pair would then look for that ROM in its socket.
    tst.l k_xsize(a5)
    beq.b .tied
    tst.w g_infirst(a5)
    bne.b .tied
    lea.l g_table(a5),a1
    move.l TB_NAME(a1),g_args(a5)
    lea.l alonemsg(pc),a0
    bra refuseargs
.tied
    move.l d0,d1
    bsr runsat
    exg.l d0,d1
    bsr applypatchfiles
    move.l k_block(a5),d2
    bsr decodepatches
    tst.w k_mode(a5)
    beq.b .unmmu
    bsr mmupatches
.unmmu
    move.w g_nkeymap(a5),d0
    cmpi.w #1,d0
    bne.b .nokeymap
    move.l g_keymap(a5),d0
    clr.l 0(a0,d0.l)
.nokeymap
    bsr earlytag
    move.l k_size(a5),d0
    bsr resum
    move.l k_total(a5),k_checked(a5)
    movem.l (sp)+,d0-d3/a0-a2
    rts
;Whether this kick writes the RTF_SINGLETASK RomTag that lists the recorded boards before exec moves ExecBase into the best memory listed, as softkick.py's _earlygate, earlysite and earlypatches decide it, in their order.
;k_early = the tag's address once written into the image at k_buf, or 0 with k_earlywhy = the reason, a format taking k_earlyarg.
earlytag:
    movem.l d0-d7/a0-a4,-(sp)
    clr.l k_early(a5)
    lea.l earlysave(pc),a0
    tst.l o_save(a5)
    bne .why
    tst.w o_inplace(a5)
    bne .why
    lea.l earlyaros(pc),a0
    tst.w k_ishunk(a5)
    bne .why
    tst.w k_aros(a5)
    bne .why
    lea.l earlyext(pc),a0
    tst.l k_xsize(a5)
    bne .why
    tst.l o_exec(a5)
    bne .why
    lea.l earlynoaddmem(pc),a0
    tst.w o_noaddmem(a5)
    bne .why
    lea.l earlyold(pc),a0
    cmpi.l #36,k_version(a5)
    blo .why
;The ROM in the socket is the one that runs at the next reset, whatever runs now.
    bsr socketversion
    move.l d0,k_earlyarg(a5)
    lea.l earlysocket(pc),a0
    cmpi.w #36,d0
    blo .why
    lea.l earlyzorro(pc),a0
    lea.l k_cds(a5),a1
    move.w k_reach(a5),d0
    bra.b .cdin
.cd
    movea.l (a1)+,a2
    moveq.l #$ffffffc0,d1
    and.b cd_Rom+er_Type(a2),d1
    cmpi.b #$c0,d1
    beq.b .scan
.cdin
    dbra d0,.cd
    bra .why
;One pass, in the cold start's own steps: a span runs from a Resident's tag to the further of its 26 bytes and rt_EndSkip; a run of 28+ $FF before the checksum is the site when no span reaches into it, so the furthest span end before it decides.
.scan
    movea.l k_buf(a5),a3
    move.l k_size(a5),d7
    bsr runsat
    move.l d0,d6
    lea.l -SUMOFFSET(a3,d7.l),a4
    move.l #$01000100,d2 ;expansion.library's rt_Pri low, exec.library's high, neither seen
    moveq.l #-1,d4
    moveq.l #0,d5
    movea.l a3,a2
.out
    cmpa.l a4,a2
    bhs.b .scanned
    move.w (a2)+,d0
    cmpi.w #$ffff,d0
    beq.b .open
    cmpi.w #RTC_MATCHWORD,d0
    bne.b .out
    lea.l -2(a2),a0
    bsr.b .resident
    bra.b .out
;A run opens on a word of $FFFF, at the byte before it when that is $FF too, and ends at the next other word, through that word's first byte when that is.
.open
    lea.l -2(a2),a0
    move.l a0,d3
    sub.l a3,d3
    beq.b .in
    cmpi.b #$ff,-1(a0)
    bne.b .in
    subq.l #1,d3
.in
    cmpa.l a4,a2
    bhs.b .last
    move.w (a2)+,d0
    cmpi.w #$ffff,d0
    beq.b .in
    lea.l -2(a2),a0
    move.l a0,d1
    sub.l a3,d1
    cmpi.b #$ff,(a0)
    bne.b .closed
    addq.l #1,d1
.closed
    bsr.b .close
    cmpi.w #RTC_MATCHWORD,d0
    bne.b .out
    bsr.b .resident
    bra.b .out
.last
    move.l a4,d1
    sub.l a3,d1
    bsr.b .close
.scanned
    lea.l earlylayout(pc),a0
    cmpi.w #110,d2
    bne.b .why
    swap d2
    cmpi.w #105,d2
    bne.b .why
    lea.l earlyroom(pc),a0
    tst.l d4
    bmi.b .why
    addq.l #1,d4
    andi.w #$fffe,d4
    lea.l 0(a3,d4.l),a0
    add.l d6,d4
    move.l d4,k_early(a5)
    move.w #RTC_MATCHWORD,(a0)+
    move.l d4,(a0)+
    moveq.l #RT_SIZEOF,d0
    add.l d4,d0
    move.l d0,(a0)+
    move.l #(RTF_SINGLETASK<<24)|(1<<16)|KICKRESIDENT_EARLYPRI,(a0)+
    movea.l k_block(a5),a1
    lea.l KICKBLOCK_STRINGS+earlyname-residentname(a1),a2
    move.l a2,(a0)+
    lea.l KICKBLOCK_STRINGS+earlyid-residentname(a1),a2
    move.l a2,(a0)+
    lea.l KICKBLOCK_RESIDENT+KICKRESIDENT_OFF_EARLY(a1),a2
    move.l a2,(a0)
    bra.b .done
.why
    move.l a0,k_earlywhy(a5)
.done
    movem.l (sp)+,d0-d7/a0-a4
    rts
;d3 = a run's first byte, d1 = past its last.
.close
    sub.l d3,d1
    cmpi.l #28,d1
    blo.b .short
    cmp.l d3,d5
    bhi.b .short
    move.l d3,d4
.short
    rts
;a0 = a word of $4AFC: a Resident when it points at itself and lies where softkick.py's scan looks.
.resident
    move.l a0,d0
    sub.l a3,d0
    move.l d7,d1
    subi.l #RT_SIZEOF,d1
    cmp.l d1,d0
    bhs.b .notone
    move.l d6,d1
    add.l d0,d1
    cmp.l RT_MATCHTAG(a0),d1
    bne.b .notone
    movea.l d0,a1
    lea.l RT_SIZEOF(a1),a1
    move.l RT_ENDSKIP(a0),d1
    sub.l d6,d1
    bcs.b .spanned
    cmpa.l d1,a1
    bhs.b .spanned
    movea.l d1,a1
.spanned
    cmpa.l d5,a1
    bls.b .kept
    move.l a1,d5
.kept
    btst.b #RTB_SINGLETASK,RT_FLAGS(a0)
    beq.b .notone
    move.l RT_NAME(a0),d1
    sub.l d6,d1
    cmp.l d7,d1
    bhs.b .notone
    move.l a2,-(sp)
    lea.l 0(a3,d1.l),a2
    lea.l expansionname(pc),a1
    bsr.b .same
    beq.b .expansion
    lea.l 0(a3,d1.l),a2
    lea.l execname(pc),a1
    bsr.b .same
    bne.b .named
    swap d2
    bsr.b .pri
    swap d2
    bra.b .named
.expansion
    bsr.b .pri
.named
    movea.l (sp)+,a2
.notone
    rts
.pri
    move.b RT_PRI(a0),d0
    ext.w d0
    move.w d0,d2
    rts
;Z set when the name at a2 is the one at a1, through its NUL.
.same
    move.b (a1)+,d0
    cmp.b (a2)+,d0
    bne.b .differ
    tst.b d0
    bne.b .same
.differ
    rts
;softkick.py's line on that RomTag, with the image's checksum once it is summed; the reason is formatted first, on the stack, as it may carry the socket ROM's version.
earlyreport:
    lea.l g_args(a5),a1
    move.l k_early(a5),d0
    beq.b .none
    move.l d0,(a1)+
    move.l #KICKRESIDENT_EARLYPRI,(a1)+
    movea.l k_buf(a5),a0
    adda.l k_total(a5),a0
    move.l -SUMOFFSET(a0),(a1)+
    lea.l earlymsg(pc),a0
    bra printargs
.none
    lea.l -128(sp),sp
    movem.l a2-a3/a6,-(sp)
    movea.l k_earlywhy(a5),a0
    lea.l k_earlyarg(a5),a1
    lea.l putch,a2
    lea.l 12(sp),a3
    movea.l $4.w,a6
    jsr _LVORawDoFmt(a6)
    lea.l 12(sp),a0
    move.l a0,g_args(a5)
    movem.l (sp)+,a2-a3/a6
    lea.l earlynonemsg(pc),a0
    bsr printargs
    lea.l 128(sp),sp
    rts
;A hunk ROM, AROS's: it carries its own relocations, so it takes no table and no PATCH; laid out at its destination, its MEMF_KICK hunks' RomTags gathered, and summed only where a decoded patch landed.
kickhunk:
    movem.l d0-d2/a0-a2,-(sp)
    tst.l o_table(a5)
    bne.b .tabled
    tst.l o_ext(a5)
    bne.b .tabled
    tst.l o_exttable(a5)
    bne.b .tabled
    tst.w o_npatch(a5)
    beq.b .alone
.tabled
    move.l o_pos(a5),g_args(a5)
    lea.l hunktablemsg(pc),a0
    bra refuseargs
.alone
    move.w #1,k_ishunk(a5)
    lea.l k_src(a5),a2
    bsr inmemory
    movea.l SR_MEM(a2),a0
    move.l SR_SIZE(a2),d0
    bsr hunkscan
    move.l d0,k_flat(a5)
    lea.l g_head(a5),a0
    moveq.l #32/4-1,d0
.clear
    clr.l (a0)+
    dbra d0,.clear
    lea.l g_hunks(a5),a1
    move.l HK_DATALEN(a1),d0
    beq.b .headed
    moveq.l #32,d1
    cmp.l d1,d0
    bls.b .short
    move.l d1,d0
.short
    movea.l SR_MEM(a2),a0
    adda.l HK_DATA(a1),a0
    lea.l g_head(a5),a1
    jsr _LVOCopyMem(a6)
.headed
    move.w g_head(a5),d0
    cmpi.w #$1111,d0
    beq.b .magic
    cmpi.w #$1114,d0
    bne.b .noheader
.magic
    cmpi.w #$4EF9,g_head+2(a5)
    beq.b .header
.noheader
    move.l o_pos(a5),g_args(a5)
    lea.l hunkheadermsg(pc),a0
    bra refuseargs
.header
    bsr imagerelease
    clr.w k_aros(a5)
    cmpi.l #'AROS',g_head+$18(a5)
    bne.b .commodore
    move.w #1,k_aros(a5)
;A power of two from 512K, since the image is placed aligned to its size, with the end clear for the checksum a patch rewrites there.
.commodore
    move.l k_flat(a5),d0
    addi.l #SUMOFFSET-1,d0
    cmpi.l #$1000000,d0
    blo.b .fits
    lea.l g_args(a5),a1
    move.l o_pos(a5),(a1)+
    move.l k_flat(a5),(a1)+
    lea.l hunkbigmsg(pc),a0
    bra refuseargs
.fits
    move.l #$80000,d1
.grow
    cmp.l d0,d1
    bhi.b .grown
    add.l d1,d1
    bra.b .grow
.grown
    move.l d1,k_size(a5)
    move.l d1,k_total(a5)
    moveq.l #4,d0
    move.l d0,k_align(a5)
    bsr kickplace
    movea.l k_buf(a5),a0
    move.l k_dest(a5),d0
    move.l k_total(a5),d1
    bsr hunkflatten
    bsr hunktags
    movea.l k_buf(a5),a0
    move.l k_total(a5),d0
    move.l k_dest(a5),d1
    move.l k_block(a5),d2
    bsr decodepatches
    bsr earlytag
    move.w g_nreset(a5),d0
    or.w g_ngate(a5),d0
    or.w g_novl(a5),d0
    or.w g_nc0(a5),d0
    or.w g_nmask(a5),d0
    or.w g_nwackmask(a5),d0
    or.w g_nromfix(a5),d0
    or.w g_nextrom(a5),d0
    beq.b .unpatched
    move.l k_total(a5),d0
    bsr resum
.unpatched
    movem.l (sp)+,d0-d2/a0-a2
    rts
;k_total and k_align set; k_dest, k_kind and k_block = where the image and its block go, and k_buf where the image is built: its destination, reserved, or for SAVE and INPLACE a buffer.
kickplace:
    movem.l d0-d1/a0-a1,-(sp)
    clr.l k_below(a5)
    tst.w k_mode(a5)
    beq.b .nobelow
    move.l #KICKMMU_SIZE,k_below(a5)
.nobelow
    tst.w o_destgiven(a5)
    beq.b .choose
    move.l o_dest(a5),d0
    move.l d0,k_dest(a5)
    move.w #-1,k_kind(a5)
    move.l k_align(a5),d1
    subq.l #1,d1
    and.l d1,d0
    beq.b .aligned
    lea.l g_args(a5),a1
    move.l k_dest(a5),(a1)+
    move.l k_align(a5),(a1)+
    lea.l unalignedmsg2(pc),a0
    bra refuseargs
;A DEST on a board the stub's walk does not reach would kick and then fall back to the ROM at the reset.
.aligned
    bsr snapcds
    bsr stubwalk
    move.l k_dest(a5),d0
    move.l k_total(a5),d1
    sub.l k_below(a5),d0
    add.l k_below(a5),d1
    bsr stopped
    beq.b .reached
    lea.l g_args(a5),a1
    move.l k_dest(a5),(a1)+
    bsr stopargs
    lea.l unreacheddestmsg(pc),a0
    bra refuseargs
;So would one that holds a word the socket ROM writes before the stub runs. Not for SAVE, which arms nothing: where its image will lie, and under which ExecBase, is not this machine's to say.
.reached
    tst.l o_save(a5)
    bne.b .placed
    move.l k_dest(a5),d0
    move.l k_total(a5),d1
    sub.l k_below(a5),d0
    add.l k_below(a5),d1
    bsr sizerword
    beq.b .placed
    lea.l sizeddestmsg(pc),a0
    move.l k_dest(a5),d1
    bra.b .sized
.choose
    move.l k_total(a5),d0
    move.l k_want(a5),d1
    bsr choosedest
.placed
    bsr mmuplace
    move.l o_block(a5),d0
    tst.w o_blockgiven(a5)
    bne.b .blocked
    move.l k_dest(a5),d0
    sub.l k_below(a5),d0
    moveq.l #-1,d1
;Never slow under EXEC, which exec 45.20 sizes for itself; SAVE places no exec, so its file is the one it saves without EXEC.
    tst.l o_exec(a5)
    beq.b .anyblock
    tst.l o_save(a5)
    bne.b .anyblock
    moveq.l #3,d1
.anyblock
    bsr chooseblock
.blocked
    move.l d0,k_block(a5)
    tst.l o_save(a5)
    bne.b .buffer
    move.l #KICKBLOCK_SIZE,d1
    bsr sizerword
    beq.b .whole
    lea.l sizedblockmsg(pc),a0
    move.l k_block(a5),d1
;a0 = the refusal, d1 = the address given, d0 = the word it holds.
.sized
    lea.l g_args(a5),a1
    move.l d1,(a1)+
    move.l d0,(a1)+
    pea.l sizedwhy(pc)
    move.l (sp)+,(a1)+
    bra refuseargs
.whole
    tst.w o_inplace(a5)
    bne.b .buffer
    bsr reserveboth
    move.l k_dest(a5),k_buf(a5)
    bra.b .done
.buffer
    move.l k_total(a5),d0
    moveq.l #0,d1
    bsr tempalloc
    move.l d0,k_buf(a5)
.done
    movem.l (sp)+,d0-d1/a0-a1
    rts
reserveboth:
    movem.l d0-d1/a0,-(sp)
    move.l k_dest(a5),d0
    move.l k_total(a5),d1
    sub.l k_below(a5),d0
    add.l k_below(a5),d1
    lea.l imagewhat(pc),a0
    bsr reserve
    move.l k_block(a5),d0
    move.l #KICKBLOCK_SIZE,d1
    lea.l blockwhat(pc),a0
    bsr reserve
    movem.l (sp)+,d0-d1/a0
    rts
;k_mode = what the MMU does for this kick by its options and the CPU, k_why the reason it does less than map; kickrom lowers it once the image is read, where the image asks that.
kickmode:
    movem.l d0/a0-a1,-(sp)
    lea.l whynommu(pc),a0
    tst.w o_nommu(a5)
    bne.b .plain
    lea.l whyflash(pc),a0
    tst.l o_save(a5)
    bne.b .plain
    tst.w o_inplace(a5)
    bne.b .plain
    lea.l whyexec(pc),a0
    tst.l o_exec(a5)
    bne.b .plain
    lea.l whycpu(pc),a0
    bsr mmukind
    cmpi.w #KICKMMU_68030,d0
    bne.b .plain
    lea.l whyoff(pc),a0
    bsr translates
    tst.l d0
    beq.b .plain
    bsr socketreset
    tst.l d0
    bne.b .reset
    lea.l noresetmsg(pc),a0
    bra refuse0
.reset
    move.w #KMODE_MAP,k_mode(a5)
    suba.l a0,a0
    tst.w o_relocate(a5)
    beq.b .set
    move.w #KMODE_PROTECT,k_mode(a5)
    lea.l whyrelocate(pc),a0
    bra.b .set
.plain
    move.w #KMODE_PLAIN,k_mode(a5)
.set
    move.l a0,k_why(a5)
    movem.l (sp)+,d0/a0-a1
    rts
;k_area = where the MMU's area goes, directly below the image, which has to answer after a RESET a program makes with translation still on: past 16 MB, where chip under /OVL and Zorro II boards are not.
;Lower than that, no MMU: RELOCATE asked for it and is refused, and without DEST the image is placed again without the area.
mmuplace:
    movem.l d0-d1/a0-a1,-(sp)
    tst.w k_mode(a5)
    beq.b .done
    move.l k_dest(a5),d0
    sub.l k_below(a5),d0
    cmpi.l #$01000000,d0
    bhs.b .high
    lea.l g_args(a5),a1
    move.l k_dest(a5),(a1)+
    lea.l lowrelocatemsg(pc),a0
    tst.w o_relocate(a5)
    bne refuseargs
    move.w #KMODE_PLAIN,k_mode(a5)
    lea.l whylow(pc),a0
    move.l a0,k_why(a5)
    clr.l k_below(a5)
    tst.w o_destgiven(a5)
    bne.b .done
    move.l k_total(a5),d0
    move.l k_want(a5),d1
    bsr choosedest
    bra.b .done
.high
    move.l d0,k_area(a5)
.done
    movem.l (sp)+,d0-d1/a0-a1
    rts
;The image's entry as the area's routine takes it over, as softkick.py's mmuentry reads it: a reset before it, then a lea to sp or a bra.w. k_goes is where the image goes on, an offset in the kickstart ROM.
;Any other entry and the MMU is not used, with the reason.
kickentry:
    movem.l d0-d1/a0,-(sp)
    movea.l k_buf(a5),a0
    adda.l k_xsize(a5),a0
    move.l 4(a0),d0
    sub.l k_base(a5),d0
    cmpi.l #2,d0
    blo.b .unknown
    move.l k_size(a5),d1
    subq.l #6,d1
    cmp.l d1,d0
    bhs.b .unknown
    btst #0,d0
    bne.b .unknown
    move.l d0,k_entryoff(a5)
    cmpi.w #$4E70,-2(a0,d0.l)
    bne.b .unknown
    move.w 0(a0,d0.l),d1
    cmpi.w #$4FF8,d1
    beq.b .leaw
    cmpi.w #$4FF9,d1
    beq.b .leal
    cmpi.w #$6000,d1
    bne.b .unknown
    move.w 2(a0,d0.l),d1
    ext.l d1
    add.l d0,d1
    addq.l #2,d1
    move.l d1,k_goes(a5)
    clr.l k_stack(a5)
    bra.b .known
.leaw
    move.w 2(a0,d0.l),d1
    ext.l d1
    move.l d1,k_stack(a5)
    addq.l #4,d0
    move.l d0,k_goes(a5)
    bra.b .known
.leal
    move.l 2(a0,d0.l),k_stack(a5)
    addq.l #6,d0
    move.l d0,k_goes(a5)
    bra.b .known
.unknown
    move.w #KMODE_PLAIN,k_mode(a5)
    lea.l whyentry(pc),a0
    move.l a0,k_why(a5)
.known
    movem.l (sp)+,d0-d1/a0
    rts
;k_mode lowered to KMODE_PROTECT where the kickstart ROM loads the MMU's own registers by a 68030 PMOVE (the A3000 builds), as kickpatch.py's mmuwrites finds them: it is relocated, not mapped under its feet.
mmuloads:
    movem.l d0-d3/a0-a1,-(sp)
    movea.l k_buf(a5),a0
    adda.l k_xsize(a5),a0
    move.l k_size(a5),d3
    subq.l #6,d3
    lsr.l #1,d3
.scan
    move.w (a0),d0
    move.w d0,d1
    andi.w #$FFC0,d1
    cmpi.w #$F000,d1
    bne.b .next
    move.w d0,d1
    lsr.w #3,d1
    andi.w #7,d1
    cmpi.w #2,d1
    beq.b .ea
    cmpi.w #5,d1
    beq.b .ea
    cmpi.w #6,d1
    beq.b .ea
    cmpi.w #7,d1
    bne.b .next
    move.w d0,d1
    andi.w #7,d1
    cmpi.w #1,d1
    bhi.b .next
.ea
    move.w 2(a0),d1
    lea.l mmuloadops(pc),a1
.op
    move.w (a1)+,d2
    beq.b .next
    cmp.w d2,d1
    bne.b .op
    move.w #KMODE_PROTECT,k_mode(a5)
    lea.l whyloads(pc),a1
    move.l a1,k_why(a5)
    bra.b .done
.next
    addq.l #2,a0
    subq.l #1,d3
    bpl.b .scan
.done
    movem.l (sp)+,d0-d3/a0-a1
    rts
;A 68030 PMOVE's second word into TC, SRP, CRP, TT0 or TT1, FD or not.
mmuloadops:
    dc.w $4000,$4100,$4800,$4900,$4C00,$4D00,$0800,$0900,$0C00,$0D00,0
;The tables a relocation needs, for a map that came down to one once the image was read: the extended ROM's under its own checksum and base, then the kickstart ROM's.
latetables:
    movem.l d0/a2,-(sp)
    tst.l k_xsize(a5)
    beq.b .kick
    move.l k_sum(a5),-(sp)
    move.l k_base(a5),-(sp)
    move.l k_size(a5),-(sp)
    move.l x_sum(a5),k_sum(a5)
    move.l #EXTBASE,k_base(a5)
    move.l #$80000,k_size(a5)
    lea.l x_src(a5),a2
    bsr.b exttable
    move.l (sp)+,k_size(a5)
    move.l (sp)+,k_base(a5)
    move.l (sp)+,k_sum(a5)
.kick
    lea.l k_src(a5),a2
    bsr.b kicktable
    movem.l (sp)+,d0/a2
    rts
;a2 = the kickstart ROM's source: its table found and matched.
kicktable:
    movem.l d0/a0-a1,-(sp)
    clr.w k_tableless(a5)
    move.l o_table(a5),d0
    lea.l g_table(a5),a1
    bsr findtable
    lea.l g_table(a5),a0
    bsr matchtable
    movem.l (sp)+,d0/a0-a1
    rts
;a2 = the extended ROM's source: its table found and matched.
exttable:
    movem.l d0/a0-a1,-(sp)
    move.l o_exttable(a5),d0
    lea.l g_exttable(a5),a1
    bsr findtable
    lea.l g_exttable(a5),a0
    bsr matchtable
    movem.l (sp)+,d0/a0-a1
    rts
;Says what the MMU does for this kick, as softkick.py's kick says it.
mmureport:
    movem.l d0/a0-a1,-(sp)
    lea.l g_args(a5),a1
    move.l k_why(a5),(a1)
    lea.l mmumapmsg(pc),a0
    cmpi.w #KMODE_MAP,k_mode(a5)
    beq.b .say
    lea.l mmuprotectmsg(pc),a0
    cmpi.w #KMODE_PROTECT,k_mode(a5)
    beq.b .say
    lea.l mmuplainmsg(pc),a0
.say
    bsr printargs
    movem.l (sp)+,d0/a0-a1
    rts
;The MMU's area below the image, made where it lies as softkick.py's mmuarea makes it: mmukick.o, the image's header with its jmp on the routine, the fields, the map, and the tables
;buildtables makes of the map, the very routine the host runs there. The area is the image's start from here on, since the stub checks and enters the two as one.
areaarm:
    movem.l d0-d2/a0-a2,-(sp)
    tst.w k_mode(a5)
    beq .done
    movea.l k_area(a5),a2
    movea.l a2,a0
    move.w #KICKMMU_SIZE/4-1,d0
.clear
    clr.l (a0)+
    dbra d0,.clear
    lea.l mmukickstub(pc),a0
    movea.l a2,a1
    move.w #KICKMMU_STUBSIZE/2-1,d0
.copy
    move.w (a0)+,(a1)+
    dbra d0,.copy
    movea.l k_buf(a5),a0
    movea.l a2,a1
    moveq.l #KICKMMU_HEADERSIZE/2-1,d0
.head
    move.w (a0)+,(a1)+
    dbra d0,.head
    lea.l KICKMMU_ENTRY(a2),a0
    move.l a0,4(a2)
    move.l #$80000002,KICKMMU_OFF_CRP(a2)
    lea.l KICKMMU_ROOT(a2),a0
    move.l a0,KICKMMU_OFF_CRP+4(a2)
    move.l #KICKMMU_TC,KICKMMU_OFF_TC(a2)
    bsr runsat
    add.l k_goes(a5),d0
    move.l d0,KICKMMU_OFF_CONTINUE(a2)
    move.l k_stack(a5),KICKMMU_OFF_SP(a2)
    bsr socketreset
    move.l d0,KICKMMU_OFF_RESET(a2)
    move.l k_block(a5),KICKMMU_OFF_BLOCK(a2)
;The map: under a map the kickstart ROM's window on its copy, a 256K image's mirror below it and a 1 MB image's extended ROM; then the image where it lies, onto itself.
    lea.l KICKMMU_MAP(a2),a1
    cmpi.w #KMODE_MAP,k_mode(a5)
    bne.b .lies
    move.l k_base(a5),(a1)+
    move.l k_dest(a5),d0
    add.l k_xsize(a5),d0
    move.l d0,(a1)+
    move.l k_size(a5),(a1)+
    cmpi.l #$40000,k_size(a5)
    bne.b .nomirror
    move.l k_base(a5),d1
    sub.l k_size(a5),d1
    move.l d1,(a1)+
    move.l d0,(a1)+
    move.l k_size(a5),(a1)+
.nomirror
    tst.l k_xsize(a5)
    beq.b .lies
    move.l #EXTBASE,(a1)+
    move.l k_dest(a5),(a1)+
    move.l k_xsize(a5),(a1)+
.lies
    move.l k_dest(a5),(a1)+
    move.l k_dest(a5),(a1)+
    move.l k_total(a5),(a1)+
    clr.l (a1)+
    clr.l (a1)+
    clr.l (a1)
    movea.l a2,a0
    lea.l mmukickstub+KICKMMU_BUILD(pc),a1
    jsr (a1)
    beq.b .built
    lea.l tablesmsg(pc),a0
    bra refuse0
.built
    move.l a2,g_args(a5)
    lea.l areamsg(pc),a0
    bsr printargs
    move.l a2,k_dest(a5)
    move.l #KICKMMU_SIZE,d0
    add.l d0,k_total(a5)
    add.l d0,k_checked(a5)
.done
    movem.l (sp)+,d0-d2/a0-a2
    rts
;The modules a kick under the MMU carries in its block: romfix for a 1.x image, which plants SetPatch-01 and stands in for SetPatch 1.x there, then kickmark, which plants a marked one where none is.
kickmodules:
    movem.l d0/a0,-(sp)
    tst.w k_mode(a5)
    beq.b .none
    move.l k_block(a5),m_block(a5)
    cmpi.l #36,k_version(a5)
    bhs.b .mark
    lea.l romfixstub,a0
    move.l #romfixend-romfixstub,d0
    bsr.b kickmodule
.mark
    lea.l kickmarkstub,a0
    move.l #kickmarkend-kickmarkstub,d0
    bsr.b kickmodule
.none
    movem.l (sp)+,d0/a0
    rts
;a0 = one of our BlizKick-shaped modules, d0 = its bytes: put in the armed block's free space and registered as LOADMODULE registers one there.
kickmodule:
    movem.l d0-d3/a0-a2,-(sp)
    movea.l a0,a2
    move.l d0,d2
    bsr blockalloc
    move.l d0,d3
    movea.l a2,a0
    movea.l d3,a1
    move.l d2,d0
    jsr _LVOCopyMem(a6)
    movea.l d3,a1
    lea.l BKMODULE_RESIDENT(a1),a1
    move.l a1,d0
    add.l d0,RT_MATCHTAG(a1)
    add.l d0,RT_ENDSKIP(a1)
    add.l d0,RT_NAME(a1)
    add.l d0,RT_IDSTRING(a1)
    add.l d0,RT_INIT(a1)
    move.l d3,d0
    move.l d2,d1
    bsr addmodule
    move.l a1,d0
    bsr addkicktag
    lea.l g_args(a5),a0
    move.l RT_NAME(a1),(a0)+
    move.l a1,(a0)+
    lea.l kickmodulemsg(pc),a0
    bsr printargs
    movem.l (sp)+,d0-d3/a0-a2
    rts
;BoingBag 2's SetPatch installs exec 45.20 as 45.57: SoftVer 57.
EXECSOFTVER equ $002D0039
;EXEC: a 512K kickstart 40 alone, as kick --exec takes, and EXEC's file checked before anything is reserved.
execgate:
    movem.l d0/a0-a1,-(sp)
    tst.l o_exec(a5)
    beq.b .done
    lea.l g_args(a5),a1
    move.l o_pos(a5),(a1)+
    lea.l execextmsg(pc),a0
    tst.l k_xsize(a5)
    bne refuseargs
    move.l k_version(a5),(a1)+
    lea.l execversionmsg(pc),a0
    cmpi.l #40,k_version(a5)
    bne refuseargs
    bsr.b execload
.done
    movem.l (sp)+,d0/a0-a1
    rts
;EXEC's file, checked as far as the kick needs it and no further: one code hunk from the $1114 jmp the stub enters, the range table in it once by the physical ROM's pairs, and alert.hook's RomTag where the table's own range ends.
execload:
    movem.l d0-d3/a0-a2,-(sp)
    movea.l o_exec(a5),a0
    bsr loadfile
    move.l a0,e_file(a5)
    move.l d0,e_filesize(a5)
    lea.l notexechunkmsg(pc),a2
    cmpi.l #4,d0
    blo.b .refuse
    cmpi.l #HUNK_HEADER,(a0)
    bne.b .refuse
    bsr.b execscan
    move.l d0,e_size(a5)
    lea.l notexeccodemsg(pc),a2
    cmpi.w #1,g_nhunks(a5)
    bne.b .refuse
    cmpi.w #HUNK_CODE,g_hunks+HK_TYPE(a5)
    bne.b .refuse
    movea.l e_file(a5),a0
    adda.l g_hunks+HK_DATA(a5),a0
    move.l g_hunks+HK_DATALEN(a5),d2
    lea.l notexecheadmsg(pc),a2
    moveq.l #RT_SIZEOF,d0
    cmp.l d0,d2
    blo.b .refuse
    cmpi.l #$11144EF9,(a0)
    bne.b .refuse
    moveq.l #0,d3
    movea.l a0,a1
    move.l d2,d1
    subi.l #20,d1
    lsr.l #1,d1
.scan
    cmpi.l #$F80000,(a1)
    bne.b .next
    cmpi.l #$1000000,4(a1)
    bne.b .next
    cmpi.l #EXTROMBASE,8(a1)
    bne.b .next
    cmpi.l #$F80000,12(a1)
    bne.b .next
    cmpi.l #-1,16(a1)
    bne.b .next
    addq.l #1,d3
    move.l a1,d0
    sub.l a0,d0
    subq.l #8,d0
    move.l d0,e_table(a5)
.next
    addq.l #2,a1
    subq.l #1,d1
    bpl.b .scan
    cmpi.l #1,d3
    beq.b .once
    lea.l g_args(a5),a1
    move.l o_exec(a5),(a1)+
    move.l d3,(a1)+
    lea.l notexectablemsg(pc),a0
    bra refuseargs
.once
    lea.l notexechookmsg(pc),a2
    move.l e_table(a5),d0
    bmi.b .refuse
    tst.l 0(a0,d0.l)
    bne.b .refuse
    move.l 4(a0,d0.l),d1
    move.l d1,e_hook(a5)
    btst.l #0,d1
    bne.b .refuse
    move.l d1,d0
    addi.l #RT_SIZEOF,d0
    cmp.l d2,d0
    bhi.b .refuse
    cmpi.w #RTC_MATCHWORD,0(a0,d1.l)
    bne.b .refuse
    cmp.l RT_MATCHTAG(a0,d1.l),d1
    bne.b .refuse
    movem.l (sp)+,d0-d3/a0-a2
    rts
.refuse
    move.l o_exec(a5),g_args(a5)
    movea.l a2,a0
    bra refuseargs
;a0 = EXEC's file, d0 = its bytes: hunkscan of it, its refusals naming it rather than the image.
execscan:
    move.l o_pos(a5),-(sp)
    move.l o_exec(a5),o_pos(a5)
    bsr hunkscan
    move.l (sp)+,o_pos(a5)
    rts
;EXEC refused where the host's kick --exec patches exec 45.20 instead: a $1111 ROM at $F00000, which its cold start hands the machine to, or the image or the block in the $C00000 memory it sizes by writing there.
;In fast RAM it is clear of chip's /OVL too; e_kind = the fast RAM it goes in, FAST32 where there is any.
execroom:
    movem.l d0-d1/a0-a1,-(sp)
    tst.l o_exec(a5)
    beq .done
    tst.l o_save(a5)
    bne .done
    cmpi.w #$1111,EXTROMBASE
    bne.b .noext
    move.l k_dest(a5),d0
    cmpi.l #EXTROMBASE,d0
    bhi.b .ext
    add.l k_total(a5),d0
    cmpi.l #EXTROMBASE,d0
    bhi.b .noext
.ext
    lea.l execextrommsg(pc),a0
    bra refuse0
.noext
    move.l k_dest(a5),d0
    bsr insized
    beq.b .sized
    move.l k_block(a5),d0
    bsr insized
    bne.b .unsized
.sized
    lea.l g_args(a5),a1
    move.l k_dest(a5),(a1)+
    move.l k_block(a5),(a1)+
    lea.l execsizedmsg(pc),a0
    bra refuseargs
.unsized
    moveq.l #2,d0
    lea.l g_heads(a5),a0
    move.w g_nheads(a5),d1
    bra.b .headin
.head
    tst.l HD_NODE(a0)
    beq.b .nexthead
    cmp.b HD_TYPE(a0),d0
    bls.b .nexthead
    move.b HD_TYPE(a0),d0
.nexthead
    lea.l HD_SIZE(a0),a0
.headin
    dbra d1,.head
    cmpi.w #2,d0
    blo.b .fast
    lea.l execnofastmsg(pc),a0
    bra refuse0
.fast
    move.w d0,e_kind(a5)
.done
    movem.l (sp)+,d0-d1/a0-a1
    rts
;EXEC's exec 45.20 at the top of the fast RAM's highest free run that holds it, as allocmodule places a module, laid out and relocated there.
;Its range table then names the image where it named the physical ROM and ends there, and its header's version.revision is 45.57.
execplace:
    movem.l d0-d2/a0-a2,-(sp)
    tst.l o_exec(a5)
    beq .done
    move.l e_size(a5),d0
    moveq.l #0,d1
    move.w e_kind(a5),d1
    bsr allocmodule
    move.l d0,k_exec(a5)
    move.l e_file(a5),k_src+SR_MEM(a5)
    move.l e_filesize(a5),k_src+SR_SIZE(a5)
    move.l o_pos(a5),-(sp)
    move.l o_exec(a5),o_pos(a5)
    movea.l d0,a0
    move.l e_size(a5),d1
    bsr hunkflatten
    move.l (sp)+,o_pos(a5)
    movea.l k_exec(a5),a0
    movea.l a0,a1
    adda.l e_table(a5),a1
    move.l k_dest(a5),d0
    move.l d0,8(a1)
    add.l k_total(a5),d0
    move.l d0,12(a1)
    moveq.l #-1,d0
    move.l d0,16(a1)
    move.l d0,20(a1)
    move.l #EXECSOFTVER,12(a0)
    moveq.l #0,d0
    move.w e_kind(a5),d0
    lea.l memtypenames(pc),a0
    bsr pickname
    movea.l a0,a2
    lea.l g_args(a5),a1
    move.l k_exec(a5),d0
    move.l d0,(a1)+
    add.l e_size(a5),d0
    move.l d0,(a1)+
    move.l a2,(a1)+
    move.l k_dest(a5),d0
    move.l d0,(a1)+
    add.l k_total(a5),d0
    move.l d0,(a1)+
    lea.l execplacedmsg(pc),a0
    bsr printargs
    lea.l execsoftvermsg(pc),a0
    bsr puts
    tst.w o_oneshot(a5)
    bne.b .done
    lea.l execselfmsg(pc),a2
    move.l k_exec(a5),d0
    lea.l k_cds(a5),a0
    move.w k_reach(a5),d1
    bra.b .cdin
.cd
    movea.l (a0)+,a1
    move.l cd_BoardAddr(a1),d2
    cmp.l d2,d0
    blo.b .cdin
    add.l cd_BoardSize(a1),d2
    cmp.l d2,d0
    bhs.b .cdin
    lea.l execboardmsg(pc),a2
    bra.b .said
.cdin
    dbra d1,.cd
.said
    movea.l a2,a0
    bsr puts
.done
    movem.l (sp)+,d0-d2/a0-a2
    rts
;EXEC's alert.hook after the rest in KickTagPtr's array: it lies past the range table's own range, where only KickTagPtr hands it over.
exectag:
    movem.l d0/a0-a1,-(sp)
    move.l k_exec(a5),d0
    beq.b .done
    move.l k_block(a5),m_block(a5)
    add.l e_hook(a5),d0
    bsr addkicktag
    lea.l g_args(a5),a1
    move.l k_exec(a5),(a1)+
    move.l d0,(a1)+
    lea.l exectagmsg(pc),a0
    bsr printargs
.done
    movem.l (sp)+,d0/a0-a1
    rts
;The bytes of the physical ROM's header the stub checks at every reset, as kick --exec without an image checks them.
ROMCHECKED equ 16
;KICK EXEC without an image: what goes with an image refused, as kick --exec without one refuses it.
romoptions:
    move.l o_table(a5),d0
    or.l o_ext(a5),d0
    or.l o_exttable(a5),d0
    or.l o_save(a5),d0
    or.l o_memtype(a5),d0
    or.w o_npatch(a5),d0
    or.w o_destgiven(a5),d0
    or.w o_inplace(a5),d0
    or.w o_nofix(a5),d0
    tst.l d0
    beq.b .alone
    lea.l romoptionsmsg(pc),a0
    bra refuse0
.alone
    rts
;KICK EXEC without an image, cli/softkick.py's runkickrom: exec 45.20 over the physical ROM's own modules where they lie, a 512K kickstart 40 in the socket, whose header's first 16 bytes the stub checks.
kickexec:
    movem.l d0-d1/a0-a1,-(sp)
    bsr execload
    bsr socketrom
    move.l 12(a0),d1
    moveq.l #0,d0
    move.w 32+12(a0),d0
    cmpi.l #$11144EF9,32(a0)
    bne.b .other
    cmpi.l #$80000,d1
    bne.b .other
    cmpi.w #40,d0
    beq.b .forty
.other
    lea.l g_args(a5),a1
    move.l d0,(a1)+
    moveq.l #10,d0
    lsr.l d0,d1
    move.l d1,(a1)+
    lea.l romexecmsg(pc),a0
    bra refuseargs
.forty
    lea.l g_args(a5),a1
    move.l d0,(a1)+
    move.w 32+14(a0),d0
    move.l d0,(a1)+
    lea.l romownmsg(pc),a0
    bsr printargs
    move.l #$F80000,d0
    move.l d0,k_dest(a5)
    move.l d0,k_base(a5)
    move.l #$80000,d0
    move.l d0,k_size(a5)
    move.l d0,k_total(a5)
    moveq.l #ROMCHECKED,d0
    move.l d0,k_checked(a5)
    moveq.l #40,d0
    move.l d0,k_version(a5)
    bsr snapcds
    bsr stubwalk
    move.l o_block(a5),d0
    tst.w o_blockgiven(a5)
    bne.b .blocked
    move.l #$F80000,d0
    moveq.l #3,d1
    bsr chooseblock
.blocked
    move.l d0,k_block(a5)
    move.l #KICKBLOCK_SIZE,d1
    bsr sizerword
    beq.b .whole
    lea.l g_args(a5),a1
    move.l k_block(a5),(a1)+
    move.l d0,(a1)+
    pea.l sizedwhy(pc)
    move.l (sp)+,(a1)+
    lea.l sizedblockmsg(pc),a0
    bra refuseargs
.whole
    move.l k_block(a5),g_args(a5)
    lea.l romblockmsg(pc),a0
    bsr printargs
    bsr execroom
    move.l k_block(a5),d0
    move.l #KICKBLOCK_SIZE,d1
    lea.l blockwhat(pc),a0
    bsr reserve
    movem.l (sp)+,d0-d1/a0-a1
    rts
;FASTROM, softkick.py's fastrom: KICK of the socket ROM's own image, mapped over itself so its code runs from RAM.
runfastrom:
    move.w #1,g_fastrom(a5)
    lea.l fastromname(pc),a0
    move.l a0,o_pos(a5)
    bra runkick
;a2 = k_src made the socket ROM as it lies, read where a file would be; refused where its addresses show another image, as under a kick the MMU maps.
fastsource:
    movem.l d0-d1/a0-a1,-(sp)
    bsr socketrom
    lea.l 32(a0),a0
    move.l #$1000000,d0
    sub.l 12-32(a0),d0
    movea.l d0,a1
    moveq.l #32/4-1,d1
.same
    cmpm.l (a0)+,(a1)+
    bne.b .other
    dbra d1,.same
    clr.l SR_HANDLE(a2)
    move.l d0,SR_MEM(a2)
    clr.l SR_OFF(a2)
    move.l #$1000000,d1
    sub.l d0,d1
    move.l d1,SR_SIZE(a2)
    move.l o_pos(a5),SR_PATH(a2)
    bsr.b fastext
    movem.l (sp)+,d0-d1/a0-a1
    rts
.other
    lea.l fastrommappedmsg(pc),a0
    bra refuse0
;g_fastext set where a 512K socket ROM's exec found modules at $E00000, in a 1 MB ROM's extended half: only then is that address known to answer, and to hold this ROM's half and not a mirror.
fastext:
    movem.l d0/a0,-(sp)
    clr.w g_fastext(a5)
    cmpi.l #$F80000,SR_MEM(a2)
    bne.b .done
    movea.l ResModules(a6),a0
.next
    move.l (a0)+,d0
    beq.b .done
    bpl.b .tag
    bclr.l #31,d0
    movea.l d0,a0
    bra.b .next
.tag
    cmpi.l #EXTBASE,d0
    blo.b .next
    cmpi.l #EXTBASE+$80000,d0
    bhs.b .next
    move.w #1,g_fastext(a5)
.done
    movem.l (sp)+,d0/a0
    rts
;FASTROM and KICK MMUMAP map or do nothing: refused once the mode says otherwise, before a table or a place is looked for, which would refuse them for the wrong reason.
;Any other kick goes on with a0 and d0 as they were: the image keymapsites searches.
maponly:
    cmpi.w #KMODE_MAP,k_mode(a5)
    beq.b .any
    tst.w g_fastrom(a5)
    bne.b .fastrom
    tst.w o_mmumap(a5)
    beq.b .any
    lea.l maponlymsg(pc),a0
    bra.b .refuse
.fastrom
    lea.l fastrommodemsg(pc),a0
.refuse
    move.l k_why(a5),g_args(a5)
    bra refuseargs
.any
    rts
;d0 = where this kick's kickstart ROM runs: its own address under a map, else where it is relocated to.
runsat:
    move.l k_base(a5),d0
    cmpi.w #KMODE_MAP,k_mode(a5)
    beq.b .at
    move.l k_dest(a5),d0
    add.l k_xsize(a5),d0
.at
    rts
;a2 = a ROM's source, k_size its size; g_head and g_tail = its first and last 32 bytes in the Amiga's byte order, checked as a kickstart's header, and k_sum its stored checksum, refused where it is one of emulatorbuilds.
romhead:
    movem.l d1-d2/a0,-(sp)
    moveq.l #0,d1
    lea.l g_head(a5),a0
    moveq.l #32,d2
    bsr fetch
    move.l k_size(a5),d1
    sub.l d2,d1
    lea.l g_tail(a5),a0
    bsr fetch
    bsr byteorder
    bsr validate
    move.l g_tail+32-SUMOFFSET(a5),k_sum(a5)
    lea.l emulatorbuilds(pc),a0
.build
    move.l (a0)+,d1
    beq.b .ours
    cmp.l k_sum(a5),d1
    bne.b .build
    lea.l g_args(a5),a1
    move.l SR_PATH(a2),(a1)+
    lea.l emulatormsg(pc),a0
    bra refuseargs
.ours
    movem.l (sp)+,d1-d2/a0
    rts
;kickimage.py's EMULATORBUILDS as layoutcheck holds it, and a zero: the stored checksums of Cloanto's emulator builds, which a real CPU cannot start.
emulatorbuilds:
    dc.l $C197DAC4,$44C3115E,0
;d0 = TABLE's path or 0, a1 = the table to fill, a2 = the ROM's source, k_sum its stored checksum; the table loaded, or looked up by that checksum.
findtable:
    movem.l d0/a0,-(sp)
    tst.l d0
    beq.b .look
    movea.l d0,a0
    bsr loadtable
    bra.b .done
.look
    move.l k_sum(a5),d0
    movea.l SR_PATH(a2),a0
    bsr looktable
.done
    movem.l (sp)+,d0/a0
    rts
;a0 = a ROM as read, d0 = its size, d1 = its stored checksum, a2 = its source; refuses unless it sums to -1, so whole and unpatched.
intact:
    movem.l d0/a1,-(sp)
    bsr romsum
    cmpi.l #-1,d0
    bne.b .damaged
    movem.l (sp)+,d0/a1
    rts
.damaged
    lea.l g_args(a5),a1
    move.l SR_PATH(a2),(a1)+
    move.l d1,(a1)+
    lea.l damagedmsg(pc),a0
    bra refuseargs
;The MEMF_KICK hunks' RomTags after our residents in KickTagPtr's array, which is how the image gets them with no AROSBootstrap.
writekicktags:
    movem.l d0-d1/a0-a1,-(sp)
    move.w g_nkicktags(a5),d0
    beq.b .done
    movea.l k_block(a5),a0
    lea.l KICKBLOCK_TAGS(a0),a0
.end
    tst.l (a0)+
    bne.b .end
    subq.l #4,a0
    lea.l g_kicktags(a5),a1
    bra.b .in
.tag
    move.l (a1)+,(a0)+
.in
    dbra d0,.tag
    clr.l (a0)
    moveq.l #0,d0
    move.w g_nkicktags(a5),d0
    move.l d0,g_args(a5)
    lea.l kicktagsmsg(pc),a0
    bsr printargs
.done
    movem.l (sp)+,d0-d1/a0-a1
    rts
;Everything after the image is in place: the board table, the check, KickMemPtr, the resident and the stub, then what was armed.
armkick:
    movem.l d0-d7/a0-a2,-(sp)
    bsr saveboards
    moveq.l #CHECK_CRC32,d0
    tst.w o_crc32(a5)
    bne.b .method
    moveq.l #CHECK_FLETCHER,d0
    tst.w o_fletcher(a5)
    bne.b .method
    bsr checkmethod
.method
    move.w d0,k_method(a5)
    movea.l k_block(a5),a1
    lea.l KICKBLOCK_TABLES(a1),a1
    tst.w d0
    beq.b .summed
    movea.l a1,a0
    bsr crctables
.summed
    movea.l k_dest(a5),a0
;Without an image, the physical ROM as the snapshot read it, translation off on a 68030, as the stub reads it at the reset.
    tst.l o_pos(a5)
    bne.b .read
    move.l a1,-(sp)
    bsr socketrom
    movea.l (sp)+,a1
    lea.l 32(a0),a0
.read
    move.l k_checked(a5),d0
    move.w k_method(a5),d1
    bsr check
    move.l d0,k_checka(a5)
    move.l d1,k_checkb(a5)
    move.l k_exec(a5),d0
    beq.b .noexec
    movea.l d0,a0
    move.l e_size(a5),d0
    move.w k_method(a5),d1
    bsr check
    move.l d0,k_execcheck(a5)
    move.l d1,k_execcheck+4(a5)
.noexec
    move.l o_retries(a5),d3
    tst.w o_retriesgiven(a5)
    bne.b .retries
;EXEC's exec is in fast RAM, which may not have woken up when ColdCapture runs.
    moveq.l #RETRIES,d3
    tst.l k_exec(a5)
    bne.b .retries
    moveq.l #0,d3
    tst.w o_inplace(a5)
    bne.b .retries
    move.l k_dest(a5),d0
    bsr earlyram
    bne.b .retries
    moveq.l #RETRIES,d3
.retries
    move.l d3,k_retries(a5)
    bsr kickregions
    bsr writememlists
    bsr installcool
    bsr installresident
;The physical ROM's own modules take its own cold-boot flag as they always do.
    tst.l o_pos(a5)
    beq.b .nogary
    bsr installgary
.nogary
    bsr writekicktags
    bsr exectag
    move.l #RAWIOSERPER,d0
    tst.w o_serpergiven(a5)
    beq.b .serper
    move.l o_serper(a5),d0
.serper
    moveq.l #ESCAPEFRAMES,d1
    tst.w o_framesgiven(a5)
    beq.b .frames
    move.l o_frames(a5),d1
.frames
    move.l #ESCAPECHAR,d2
    tst.w o_escapegiven(a5)
    beq.b .escape
    move.l o_escape(a5),d2
.escape
    moveq.l #RETRYFRAMES,d4
    tst.w o_retryframesgiven(a5)
    beq.b .retryframes
    move.l o_retryframes(a5),d4
.retryframes
    moveq.l #0,d5
    movem.l d0-d2,-(sp)
    bsr armstub
    movem.l (sp)+,d0-d2
    lea.l k_regions(a5),a2
    move.w k_nregions(a5),d3
    bra.b .regionin
.region
    lea.l g_args(a5),a1
    move.l (a2)+,d6
    move.l d6,(a1)+
    add.l (a2)+,d6
    move.l d6,(a1)+
    lea.l regionmsg(pc),a0
    movem.l d0-d2,-(sp)
    bsr printargs
    movem.l (sp)+,d0-d2
.regionin
    dbra d3,.region
    lea.l g_args(a5),a1
    move.l k_block(a5),(a1)+
    move.l d2,(a1)+
    move.l d1,(a1)+
    move.l d0,(a1)+
    move.w k_method(a5),d0
    bsr checkname
    lea.l g_args+16(a5),a1
    move.l a0,(a1)+
    move.l k_checka(a5),(a1)+
    move.l k_checkb(a5),(a1)+
    move.l k_retries(a5),(a1)+
    move.l d4,(a1)+
    lea.l armedkickmsg(pc),a0
    tst.l o_pos(a5)
    bne.b .armedsay
    lea.l armedromexecmsg(pc),a0
.armedsay
    bsr printargs
    tst.l k_exec(a5)
    beq.b .nothen
    lea.l g_args(a5),a1
    move.l k_execcheck(a5),(a1)+
    move.l k_execcheck+4(a5),(a1)+
    lea.l execthenmsg(pc),a0
    bsr printargs
.nothen
    lea.l persistentmsg(pc),a0
    tst.l o_pos(a5)
    bne.b .persist
    lea.l persistentromexecmsg(pc),a0
.persist
    tst.w o_oneshot(a5)
    beq.b .shot
    lea.l oneshotmsg(pc),a0
.shot
    bsr puts
    tst.l k_exec(a5)
    beq.b .update
    lea.l execwarnmsg(pc),a0
    bsr puts
    bra.b .warned
.update
    bsr updatewarning
.warned
    lea.l g_args(a5),a1
    tst.l o_pos(a5)
    bne.b .next
    move.l k_exec(a5),(a1)+
    move.l d2,(a1)+
    lea.l nextromexecmsg(pc),a0
    bra.b .said
.next
    move.l o_pos(a5),(a1)+
    move.l k_dest(a5),(a1)+
    move.l d2,(a1)+
    lea.l nextresetmsg(pc),a0
.said
    bsr printargs
    movem.l (sp)+,d0-d7/a0-a2
    rts
;What the image is, where it goes, and what relocation and the patches did.
kickreport:
    movem.l d0-d1/a0-a1,-(sp)
    tst.w k_ishunk(a5)
    beq.b .rom
    lea.l g_args(a5),a1
    move.l o_pos(a5),(a1)+
    moveq.l #0,d0
    move.w g_nhunks(a5),d0
    move.l d0,(a1)+
    move.l k_flat(a5),(a1)+
    move.l g_nrelocs(a5),(a1)+
    move.l k_total(a5),d0
    moveq.l #10,d1
    lsr.l d1,d0
    move.l d0,(a1)+
    lea.l hunkimagemsg(pc),a0
    bsr printargs
    bra.b .placed
.rom
    tst.l k_xsize(a5)
    beq.b .kick
    lea.l g_args(a5),a1
    move.l x_src+SR_PATH(a5),(a1)+
    move.l x_sum(a5),(a1)+
    move.l g_exttable+TB_NAME(a5),d0
    bsr .tablename
    lea.l extimagemsg(pc),a0
    bsr printargs
.kick
    lea.l g_args(a5),a1
    move.l o_pos(a5),(a1)+
    move.l k_size(a5),d0
    moveq.l #10,d1
    lsr.l d1,d0
    move.l d0,(a1)+
    move.l k_version(a5),(a1)+
    move.l k_release(a5),d0
    andi.l #$FFFF,d0
    move.l d0,(a1)+
    move.l k_base(a5),(a1)+
    move.l k_sum(a5),(a1)+
    move.l g_table+TB_NAME(a5),d0
    bsr .tablename
    lea.l asisname(pc),a0
    tst.w k_order(a5)
    beq.b .order
    lea.l swappedname(pc),a0
.order
    move.l a0,(a1)+
    lea.l imagemsg(pc),a0
    bsr printargs
.placed
    lea.l g_args(a5),a1
    move.l k_dest(a5),(a1)+
    move.l k_block(a5),(a1)+
    moveq.l #0,d0
    move.w g_nreset(a5),d0
    move.l d0,(a1)+
    move.w g_nkeymap(a5),d0
    bpl.b .wack
    moveq.l #0,d0
.wack
    move.l d0,(a1)+
    moveq.l #0,d0
    move.w g_ngate(a5),d0
    move.l d0,(a1)+
    move.w g_nmask(a5),d0
    move.l d0,(a1)+
    move.w g_nwackmask(a5),d0
    move.l d0,(a1)+
    move.w g_nromfix(a5),d0
    move.l d0,(a1)+
    move.w g_nextrom(a5),d0
    move.l d0,(a1)+
    move.w g_novl(a5),d0
    move.l d0,(a1)+
    move.w g_nc0(a5),d0
    move.l d0,(a1)+
    move.w g_nfilewrites(a5),d0
    move.l d0,(a1)+
    lea.l relocatedmsg(pc),a0
    bsr printargs
    bsr earlyreport
    movem.l (sp)+,d0-d1/a0-a1
    rts
;d0 = a table's name into (a1)+, or what stands for it where the image is mapped and takes none.
.tablename
    tst.l d0
    bne.b .named
    lea.l notablename(pc),a0
    move.l a0,d0
.named
    move.l d0,(a1)+
    rts
;d0 = MEMTYPE as its index in MEMTYPES' order, or -1 when not given.
memtypeoption:
    movem.l d1-d2/a0-a2,-(sp)
    moveq.l #-1,d0
    move.l o_memtype(a5),d1
    beq.b .done
    movea.l d1,a2
    moveq.l #0,d2
.name
    move.l d2,d0
    lea.l memtypenames(pc),a0
    bsr pickname
    movea.l a2,a1
    bsr sameword
    beq.b .found
    addq.l #1,d2
    cmpi.l #4,d2
    blo.b .name
    move.l a2,g_args(a5)
    lea.l badmemtypemsg(pc),a0
    bra refuseargs
.found
    move.l d2,d0
.done
    movem.l (sp)+,d1-d2/a0-a2
    rts
;k_order = the byte order g_head and g_tail are in, as romutils.readrom finds it: a kickstart's first word and its last fourteen bytes, the autovectors, tell; both copies are put back in the Amiga's order.
byteorder:
    movem.l d0-d2/a0-a1,-(sp)
    clr.w k_order(a5)
    moveq.l #0,d2
.order
    lea.l g_head(a5),a0
    lea.l g_scratch(a5),a1
    moveq.l #64/4-1,d0
.copy
    move.l (a0)+,(a1)+
    dbra d0,.copy
    lea.l g_scratch(a5),a0
    moveq.l #64,d0
    move.w d2,d1
    bsr undo
    move.w g_scratch(a5),d0
    cmpi.w #$1111,d0
    beq.b .start
    cmpi.w #$1114,d0
    bne.b .next
.start
    lea.l g_scratch+64-14(a5),a0
    lea.l autovectors(pc),a1
    moveq.l #14-1,d0
.vector
    cmpm.b (a0)+,(a1)+
    dbne d0,.vector
    bne.b .next
    move.w d2,k_order(a5)
    lea.l g_scratch(a5),a0
    lea.l g_head(a5),a1
    moveq.l #64/4-1,d0
.back
    move.l (a0)+,(a1)+
    dbra d0,.back
    bra.b .done
.next
    addq.w #1,d2
    cmpi.w #3,d2
    blo.b .order
.done
    movem.l (sp)+,d0-d2/a0-a1
    rts
;a0 = data, d0 = bytes; k_order's swap undone in place.
undoorder:
    move.w k_order(a5),d1
;a0 = data, d0 = bytes, a multiple of 4, d1 = 0 as is, 1 byte-swapped, 2 word-swapped; undone in place, each swap being its own inverse.
undo:
    movem.l d0-d1/a0,-(sp)
    lsr.l #2,d0
    tst.w d1
    beq.b .done
    cmpi.w #1,d1
    bne.b .words
    bra.b .swabin
.swab
    move.l (a0),d1
    ror.w #8,d1
    swap d1
    ror.w #8,d1
    swap d1
    move.l d1,(a0)+
.swabin
    subq.l #1,d0
    bpl.b .swab
    bra.b .done
.words
    bra.b .wordsin
.word
    move.l (a0),d1
    swap d1
    move.l d1,(a0)+
.wordsin
    subq.l #1,d0
    bpl.b .word
.done
    movem.l (sp)+,d0-d1/a0
    rts
;Z when this kick records no identity: FASTROM's image is the ROM it runs from, EXEC's exec lies outside the image, and SAVE arms nothing.
wantsums:
    tst.w g_fastrom(a5)
    bne.b .none
    tst.l o_exec(a5)
    bne.b .none
    tst.l o_save(a5)
    bne.b .none
    andi.b #$fb,ccr
    rts
.none
    ori.b #4,ccr
    rts
;Before a slot is reserved, which a machine running a kick may have none of: the running kick's image, patch files and NOFIX would only reset into what runs, and a Startup-Sequence running the line at every boot would never get past it.
samekick:
    movem.l d0-d4/a0-a3,-(sp)
    bsr.b wantsums
    beq .done
    tst.w o_force(a5)
    bne .done
    bsr findstub
    beq .done
    movea.l a0,a3
    bsr kickblock
    bne.b .running
;findstub's last answer is ColdCapture's stub, which names a kick armed and not booted yet, so the image it names has to be the one running.
    bsr runningkick
    move.l COLDKICK_OFF_BASE(a3),d1
    andi.l #KICKMASK,d1
    cmp.l d1,d0
    blo .done
    move.l COLDKICK_OFF_BASE(a3),d1
    add.l COLDKICK_OFF_SIZE(a3),d1
    cmp.l d1,d0
    bhs .done
.running
    move.l COLDKICK_OFF_IDENTITY(a3),d4
    beq .done
    move.l #KICKIDENTITY_STRETCH,d0
    moveq.l #0,d1
    bsr tempalloc
    movea.l d0,a1
    moveq.l #0,d3
    move.l k_xsize(a5),d0
    beq.b .kick
    lea.l x_src(a5),a2
    move.w x_order(a5),d1
    bsr.b streamsums
.kick
    lea.l k_src(a5),a2
    move.l k_size(a5),d0
    move.w k_order(a5),d1
    bsr.b streamsums
    bsr tempfree
    move.l d3,d1
    bsr sumtail
    move.l d1,k_identity(a5)
    move.w #1,k_identified(a5)
    cmp.l d1,d4
    bne.b .done
    lea.l samekickmsg(pc),a0
    bsr puts
    move.w #1,g_idle(a5)
;Nothing was armed, so what the run reserved goes back as a refusal's does.
    movea.l g_failsp(a5),sp
    st.b g_failed(a5)
    moveq.l #0,d0
    bra exit
.done
    movem.l (sp)+,d0-d4/a0-a3
    rts
;a2 = a source, d0 = its bytes, d1 = its order, a1 = an KICKIDENTITY_STRETCH buffer, d3 = the identity's CRC so far; d3 = it after the source's stretches, each in the Amiga's byte order.
streamsums:
    movem.l d0-d2/d4-d6/a0,-(sp)
    move.l d0,d4
    move.w d1,d5
    moveq.l #0,d6
.stretch
    movea.l a1,a0
    move.l d6,d1
    move.l #KICKIDENTITY_STRETCH,d2
    bsr fetch
    move.l #KICKIDENTITY_STRETCH,d0
    move.w d5,d1
    bsr undo
    move.l d3,d1
    bsr.b stretchsums
    move.l d1,d3
    addi.l #KICKIDENTITY_STRETCH,d6
    subi.l #KICKIDENTITY_STRETCH,d4
    bhi.b .stretch
    movem.l (sp)+,d0-d2/d4-d6/a0
    rts
;a0 = data in the Amiga's byte order, d0 = bytes in whole KICKIDENTITY_STRETCHes, d1 = the identity's CRC so far; d1 = it after each stretch's Fletcher-64W a and b, a third of what a CRC-32 of the stretch costs a 68000.
stretchsums:
    movem.l d0/d2-d3/a0-a2,-(sp)
    movea.l a0,a2
    move.l d0,d3
    move.l d1,d2
    bsr crcbuffer
    movea.l a0,a1
.stretch
    movea.l a2,a0
    move.l #KICKIDENTITY_STRETCH,d0
    bsr fletcher64w
    movea.l a0,a2
    movem.l d0-d1,-(sp)
    movea.l sp,a0
    moveq.l #8,d0
    move.l d2,d1
    bsr crc32sliced_cpu
    move.l d0,d2
    addq.l #8,sp
    subi.l #KICKIDENTITY_STRETCH,d3
    bhi.b .stretch
    move.l d2,d1
    movem.l (sp)+,d0/d2-d3/a0-a2
    rts
;d1 = the identity's CRC so far; d1 = the identity, after every PATCH file's bytes and a longword holding 1 for NOFIX.
sumtail:
    movem.l d0/d2/a0-a2,-(sp)
    bsr crcbuffer
    movea.l a0,a1
    lea.l g_patches(a5),a2
    move.w g_npatches(a5),d2
    bra.b .filein
.file
    movea.l (a2)+,a0
    move.l (a2)+,d0
    bsr crc32sliced_cpu
    move.l d0,d1
.filein
    dbra d2,.file
    moveq.l #0,d0
    tst.w o_nofix(a5)
    beq.b .fixed
    moveq.l #1,d0
.fixed
    move.l d0,-(sp)
    movea.l sp,a0
    moveq.l #4,d0
    bsr crc32sliced_cpu
    addq.l #4,sp
    move.l d0,d1
    movem.l (sp)+,d0/d2/a0-a2
    rts
;The identity armkick records, taken from the image as read wherever samekick did not stream it already.
readsums:
    bsr wantsums
    beq.b .done
    tst.w k_identified(a5)
    bne.b .done
    movem.l d0-d1/a0,-(sp)
    movea.l k_buf(a5),a0
    move.l k_total(a5),d0
    moveq.l #0,d1
    bsr stretchsums
    bsr.b sumtail
    move.l d1,k_identity(a5)
    movem.l (sp)+,d0-d1/a0
.done
    rts
samekickmsg:
    dc.b "The running kick holds this image already, with the same PATCH files and NOFIX, so nothing was armed and there is no reset: FORCE kicks it again.",10,0
    even
;Checks the header g_head and g_tail hold, as kickimage.validate does without the whole sum; k_base, k_size and k_entry from it. AROS's flat ROM is refused, for its hunk ROM.
validate:
    movem.l d0-d2/a0-a1,-(sp)
    lea.l g_head(a5),a0
    move.w (a0),d0
    move.l #$FC0000,d1
    move.l #$40000,d2
    cmpi.w #$1111,d0
    beq.b .layout
    move.l #$F80000,d1
    move.l #$80000,d2
    cmpi.w #$1114,d0
    beq.b .layout
    andi.l #$FFFF,d0
    move.l d0,g_args(a5)
    lea.l notkickmsg2(pc),a0
    bra refuseargs
.layout
    move.l d1,k_base(a5)
    cmp.l k_size(a5),d2
    beq.b .size
    lea.l g_args(a5),a1
    lsr.l #8,d2
    lsr.l #2,d2
    move.l d2,(a1)+
    move.l k_size(a5),d0
    lsr.l #8,d0
    lsr.l #2,d0
    move.l d0,(a1)+
    lea.l headersizemsg(pc),a0
    bra refuseargs
.size
    cmpi.l #'AROS',$18(a0)
    bne.b .commodore
    move.l SR_PATH(a2),g_args(a5)
    lea.l arosflatmsg(pc),a0
    bra refuseargs
.commodore
    cmpi.w #$4EF9,2(a0)
    beq.b .jmp
    moveq.l #0,d0
    move.w 2(a0),d0
    move.l d0,g_args(a5)
    lea.l nojmpmsg(pc),a0
    bra refuseargs
.jmp
    move.l g_tail+32-SIZEOFFSET(a5),d0
    cmp.l k_size(a5),d0
    beq.b .claimed
    lea.l g_args(a5),a1
    move.l d0,(a1)+
    move.l k_size(a5),(a1)+
    lea.l sizefieldmsg(pc),a0
    bra refuseargs
.claimed
    move.l 4(a0),d0
    move.l d0,k_entry(a5)
    sub.l k_base(a5),d0
    cmp.l k_size(a5),d0
    blo.b .entry
    lea.l g_args(a5),a1
    move.l k_entry(a5),(a1)+
    move.l k_size(a5),(a1)+
    move.l k_base(a5),(a1)+
    lea.l entrymsg(pc),a0
    bra refuseargs
.entry
    movem.l (sp)+,d0-d2/a0-a1
    rts
;k_version = the image's version, and k_release it with its revision in the low word: exec's own for the earliest images, which leave the kickstart's $FFFF.
imagerelease:
    move.l g_head+$C(a5),d0
    cmpi.w #$FFFF,g_head+$C(a5)
    bne.b .release
    move.l g_head+$10(a5),d0
.release
    move.l d0,k_release(a5)
    clr.w d0
    swap d0
    move.l d0,k_version(a5)
    rts
;a0 = the image's table; refuses unless it names the image: its checksum, and a .kick's KSHD address and length too.
matchtable:
    movem.l d0/a0-a1,-(sp)
    move.l TB_SUM(a0),d0
    cmp.l k_sum(a5),d0
    beq.b .summed
    lea.l g_args(a5),a1
    move.l TB_NAME(a0),(a1)+
    move.l d0,(a1)+
    move.l SR_PATH(a2),(a1)+
    move.l k_sum(a5),(a1)+
    lea.l wrongtablemsg(pc),a0
    bra refuseargs
.summed
    tst.w TB_KICK(a0)
    beq.b .matched
    move.l TB_ADDR(a0),d0
    cmp.l k_base(a5),d0
    bne.b .header
    move.l TB_LENGTH(a0),d0
    cmp.l k_size(a5),d0
    beq.b .matched
.header
    lea.l g_args(a5),a1
    move.l TB_NAME(a0),(a1)+
    move.l TB_ADDR(a0),(a1)+
    move.l TB_LENGTH(a0),(a1)+
    move.l k_base(a5),(a1)+
    move.l k_size(a5),(a1)+
    lea.l wrongheadermsg(pc),a0
    bra refuseargs
.matched
    movem.l (sp)+,d0/a0-a1
    rts
autovectors:
    dc.w $19,$1A,$1B,$1C,$1D,$1E,$1F
fastromname:
    dc.b "the socket ROM",0
fastextname:
    dc.b "the socket ROM's extended half",0
fastrommodemsg:
    dc.b "FASTROM maps the socket ROM's own image over itself, which this kick cannot, as %s.",10,0
maponlymsg:
    dc.b "MMUMAP: this kick would not map the image over the ROM, as %s.",10,0
fastrommappedmsg:
    dc.b "the socket ROM's addresses show another image, as under a kick the MMU maps: UNKICK and reset first.",10,0
    even
areamsg:
    dc.b "  MMU area at $%08lx: the routine, then mmu.library's own layout of tables (TC $82A08680), built from the area's map; the stub checks and enters it with the image",10,0
tablesmsg:
    dc.b "the map needs more tables than the MMU area holds.",10,0
kickmodulemsg:
    dc.b "  %s in the block, its RomTag at $%08lx",10,0
fastexecmsg:
    dc.b "FASTROM runs the socket ROM's own exec, so it takes no EXEC",10,0
exechunkmsg:
    dc.b "EXEC takes a 512K kickstart ROM image alone, and %s is a hunk ROM",10,0
execextmsg:
    dc.b "EXEC takes a 512K kickstart ROM image alone, and %s is kicked with an extended ROM",10,0
execversionmsg:
    dc.b "EXEC runs a 3.1 image on BoingBag 2's exec 45.20, and %s is kickstart %ld",10,0
notexechunkmsg:
    dc.b "%s is not a hunk executable, as exec 45.20 is",10,0
notexeccodemsg:
    dc.b "%s is not one code hunk, as exec 45.20 is",10,0
notexecheadmsg:
    dc.b "%s does not begin as exec 45.20 does, with the word $1114 and a jmp",10,0
notexectablemsg:
    dc.b "exec 45.20's range table, its own range and then the physical ROM's, is in %s %ld times, where it must be once to be rewritten",10,0
notexechookmsg:
    dc.b "%s's range table does not run from its own start to its alert.hook RomTag, as exec 45.20's does",10,0
execextrommsg:
    dc.b "a $1111 ROM answers at $F00000, as a CDTV's extended ROM does, and exec 45.20's cold start would hand the machine to it: EXEC does not patch exec 45.20, the host's softkick kick --exec does",10,0
execsizedmsg:
    dc.b "the image at $%08lx or the kick block at $%08lx lies in the $C00000 memory exec 45.20 sizes by writing to it: EXEC does not patch exec 45.20, so place both elsewhere, or use the host's softkick kick --exec, which does",10,0
execnofastmsg:
    dc.b "EXEC puts exec 45.20 in fast RAM, and this machine has none: the host's softkick kick --exec places it in chip or slow RAM too, patched for it",10,0
execplacedmsg:
    dc.b "  exec 45.20 at $%08lx..$%08lx in %s, which the stub enters in place of the kickstart's own exec; its range table names $%08lx..$%08lx where it named the physical ROM, and ends there instead of going on to $F00000..$F80000",10,0
execsoftvermsg:
    dc.b "    its header's version.revision set to 45.57, $002D0039 as BoingBag 2's SetPatch installs it: SoftVer 57, so Version says Kickstart 45.57",10,0
execboardmsg:
    dc.b "    exec 45.20 is on a board, which the stub gives its address at ColdCapture from the recorded table before checking it",10,0
execselfmsg:
    dc.b "    exec 45.20 is in memory the stub gives no address at ColdCapture, so the kick holds only if that memory answers by itself at the reset, as motherboard RAM and a TF534's RAM do; where it does not, its check fails and the ROM boots",10,0
exectagmsg:
    dc.b "  exec 45.20 at $%08lx, its alert.hook $%08lx a kick tag",10,0
execthenmsg:
    dc.b "  and then exec 45.20, which must come to $%08lx $%08lx before the stub enters it",10,0
execwarnmsg:
    dc.b "WARNING: if the kicked system's startup runs AmigaOS 3.9's SetPatch with its ROM update in DEVS:, give that SetPatch NOROMUPDATE before the reset, or it installs its own exec update over this kick, takes ColdCapture and reboots into the physical ROM's modules",10,0
mmumapmsg:
    dc.b "  MMU: the image mapped over the ROM, unrelocated",10,0
mmuprotectmsg:
    dc.b "  MMU: the image relocated, write protected where it lies (%s)",10,0
mmuplainmsg:
    dc.b "  MMU: not used, as %s",10,0
whynommu:
    dc.b "NOMMU asks",0
whyflash:
    dc.b "SAVE and INPLACE place an image for flash",0
whycpu:
    dc.b "this CPU has no MMU this kick drives",0
whyoff:
    dc.b "this 68030's MMU translates nothing: a page of a map of ours read its own memory, as on a 68EC030 or with the MMU disabled by a jumper",0
whyrelocate:
    dc.b "RELOCATE asks",0
whyexec:
    dc.b "EXEC enters exec 45.20 past the MMU's routine",0
whyentry:
    dc.b "the image's entry is not a reset followed by a lea to sp or a bra.w, which the MMU's handover takes over",0
whyloads:
    dc.b "the image loads the MMU's registers itself, so it is not mapped under its feet",0
whylow:
    dc.b "the image goes below 16 MB, where a RESET hides chip and unplaces Zorro II boards, so the MMU's tables cannot live there",0
whyaros:
    dc.b "AROS sets up the MMU its own way",0
lowrelocatemsg:
    dc.b "RELOCATE: the image would go at $%08lx, below 16 MB, where a RESET hides chip and unplaces Zorro II boards, so the MMU's tables cannot live there; NOMMU kicks it there unprotected.",10,0
noresetmsg:
    dc.b "the socket ROM has no reset just before the entry its header names, so the image's reboots would have nowhere to go once translation is off; NOMMU kicks it without the MMU.",10,0
    even
noimagemsg:
    dc.b "KICK needs the image's path, or EXEC without one to run the physical ROM's own modules on exec 45.20",10,0
needdestmsg:
    dc.b "SAVE and INPLACE need DEST, the address the flash answers at",10,0
saveinplacemsg:
    dc.b "SAVE and INPLACE do not go together",10,0
twochecksmsg:
    dc.b "CRC32 and FLETCHER do not go together",10,0
guardovermsg:
    dc.b "  ColdCapture holds our module guard at $%08lx: the kick takes it over, and the kicked image boots with its block's own modules, not the ones LOADMODULE registered against the running ROM",10,0
notoursvectormsg:
    dc.b "ColdCapture already points at $%08lx, which is not one of our stubs; refusing to overwrite it",10,0
notromsizemsg:
    dc.b "%s is %ld bytes, not a 256K, 512K or 1 MB kickstart image, nor a hunk ROM",10,0
wholeextmsg:
    dc.b "%s is a whole 1 MB ROM, extended ROM included, so it takes no EXT",10,0
exttablemsg:
    dc.b "EXTTABLE goes with an extended ROM, from EXT or a 1 MB image",10,0
alonemsg:
    dc.b "%s moves nothing that points into the extended ROM, so kicked with it the kickstart would still look for that ROM at $E00000: this table is for the kickstart ROM kicked alone",10,0
notpairmsg:
    dc.b "%s is a 256K kickstart ROM, and an extended ROM goes with a 512K one, as in every 1 MB ROM",10,0
notextsizemsg:
    dc.b "%s is %ld bytes, not a 512K extended ROM",10,0
hunktablemsg:
    dc.b "%s is a hunk ROM, which carries its own relocations, so it takes no TABLE, EXT, EXTTABLE or PATCH",10,0
hunkheadermsg:
    dc.b "%s's first hunk does not start with a kickstart header, $1111 or $1114 and a jmp, so the stub has nothing to enter it by",10,0
hunkbigmsg:
    dc.b "%s lays out to %ld bytes, more than any slot a kick can place",10,0
badmemtypemsg:
    dc.b "MEMTYPE takes CHIP, SLOW, FAST or FAST32, not %s",10,0
notkickmsg2:
    dc.b "not a kickstart image: it starts $%04lx, and every one starts $1111 or $1114",10,0
headersizemsg:
    dc.b "the header calls this a %ldK image but the file is %ldK",10,0
arosflatmsg:
    dc.b "%s holds AROS's flat ROM, which is not kicked: use aros.rom.gz from the same build, which carries its own relocations",10,0
nojmpmsg:
    dc.b "the header is not the 4EF9 jmp every kickstart starts with, but $%04lx",10,0
sizefieldmsg:
    dc.b "the image's own size field says $%lx, not $%lx",10,0
entrymsg:
    dc.b "entry $%08lx is outside the $%lx bytes at $%08lx, so this image was not built for that address",10,0
wrongtablemsg:
    dc.b "%s is for the image whose checksum is $%08lx, and %s's is $%08lx",10,0
wrongheadermsg:
    dc.b "%s names an image for $%08lx, $%lx bytes long, and this one is for $%08lx, $%lx bytes long",10,0
unalignedmsg2:
    dc.b "$%08lx is not $%lx aligned, and a kickstart's own address arithmetic assumes it is",10,0
sizeddestmsg:
    dc.b "DEST $%08lx holds $%08lx, %s",10,0
sizedblockmsg:
    dc.b "BLOCK $%08lx holds $%08lx, %s",10,0
unreacheddestmsg:
    dc.b "DEST $%08lx is on board $%04lx/$%02lx at $%08lx, which has no address when the kick stub looks for the image, its walk ending at board $%04lx/$%02lx",10,0
damagedmsg:
    dc.b "%s does not sum to -1 with its checksum $%08lx: the image is damaged or already patched",10,0
emulatormsg:
    dc.b "%s: Cloanto emulator ROM: Known broken on real hardware via illegal moveq emulator handles, deliberate to prevent rom burning (Cloanto FAQ).",10,0
keymapmsg:
    dc.b "the image carries ROM-Wack, but the end of its command keymap was found %ld times rather than once, so it cannot be patched and would jump on control characters once kicked",10,0
hunkimagemsg:
    dc.b "%s: a hunk ROM of %ld hunks, %ld bytes and %ld relocations, kicked in a %ldK slot",10,0
extimagemsg:
    dc.b "%s: the extended ROM, 512K for $00E00000, checksum $%08lx, table %s",10,0
imagemsg:
    dc.b "%s: %ldK, version %ld.%ld, for $%08lx, checksum $%08lx, table %s, %s",10,0
notablename:
    dc.b "none needed",0
asisname:
    dc.b "in the Amiga's byte order",0
swappedname:
    dc.b "put back in the Amiga's byte order",0
earlymsg:
    dc.b "  early memory: RTF_SINGLETASK RomTag at $%08lx, priority %ld, so the recorded boards are listed before exec moves ExecBase; checksum now $%08lx",10,0
earlynonemsg:
    dc.b "  early memory: no RomTag written, as %s; ExecBase stays where this image's own exec puts it without the boards",10,0
earlysave:
    dc.b "SAVE and INPLACE prepare an image for flash, before the block it would name exists",0
earlyaros:
    dc.b "AROS's exec was not examined for it",0
earlyext:
    dc.b "a 1 MB image or EXEC was not tested with it",0
earlynoaddmem:
    dc.b "NOADDMEM leaves the boards out altogether",0
earlyold:
    dc.b "a 1.x image has no RTF_SINGLETASK pass",0
earlysocket:
    dc.b "the socket ROM is kickstart %ld, which cannot reach an ExecBase on a board at the next reset",0
earlyzorro:
    dc.b "the stub places no Zorro II board",0
earlylayout:
    dc.b "its RTF_SINGLETASK Residents are not expansion.library at 110 and exec.library at 105",0
earlyroom:
    dc.b "it has no run of 28 bytes of $FF outside every Resident's span for the RomTag to go in",0
execname:
    dc.b "exec.library",0
relocatedmsg:
    dc.b "  relocated to $%08lx, kick block at $%08lx; patched: reset %ld, keymap %ld, ExecBase gate %ld, alert mask %ld, ROM-Wack mask %ld, ROM fixes %ld, extended ROM %ld, overlay %ld, sizer %ld, %ld write(s) from PATCH files",10,0
savedmsg:
    dc.b "  saved to %s for $%08lx, checksum $%08lx; nothing on the Amiga was changed",10,0
inplacemsg:
    dc.b "  not read in: $%08lx already holds exactly this image",10,0
notinplacemsg:
    dc.b "the image at $%08lx is not the one this kick would place there; burn the SAVE output there first. Nothing was changed",10,0
regionmsg:
    dc.b "  KickMemPtr reserves $%08lx..$%08lx, which the incoming exec AllocAbs's before any KickTag runs",10,0
armedkickmsg:
    dc.b "armed: ColdCapture $%08lx, escape $%02lx for %ld counts, two a frame, at serper %ld; every reset checks the image by %s, which must come to $%08lx $%08lx, %ld retries %ld counts apart",10,0
persistentmsg:
    dc.b "  PERSISTENT: every reset comes up on the image until UNKICK, an escape or a power-off",10,0
oneshotmsg:
    dc.b "  ONESHOT: the reset after that returns to the ROM",10,0
armedromexecmsg:
    dc.b "armed: ColdCapture $%08lx, escape $%02lx for %ld counts, two a frame, at serper %ld; every reset checks the physical ROM's header by %s, which must come to $%08lx $%08lx, %ld retries %ld counts apart",10,0
persistentromexecmsg:
    dc.b "  PERSISTENT: every reset comes up on exec 45.20 until UNKICK, an escape or a power-off",10,0
nextromexecmsg:
    dc.b "The next reset boots the physical ROM's own modules on exec 45.20 at $%08lx. Hold the left mouse button alone, tap ESC, or send $%02lx, during the window to boot the plain ROM instead.",10,0
romoptionsmsg:
    dc.b "TABLE, EXT, EXTTABLE, PATCH, DEST, MEMTYPE, SAVE, INPLACE and NOFIX go with an image, and EXEC without one runs the physical ROM's own modules",10,0
romexecmsg:
    dc.b "the physical ROM is kickstart %ld, %ldK, and exec 45.20 serves a 512K kickstart 40's modules",10,0
romownmsg:
    dc.b "  the physical ROM's own modules, kickstart %ld.%ld, at $00F80000",10,0
romblockmsg:
    dc.b "  kick block at $%08lx",10,0
nextresetmsg:
    dc.b "The next reset boots %s from $%08lx. Hold the left mouse button alone, tap ESC, or send $%02lx, during the window to boot the ROM instead.",10,0
kicktagsmsg:
    dc.b "  %ld RomTags of its MEMF_KICK hunks given to KickTagPtr, which is how the image gets them without AROSBootstrap",10,0
resettingmsg:
    dc.b "Resetting.",10,0
    even
