;The kick block, built as softkick.py's saveboards, installresident, installcool and arm build it, from the same stub images the host installs.
_LVOCopyMem equ -624
cd_Rom equ 16
er_Type equ 0
er_Product equ 1
er_Manufacturer equ 4
cd_BoardAddr equ 32
cd_BoardSize equ 36
;Records the autoconfig memory in the block's board table, which the incoming exec cannot rediscover since autoconfig answers once per power-on.
;From the MemHeaders, chip and slow left out as the ROM sizes them itself; a board's identity from expansion.library's ConfigDevs, every board in a merged header given an entry of its own, in configuration order.
saveboards:
    movem.l d0-d7/a0-a4,-(sp)
    bsr snapcds
    movea.l k_block(a5),a2
    lea.l KICKBLOCK_BOARDS+KICKBOARD_FIRST(a2),a2
    moveq.l #0,d7
    lea.l k_cds(a5),a3
    move.w k_ncds(a5),d6
    bra.b .cdin
.cd
    movea.l (a3)+,a4
    move.l cd_BoardAddr(a4),d5
    lea.l g_heads(a5),a0
    move.w g_nheads(a5),d4
    bra.b .insidein
.inside
    move.l HD_LOWER(a0),d0
    bsr earlyram
    bne.b .notinside
    move.l HD_LOWER(a0),d0
    subi.l #MEMHEADER_SIZE,d0
    cmp.l d0,d5
    blo.b .notinside
    cmp.l HD_UPPER(a0),d5
    bhs.b .notinside
    cmpi.w #KICKBOARD_ROOM,d7
    bhs .full
    move.l d5,KICKBOARD_BASE(a2)
    move.l cd_BoardSize(a4),KICKBOARD_SIZE(a2)
    bsr .identity
    addq.w #1,d7
    lea.l KICKBOARD_ENTRY(a2),a2
    bra.b .cdin
.notinside
    lea.l HD_SIZE(a0),a0
.insidein
    dbra d4,.inside
.cdin
    dbra d6,.cd
    lea.l g_heads(a5),a0
    move.w g_nheads(a5),d4
    bra .headin
.head
    move.l HD_LOWER(a0),d0
    bsr earlyram
    bne .nexthead
    lea.l g_args(a5),a1
    move.l HD_LOWER(a0),(a1)+
    move.l HD_UPPER(a0),(a1)+
    moveq.l #0,d0
    move.w HD_ATTRIBUTES(a0),d0
    move.l d0,(a1)+
    move.b HD_PRI(a0),d0
    ext.w d0
    ext.l d0
    move.l d0,(a1)+
    move.l a0,-(sp)
    lea.l recordedmsg(pc),a0
    bsr printargs
    movea.l (sp)+,a0
    move.l HD_LOWER(a0),d5
    subi.l #MEMHEADER_SIZE,d5
    lea.l k_cds(a5),a3
    move.w k_ncds(a5),d6
    bra.b .claimedin
.claimed
    movea.l (a3)+,a4
    move.l cd_BoardAddr(a4),d0
    cmp.l d5,d0
    blo.b .claimedin
    cmp.l HD_UPPER(a0),d0
    blo .nexthead
.claimedin
    dbra d6,.claimed
    suba.l a4,a4
    lea.l k_cds(a5),a3
    move.w k_ncds(a5),d6
    bra.b .ownerin
.owner
    movea.l (a3)+,a1
    move.l cd_BoardAddr(a1),d0
    cmp.l d0,d5
    blo.b .ownerin
    add.l cd_BoardSize(a1),d0
    cmp.l d0,d5
    bhs.b .ownerin
    movea.l a1,a4
    bra.b .owned
.ownerin
    dbra d6,.owner
.owned
    cmpi.w #KICKBOARD_ROOM,d7
    bhs.b .full
    move.l d5,KICKBOARD_BASE(a2)
;To the RAM's end, a 4K boundary, rather than mh_Upper, which a TF534's header 8 bytes in puts 8 bytes into an alias of the board's start.
    move.l HD_UPPER(a0),d0
    andi.w #$F000,d0
    sub.l d5,d0
    move.l d0,KICKBOARD_SIZE(a2)
    bsr .identity
    addq.w #1,d7
    lea.l KICKBOARD_ENTRY(a2),a2
.nexthead
    lea.l HD_SIZE(a0),a0
.headin
    dbra d4,.head
    movea.l k_block(a5),a2
    lea.l KICKBLOCK_BOARDS(a2),a2
    move.l #KICKBOARD_MAGIC,(a2)
    move.w d7,KICKBOARD_COUNT(a2)
    movem.l (sp)+,d0-d7/a0-a4
    rts
;The table ends where KickTagPtr's array begins, and one entry too many would be written over it.
.full
    moveq.l #KICKBOARD_ROOM,d0
    move.l d0,g_args(a5)
    lea.l boardsfullmsg(pc),a0
    bra refuseargs
;a2 = an entry, a0 = its MemHeader's copy, a4 = its ConfigDev or 0; fills in all but the range: attributes, priority, identity and the header's name. Keeps a3, the ConfigDev walk's.
.identity
    move.l a3,-(sp)
    move.w HD_ATTRIBUTES(a0),KICKBOARD_ATTRIBUTES(a2)
    move.b HD_PRI(a0),d0
    ext.w d0
    move.w d0,KICKBOARD_PRI(a2)
    clr.l KICKBOARD_MANUFACTURER(a2)
    move.l a4,d0
    beq.b .anonymous
    move.w cd_Rom+er_Manufacturer(a4),KICKBOARD_MANUFACTURER(a2)
    moveq.l #0,d0
    move.b cd_Rom+er_Product(a4),d0
    move.w d0,KICKBOARD_PRODUCT(a2)
.anonymous
    lea.l KICKBOARD_NAME(a2),a1
    moveq.l #KICKBOARD_ENTRY-KICKBOARD_NAME-1,d1
    move.l HD_NAME(a0),d0
    beq.b .pad
    movea.l d0,a3
.name
    move.b (a3)+,d0
    beq.b .pad
    move.b d0,(a1)+
    dbra d1,.name
    subq.l #1,a1
    moveq.l #0,d1
.pad
    clr.b (a1)+
    dbra d1,.pad
    movea.l (sp)+,a3
    rts
;k_cds and k_ncds = expansion.library's ConfigDevs, in the order they were configured.
snapcds:
    movem.l d0-d1/a0-a1/a3-a4,-(sp)
    clr.w k_ncds(a5)
    lea.l expansionname(pc),a1
    jsr _LVOOldOpenLibrary(a6)
    tst.l d0
    beq.b .nodevs
    movea.l d0,a4
    lea.l k_cds(a5),a3
    suba.l a0,a0
.dev
    cmpi.w #32,k_ncds(a5)
    bhs.b .devs
    moveq.l #-1,d0
    moveq.l #-1,d1
    exg.l a4,a6
    jsr _LVOFindConfigDev(a6)
    exg.l a4,a6
    tst.l d0
    beq.b .devs
    move.l d0,(a3)+
    addq.w #1,k_ncds(a5)
    movea.l d0,a0
    bra.b .dev
.devs
    movea.l a4,a1
    jsr _LVOCloseLibrary(a6)
.nodevs
    movem.l (sp)+,d0-d1/a0-a1/a3-a4
    rts
;a0 = a MemHeader's copy; Z clear when no Zorro II ConfigDev lies in it or holds it: memory the stub gives no address at ColdCapture, so the next exec finds it by itself. From snapcds' list.
;That is no board's, as an A3000's or A4000's motherboard RAM, or a board's that is not Zorro II, the only kind configboards takes for an image of 2.0 or later.
unplaced:
    movem.l d1-d3/a1-a2,-(sp)
    move.l HD_LOWER(a0),d2
    subi.l #MEMHEADER_SIZE,d2
    lea.l k_cds(a5),a1
    move.w k_ncds(a5),d3
    bra.b .cdin
.cd
    movea.l (a1)+,a2
    moveq.l #$ffffffc0,d0
    and.b cd_Rom+er_Type(a2),d0
    cmpi.b #$c0,d0
    bne.b .cdin
    move.l cd_BoardAddr(a2),d0
    cmp.l d2,d0
    blo.b .holds
    cmp.l HD_UPPER(a0),d0
    blo.b .claimed
    bra.b .cdin
.holds
    add.l cd_BoardSize(a2),d0
    cmp.l d0,d2
    blo.b .claimed
.cdin
    dbra d3,.cd
    moveq.l #-1,d0
    bra.b .done
.claimed
    moveq.l #0,d0
.done
    movem.l (sp)+,d1-d3/a1-a2
    tst.l d0
    rts
;k_reach = how many of snapcds' boards configboards gives an address before its walk ends, as softkick.py's stubwalk counts them, and k_reach3 = how many of those are Zorro III. From g_heads, before hidden chip joins it.
;It knows a Zorro II board by a recorded MemHeader at its base, and for a 1.x image a Zorro III one by any memory of its own; any other board is left for the next exec's expansion.library.
;The ConfigDev list cannot tell where a Zorro III board asks: at $E80000, as a TF534's does, or at $FF000000, as on an A3000 or A4000, where the stub looks too. One that asks at $FF000000 on any other machine ends the real walk.
stubwalk:
    movem.l d0-d6/a0-a2,-(sp)
    clr.w k_reach(a5)
    clr.w k_reach3(a5)
    lea.l k_cds(a5),a1
    move.w k_ncds(a5),d5
    bra.b .cdin
.cd
    movea.l (a1)+,a2
    moveq.l #$ffffffc0,d4
    and.b cd_Rom+er_Type(a2),d4
    cmpi.b #$c0,d4
    beq.b .known
    cmpi.b #$80,d4
    bne.b .done
    tst.w k_aros(a5)
    bne.b .done
    cmpi.l #36,k_version(a5)
    bhs.b .done
.known
    move.l cd_BoardAddr(a2),d2
    move.l d2,d3
    add.l cd_BoardSize(a2),d3
    lea.l g_heads(a5),a0
    move.w g_nheads(a5),d6
    bra.b .headin
.head
    move.l HD_LOWER(a0),d0
    bsr earlyram
    bne.b .nexthead
    move.l HD_LOWER(a0),d0
    subi.l #MEMHEADER_SIZE,d0
    cmp.l d0,d2
    blo.b .holds
    cmp.l HD_UPPER(a0),d2
    blo.b .placed
    bra.b .nexthead
.holds
    cmpi.b #$80,d4
    bne.b .nexthead
    cmp.l d3,d0
    blo.b .placed
.nexthead
    lea.l HD_SIZE(a0),a0
.headin
    dbra d6,.head
    bra.b .done
.placed
    addq.w #1,k_reach(a5)
    cmpi.b #$80,d4
    bne.b .cdin
    addq.w #1,k_reach3(a5)
.cdin
    dbra d5,.cd
.done
    movem.l (sp)+,d0-d6/a0-a2
    rts
;d0 = a slot's address, d1 = its size; d0 = the Zorro II ConfigDev past the walk's reach that the slot lies on, or 0, the flags following it.
;Memory on such a board has no address when the stub looks for the image. Other memory the stub does not place is not judged here: it holds an image only where it answers unconfigured.
stopped:
    movem.l d1-d4/a1-a2,-(sp)
    move.l d0,d2
    add.l d0,d1
    lea.l k_cds(a5),a1
    move.w k_ncds(a5),d3
    move.w k_reach(a5),d4
    sub.w d4,d3
    lsl.w #2,d4
    adda.w d4,a1
    bra.b .cdin
.cd
    movea.l (a1)+,a2
    moveq.l #$ffffffc0,d0
    and.b cd_Rom+er_Type(a2),d0
    cmpi.b #$c0,d0
    bne.b .cdin
    move.l cd_BoardAddr(a2),d0
    cmp.l d1,d0
    bhs.b .cdin
    add.l cd_BoardSize(a2),d0
    cmp.l d0,d2
    bhs.b .cdin
    move.l a2,d0
    bra.b .done
.cdin
    dbra d3,.cd
    moveq.l #0,d0
.done
    movem.l (sp)+,d1-d4/a1-a2
    tst.l d0
    rts
;d0 = a ConfigDev stopped answered, a1 = where its manufacturer, product and address go as longwords, then those of the board the walk ends at; a1 = past them.
stopargs:
    movem.l d0/a0,-(sp)
    movea.l d0,a0
    bsr.b .identity
    move.l cd_BoardAddr(a0),(a1)+
    move.w k_reach(a5),d0
    lsl.w #2,d0
    lea.l k_cds(a5),a0
    movea.l 0(a0,d0.w),a0
    bsr.b .identity
    movem.l (sp)+,d0/a0
    rts
.identity
    moveq.l #0,d0
    move.w cd_Rom+er_Manufacturer(a0),d0
    move.l d0,(a1)+
    moveq.l #0,d0
    move.b cd_Rom+er_Product(a0),d0
    move.l d0,(a1)+
    rts
;The resident the kicked exec runs from KickTagPtr: its RomTag's pointers patched to where the block is, its strings in the block, and the KickTag array naming it alone.
installresident:
    movem.l d0-d1/a0-a2,-(sp)
    movea.l k_block(a5),a2
    lea.l kickresidentstub(pc),a0
    lea.l KICKBLOCK_RESIDENT(a2),a1
    move.l #KICKRESIDENT_STUBSIZE,d0
    jsr _LVOCopyMem(a6)
    lea.l KICKBLOCK_RESIDENT(a2),a1
    moveq.l #0,d0
    tst.w o_noaddmem(a5)
    beq.b .addmem
    bset.l #KICKRESIDENT_NOADDMEM,d0
.addmem
;AROS's MMU and 3.2's mmu.library map RAM by the memory list, so their images get what the kick holds on a board inside its header unasked.
    tst.w o_inheader(a5)
    bne.b .inheader
    tst.w k_aros(a5)
    bne.b .inheader
    cmpi.l #47,k_version(a5)
    bne.b .cut
.inheader
    bset.l #KICKRESIDENT_INHEADER,d0
.cut
    tst.w o_oneshot(a5)
    beq.b .persistent
    bset.l #KICKRESIDENT_ONESHOT,d0
.persistent
    tst.w o_stubdebug(a5)
    beq.b .quiet
    bset.l #KICKRESIDENT_DEBUG,d0
.quiet
    tst.w k_aros(a5)
    beq.b .rate
    bset.l #KICKRESIDENT_KEEPSERPER,d0
.rate
;A 1.x exec turns a 68020's or 68030's instruction cache on and never clears it, so the resident clears it after every FreeMem there.
    cmpi.l #36,k_version(a5)
    bhs.b .cacheleft
    move.l d0,-(sp)
    bsr cpu
    move.w d0,d1
    move.l (sp)+,d0
    cmpi.w #2,d1
    blo.b .cacheleft
    cmpi.w #3,d1
    bhi.b .cacheleft
    bset.l #KICKRESIDENT_FREEMEMFLUSH,d0
.cacheleft
    tst.l k_early(a5)
    beq.b .unplanted
    bset.l #KICKRESIDENT_ACCEPT,d0
.unplanted
    move.w d0,KICKRESIDENT_OFF_FLAGS(a1)
    cmpi.l #36,k_version(a5)
    bhs.b .ranked
    move.b #KICKRESIDENT_PRI1X,KICKRESIDENT_OFF_ROMTAG+RT_PRI(a1)
.ranked
    lea.l KICKRESIDENT_OFF_ROMTAG(a1),a0
    move.l a0,KICKRESIDENT_OFF_MATCHTAG(a1)
    lea.l KICKRESIDENT_STUBSIZE(a1),a0
    move.l a0,KICKRESIDENT_OFF_ENDSKIP(a1)
    lea.l KICKBLOCK_STRINGS(a2),a0
    move.l a0,KICKRESIDENT_OFF_NAME(a1)
    lea.l residentid-residentname(a0),a0
    move.l a0,KICKRESIDENT_OFF_IDSTRING(a1)
    lea.l KICKRESIDENT_OFF_ENTRY(a1),a0
    move.l a0,KICKRESIDENT_OFF_INIT(a1)
    lea.l residentname(pc),a0
    lea.l KICKBLOCK_STRINGS(a2),a1
.string
    cmpa.l #residentend,a0
    beq.b .strung
    move.b (a0)+,(a1)+
    bra.b .string
.strung
    lea.l KICKBLOCK_RESIDENT+KICKRESIDENT_OFF_ROMTAG(a2),a0
    move.l a0,KICKBLOCK_TAGS(a2)
    clr.l KICKBLOCK_TAGS+4(a2)
    clr.l KICKBLOCK_MODULES(a2)
    clr.l KICKBLOCK_MODULES+4(a2)
    movem.l (sp)+,d0-d1/a0-a2
    rts
;softkick.gary after our resident in KickTagPtr's array, when the socket ROM tests the A3000/A4000 cold-boot flag that an A600 image's Gayle probe sets.
installgary:
    movem.l d0-d1/a0-a2,-(sp)
    bsr coldbootflag
    beq.b .done
    movea.l k_block(a5),a2
    lea.l kickgarystub(pc),a0
    lea.l KICKBLOCK_GARY(a2),a1
    move.l #KICKGARY_STUBSIZE,d0
    jsr _LVOCopyMem(a6)
    lea.l KICKBLOCK_GARY(a2),a1
    lea.l KICKGARY_OFF_ROMTAG(a1),a0
    move.l a0,KICKGARY_OFF_MATCHTAG(a1)
    lea.l KICKGARY_STUBSIZE+garyend-garyname(a1),a0
    move.l a0,KICKGARY_OFF_ENDSKIP(a1)
    lea.l KICKGARY_STUBSIZE(a1),a0
    move.l a0,KICKGARY_OFF_NAME(a1)
    lea.l KICKGARY_STUBSIZE+garyid-garyname(a1),a0
    move.l a0,KICKGARY_OFF_IDSTRING(a1)
    lea.l KICKGARY_OFF_ENTRY(a1),a0
    move.l a0,KICKGARY_OFF_INIT(a1)
    lea.l garyname(pc),a0
    lea.l KICKGARY_STUBSIZE(a1),a1
    moveq.l #garyend-garyname-1,d0
.string
    move.b (a0)+,(a1)+
    dbra d0,.string
    lea.l KICKBLOCK_GARY+KICKGARY_OFF_ROMTAG(a2),a0
    move.l a0,KICKBLOCK_TAGS+4(a2)
    clr.l KICKBLOCK_TAGS+8(a2)
    lea.l KICKBLOCK_GARY(a2),a0
    move.l a0,g_args(a5)
    lea.l garymsg(pc),a0
    tst.w o_oneshot(a5)
    beq.b .say
    lea.l garyonemsg(pc),a0
.say
    bsr printargs
.done
    movem.l (sp)+,d0-d1/a0-a2
    rts
;k_cool = the CoolCapture Debug() in the block for COOLDEBUG, or 0.
installcool:
    movem.l d0-d1/a0-a1,-(sp)
    clr.l k_cool(a5)
    tst.w o_cooldebug(a5)
    beq.b .done
    movea.l k_block(a5),a1
    lea.l KICKBLOCK_COOL(a1),a1
    move.l a1,k_cool(a5)
    lea.l coolcapturestub(pc),a0
    moveq.l #COOLCAPTURE_STUBSIZE,d0
    jsr _LVOCopyMem(a6)
.done
    movem.l (sp)+,d0-d1/a0-a1
    rts
;d0 = the SERPER, d1 = the escape window's counts, two a frame, d2 = the escape character, d3 = the retries, d4 = the counts between them, d5 = non-zero for a prepare.
;Writes coldkick into the block with every field the host patches, the copper stop list and a cleared trail, and only then the vectors, under Disable, so a reset never meets a half-built stub.
armstub:
    movem.l d0-d7/a0-a2,-(sp)
    movem.l d0-d2,-(sp)
    movea.l k_block(a5),a2
    lea.l coldkickstub(pc),a0
    movea.l a2,a1
    move.l #COLDKICK_STUBSIZE,d0
    jsr _LVOCopyMem(a6)
    movem.l (sp)+,d0-d2
    move.l k_dest(a5),COLDKICK_OFF_BASE(a2)
    move.l k_checked(a5),COLDKICK_OFF_SIZE(a2)
;The whole slot, as softkick.py's span: a 1 MB image's two ROMs and the MMU's area under them, which the resident takes out of a board the kicked exec lists itself.
    move.l k_total(a5),COLDKICK_OFF_SPAN(a2)
    move.w d0,COLDKICK_OFF_SERPER(a2)
;Never zero, nor the retries' below: the stub counts down before it tests, so a zero is 65536.
    tst.w d1
    bne.b .window
    moveq.l #1,d1
.window
    move.w d1,COLDKICK_OFF_FRAMES(a2)
    move.w d2,COLDKICK_OFF_ESCAPE(a2)
    clr.w COLDKICK_OFF_PROGRESS(a2)
    moveq.l #0,d0
    tst.w o_stubdebug(a5)
    beq.b .debug
    moveq.l #1,d0
.debug
    move.w d0,COLDKICK_OFF_DEBUG(a2)
    move.w d3,COLDKICK_OFF_RETRIES(a2)
    tst.w d4
    bne.b .frames
    moveq.l #1,d4
.frames
    move.w d4,COLDKICK_OFF_RETRYFRAMES(a2)
    move.l k_memlist(a5),COLDKICK_OFF_MEMLIST(a2)
    moveq.l #0,d0
    tst.l d5
    beq.b .kick
    moveq.l #1,d0
.kick
    move.w d0,COLDKICK_OFF_PREPARE(a2)
    move.w k_aros(a5),d0
    sne.b d0
    andi.w #1,d0
    move.w d0,COLDKICK_OFF_AROSSUM(a2)
;A 1.x expansion.library stops at a Zorro III board and places nothing behind it, so for such an image the stub places it.
    moveq.l #0,d1
    tst.w k_aros(a5)
    bne.b .zorro3
    cmpi.l #36,k_version(a5)
    bhs.b .zorro3
    moveq.l #1,d1
;And looks for the ones its walk places at $FF000000 too, where an A3000's and an A4000's ask, on a socket ROM built for those. Counted because the stub reads there only while one is still to come: an address nothing answers there may be a bus error.
    bsr coldbootflag
    beq.b .zorro3
    move.w k_reach3(a5),d0
    lsl.w #8,d0
    or.w d0,d1
.zorro3
    move.w d1,COLDKICK_OFF_ZORRO3(a2)
    bsr cpu
    moveq.l #0,d1
    cmpi.w #2,d0
    blo.b .cacr
    cmpi.w #3,d0
    bhi.b .cacr
    move.l #$0808,d1
.cacr
    move.l d1,COLDKICK_OFF_CACR(a2)
    bsr mmukind
    move.w d0,COLDKICK_OFF_MMU(a2)
    move.w k_method(a5),COLDKICK_OFF_METHOD(a2)
    move.l k_checka(a5),COLDKICK_OFF_CHECK(a2)
    move.l k_checkb(a5),COLDKICK_OFF_CHECK+4(a2)
    move.l k_exec(a5),COLDKICK_OFF_EXEC(a2)
    move.l e_size(a5),COLDKICK_OFF_EXECSIZE(a2)
    move.l k_execcheck(a5),COLDKICK_OFF_EXECCHECK(a2)
    move.l k_execcheck+4(a5),COLDKICK_OFF_EXECCHECK+4(a2)
    move.l k_identity(a5),COLDKICK_OFF_IDENTITY(a2)
    moveq.l #0,d0
    tst.w k_method(a5)
    beq.b .tables
    lea.l KICKBLOCK_TABLES(a2),a0
    move.l a0,d0
.tables
    move.l d0,COLDKICK_OFF_TABLES(a2)
    move.l #COPPERSTOP,KICKBLOCK_COPPER(a2)
    move.l #COPPERSTOP,KICKBLOCK_COPPER+4(a2)
;A dry run writes nothing the next reset reads: no trail cleared, no vector, no sum, no cold-boot flag.
    tst.w o_dryrun(a5)
    bne.b .dry
    lea.l COLDKICK_TRAIL.w,a0
    moveq.l #COLDKICK_TRAILSIZE/2-1,d0
.trail
    clr.w (a0)+
    dbra d0,.trail
    bsr flushcache
    bsr warmboot
    jsr _LVODisable(a6)
    move.l a2,ColdCapture(a6)
    move.l k_cool(a5),CoolCapture(a6)
    bsr setsysvars
    clr.l 0.w
    jsr _LVOEnable(a6)
.dry
    movem.l (sp)+,d0-d7/a0-a2
    rts
;A dry run ends where the real one resets: rc 0, and exit gives back what it reserved.
dryend:
    movea.l g_failsp(a5),sp
    moveq.l #0,d0
    bra exit
;Makes everything written reach memory, which a 68040's copyback data cache would otherwise hold across the reset; CacheClearU is exec 37's.
flushcache:
    movem.l d0-d1/a0-a1,-(sp)
    cmpi.w #37,LIB_VERSION(a6)
    blo.b .old
    jsr _LVOCacheClearU(a6)
.old
    movem.l (sp)+,d0-d1/a0-a1
    rts
;Reboots now: ColdReboot from 36 on, and below it the socket ROM's own entry behind an aligned reset, whose jmp is already prefetched when the reset fires, as softreset.S does.
rebootnow:
    tst.w o_dryrun(a5)
    bne.b dryend
    bsr shut
    cmpi.w #36,LIB_VERSION(a6)
    blo.b .old
    jsr _LVOColdReboot(a6)
.old
    lea.l .super(pc),a5
    jsr _LVOSupervisor(a6)
.super
    move.l $FFFFEC,d0
    lea.l $1000000,a0
    suba.l d0,a0
    movea.l 4(a0),a0
    move.w #$2700,sr
    cnop 0,4
    reset
    jmp (a0)
;Before a reset made under DOS: each disk filesystem writes out its buffers, and one whose volume is validating gets VALIDROUNDS waits first, as a reset would start it over.
;d0 = 0 to reset now, or not 0 while one still validates or a handler never answered, each named in a line, so the caller leaves the reset to the next one.
settle:
    bsr release
    movem.l d2-d7/a2-a4,-(sp)
    moveq.l #0,d7
    clr.w g_ndisks(a5)
    moveq.l #MP_SIZE,d0
    move.l #MEMF_PUBLIC|MEMF_CLEAR,d1
    jsr _LVOAllocMem(a6)
    move.l d0,g_reply(a5)
    beq .out
    moveq.l #-1,d0
    jsr _LVOAllocSignal(a6)
    movea.l g_reply(a5),a1
    move.b d0,MP_SIGBIT(a1)
    bpl.b .port
    moveq.l #MP_SIZE,d0
    jsr _LVOFreeMem(a6)
    clr.l g_reply(a5)
    bra .out
.port
    move.b #NT_MSGPORT,LN_TYPE(a1)
    move.l ThisTask(a6),MP_SIGTASK(a1)
    lea.l MP_MSGLIST+4(a1),a0
    move.l a0,MP_MSGLIST(a1)
    lea.l MP_MSGLIST(a1),a0
    move.l a0,MP_MSGLIST+8(a1)
    bsr disks
    moveq.l #0,d4
    moveq.l #VALIDROUNDS,d5
;A filesystem holds a flush while its volume validates, so each round asks first and flushes only those it finds settled.
.round
    moveq.l #0,d7
    moveq.l #0,d6
    bra.b .checkin
.check
    bsr record
    tst.b DK_DEAD(a3)
    bne.b .checknext
    tst.b DK_FLUSHED(a3)
    bne.b .checknext
    lea.l DK_INFO(a3),a0
    move.l a0,d1
    lsr.l #2,d1
    moveq.l #ACTION_DISK_INFO,d0
    bsr packet
    bne.b .checknext
    tst.l DK_PACKET+MN_SIZE+DP_RES1(a3)
    beq.b .flushit
    cmpi.l #ID_VALIDATING,DK_INFO+ID_DISKSTATE(a3)
    bne.b .flushit
;Only a DOS disk validates: 3.2.2's handler answers ID_VALIDATING for good of a disk that is none, typed by its own first long.
    move.l DK_INFO+ID_DISKTYPE(a3),d0
    clr.b d0
    cmpi.l #ID_DOS_DISK,d0
    bne.b .flushit
;And only a volume: 1.3's handler answers ID_VALIDATING for good of an FFS floppy, a DOS disk by its first long, and gives it no volume node.
    tst.l DK_INFO+ID_VOLUMENODE(a3)
    beq.b .flushit
    st.b DK_VALIDATING(a3)
    addq.w #1,d7
    tst.b DK_SAID(a3)
    bne.b .checknext
    st.b DK_SAID(a3)
    lea.l waitingmsg(pc),a0
    bsr .name
    bra.b .checknext
.flushit
    clr.b DK_VALIDATING(a3)
;A dry run asks each filesystem how its volume stands, once, and flushes none.
    tst.w o_dryrun(a5)
    bne.b .flushed
    moveq.l #ACTION_FLUSH,d0
    moveq.l #0,d1
    bsr packet
    bne.b .checknext
.flushed
    st.b DK_FLUSHED(a3)
    addq.l #1,d4
.checknext
    addq.w #1,d6
.checkin
    cmp.w g_ndisks(a5),d6
    blo.b .check
    tst.w d7
    beq.b .settled
    tst.w o_dryrun(a5)
    bne.b .settled
    subq.w #1,d5
    beq.b .stuck
    movea.l g_dos(a5),a6
    moveq.l #VALIDTICKS,d1
    jsr _LVODelay(a6)
    movea.l $4.w,a6
    bra.b .round
.stuck
    moveq.l #0,d6
    bra.b .stuckin
.stuckone
    bsr record
    tst.b DK_VALIDATING(a3)
    beq.b .stucknext
    lea.l stuckmsg(pc),a0
    bsr.b .name
.stucknext
    addq.w #1,d6
.stuckin
    cmp.w g_ndisks(a5),d6
    blo.b .stuckone
.settled
    move.l d4,g_args(a5)
    lea.l flushedmsg(pc),a0
    bsr printargs
    moveq.l #0,d5
    moveq.l #0,d6
    bra.b .deadin
.deadone
    bsr record
    tst.b DK_DEAD(a3)
    beq.b .deadnext
    addq.w #1,d5
.deadnext
    addq.w #1,d6
.deadin
    cmp.w g_ndisks(a5),d6
    blo.b .deadone
;A real run waits for a validating volume, so in a dry run only a filesystem that never answered holds the reset back.
    tst.w o_dryrun(a5)
    beq.b .wet
    moveq.l #0,d7
.wet
    lea.l validatingmsg(pc),a0
    tst.w d7
    bne.b .why
    lea.l unansweredmsg(pc),a0
    tst.w d5
    beq.b .counted
.why
    bsr puts
.counted
;A handler that never answered may still be writing, so it holds the reset back as a validating volume does.
    add.w d5,d7
    bne.b .unsettle
;Where a reset follows, the records and the port stay for shut.
    tst.w o_dryrun(a5)
    beq.b .out
.unsettle
    bsr unsettle
.out
    move.l d7,d0
    movem.l (sp)+,d2-d7/a2-a4
    tst.l d0
    rts
;a0 = a format that names a3's disk.
.name
    lea.l DK_NAME(a3),a1
    move.l a1,g_args(a5)
    bra printargs
;a3 = the record d6 counts to.
record:
    move.w d6,d0
    lsl.w #2,d0
    lea.l g_disks(a5),a3
    movea.l 0(a3,d0.w),a3
    rts
;settle's records and port given back; a record whose handler never answered stays, and so does the port, as that answer may still come.
unsettle:
    movem.l d5-d6/a3,-(sp)
    moveq.l #0,d5
    moveq.l #0,d6
    bra.b .in
.one
    bsr.b record
    tst.b DK_DEAD(a3)
    bne.b .kept
    movea.l a3,a1
    move.l #DK_SIZE,d0
    jsr _LVOFreeMem(a6)
    bra.b .next
.kept
    addq.w #1,d5
.next
    addq.w #1,d6
.in
    cmp.w g_ndisks(a5),d6
    blo.b .one
    clr.w g_ndisks(a5)
    move.l g_reply(a5),d0
    beq.b .done
    movea.l d0,a1
    moveq.l #0,d0
    move.b MP_SIGBIT(a1),d0
    tst.w d5
    beq.b .port
;Its late answer then signals nobody, as the task that ran this may be gone by then.
    move.b #PA_IGNORE,MP_FLAGS(a1)
    jsr _LVOFreeSignal(a6)
    bra.b .cleared
.port
    jsr _LVOFreeSignal(a6)
    movea.l g_reply(a5),a1
    moveq.l #MP_SIZE,d0
    jsr _LVOFreeMem(a6)
.cleared
    clr.l g_reply(a5)
.done
    movem.l (sp)+,d5-d6/a3
    rts
;Just before the reset, as THOR's LoadModule: each disk settle kept writes out what came since and is inhibited, in turn, so nothing reaches it before the reset.
shut:
    movem.l d6/a3,-(sp)
    moveq.l #0,d6
    bra.b .in
.one
    bsr.b record
    moveq.l #ACTION_FLUSH,d0
    moveq.l #0,d1
    bsr packet
    bne.b .next
    moveq.l #ACTION_INHIBIT,d0
    moveq.l #DOSTRUE,d1
    bsr packet
    bne.b .next
    tst.l DK_PACKET+MN_SIZE+DP_RES1(a3)
    sne.b DK_SHUT(a3)
.next
    addq.w #1,d6
.in
    cmp.w g_ndisks(a5),d6
    blo.b .one
    movem.l (sp)+,d6/a3
    rts
;Where no reset came after all: each Inhibit shut gave is lifted.
unshut:
    movem.l d6/a3,-(sp)
    moveq.l #0,d6
    bra.b .in
.one
    bsr.b record
    tst.b DK_SHUT(a3)
    beq.b .next
    moveq.l #ACTION_INHIBIT,d0
    moveq.l #0,d1
    bsr packet
.next
    addq.w #1,d6
.in
    cmp.w g_ndisks(a5),d6
    blo.b .one
    movem.l (sp)+,d6/a3
    rts
;a3 = a disk's record, d0 = the action, d1 = its argument: d0 = 0 once the handler answers, or not 0 after PACKETPOLLS looks, the record then dead.
packet:
    movem.l d2-d3,-(sp)
    lea.l DK_PACKET+MN_SIZE(a3),a0
    move.l a3,DP_LINK(a0)
    move.l g_reply(a5),d2
    move.l d2,DP_PORT(a0)
    move.l d0,DP_TYPE(a0)
    move.l d1,DP_ARG1(a0)
    move.l a0,LN_NAME(a3)
    move.l d2,MN_REPLYPORT(a3)
    movea.l a3,a1
    movea.l DK_PORT(a3),a0
    jsr _LVOPutMsg(a6)
    move.w #PACKETPOLLS,d3
.poll
    movea.l g_reply(a5),a0
    jsr _LVOGetMsg(a6)
    cmp.l a3,d0
    beq.b .answered
;Another record's late answer: that one was left dead and stays as it is.
    tst.l d0
    bne.b .poll
    subq.w #1,d3
    beq.b .dead
    movea.l g_dos(a5),a6
    moveq.l #2,d1
    jsr _LVODelay(a6)
    movea.l $4.w,a6
    bra.b .poll
.dead
    st.b DK_DEAD(a3)
    lea.l DK_NAME(a3),a0
    move.l a0,g_args(a5)
    lea.l deadmsg(pc),a0
    bsr printargs
    moveq.l #-1,d0
    bra.b .out
.answered
    moveq.l #0,d0
.out
    movem.l (sp)+,d2-d3
    tst.l d0
    rts
;g_disks = a record for each DOS device whose handler runs and whose startup is a FileSysStartupMsg: the disk filesystems, with RAM: and the consoles left out.
disks:
    movem.l d2/a2/a6,-(sp)
    movea.l g_dos(a5),a6
    cmpi.w #36,LIB_VERSION(a6)
    blo.b .old
    moveq.l #LDF_DEVICES|LDF_READ,d1
    jsr _LVOLockDosList(a6)
    movea.l d0,a2
.next
    move.l a2,d1
    moveq.l #LDF_DEVICES,d2
    jsr _LVONextDosEntry(a6)
    movea.l d0,a2
    tst.l d0
    beq.b .listed
    bsr.b disk
    bra.b .next
.listed
    moveq.l #LDF_DEVICES|LDF_READ,d1
    jsr _LVOUnLockDosList(a6)
    bra.b .done
;1.x has no lock on the list: Forbid holds it still, as nothing here waits.
.old
    movea.l $4.w,a6
    jsr _LVOForbid(a6)
    movea.l g_dos(a5),a0
    movea.l DL_ROOT(a0),a0
    move.l RN_INFO(a0),d0
    lsl.l #2,d0
    movea.l d0,a0
    move.l DI_DEVINFO(a0),d0
.walk
    lsl.l #2,d0
    beq.b .walked
    movea.l d0,a2
    tst.l DOL_TYPE(a2)
    bne.b .another
    bsr.b disk
.another
    move.l (a2),d0
    bra.b .walk
.walked
    jsr _LVOPermit(a6)
.done
    movem.l (sp)+,d2/a2/a6
    rts
;a2 = a DOS device: a record of it in g_disks when its handler runs and its startup is a FileSysStartupMsg in memory, its environment in memory or in the running kickstart.
disk:
    movem.l d2/a2-a3/a6,-(sp)
    movea.l $4.w,a6
    move.l DOL_TASK(a2),d2
    beq.b .no
    move.l DOL_STARTUP(a2),d0
    ble.b .no
    lsl.l #2,d0
    movea.l d0,a3
    movea.l d0,a1
    jsr _LVOTypeOfMem(a6)
    tst.l d0
    beq.b .no
    tst.l FSSM_DEVICE(a3)
    beq.b .no
    move.l FSSM_ENVIRON(a3),d0
    ble.b .no
    lsl.l #2,d0
;1.x's DOS keeps DF1 to DF3's environment inside its kickstart, where TypeOfMem finds no MemHeader: exec's own name marks that 512K wherever it runs.
    move.l LN_NAME(a6),d1
    eor.l d0,d1
    andi.l #KICKMASK,d1
    beq.b .environ
    movea.l d0,a1
    jsr _LVOTypeOfMem(a6)
    tst.l d0
    beq.b .no
.environ
    cmpi.w #MAXDISKS,g_ndisks(a5)
    bhs.b .no
    move.l #DK_SIZE,d0
    move.l #MEMF_PUBLIC|MEMF_CLEAR,d1
    jsr _LVOAllocMem(a6)
    tst.l d0
    beq.b .no
    movea.l d0,a3
    move.l d2,DK_PORT(a3)
    move.l DOL_NAME(a2),d0
    lsl.l #2,d0
    beq.b .named
    movea.l d0,a0
    moveq.l #0,d0
    move.b (a0)+,d0
    cmpi.w #DKNAMESIZE-1,d0
    bls.b .length
    moveq.l #DKNAMESIZE-1,d0
.length
    lea.l DK_NAME(a3),a1
    bra.b .copyin
.copy
    move.b (a0)+,(a1)+
.copyin
    dbra d0,.copy
.named
    move.w g_ndisks(a5),d0
    lsl.w #2,d0
    lea.l g_disks(a5),a0
    move.l a3,0(a0,d0.w)
    addq.w #1,g_ndisks(a5)
.no
    movem.l (sp)+,d2/a2-a3/a6
    rts
flushedmsg:
    dc.b "  disk filesystems that wrote out their buffers: %ld",10,0
waitingmsg:
    dc.b "  waiting for %s: to finish validating, as a reset would start it over",10,0
stuckmsg:
    dc.b "%s: is still validating after 10s",10,0
deadmsg:
    dc.b "%s: did not answer in 10s, so its buffers are not known to be written out",10,0
validatingmsg:
    dc.b "Not rebooting: A volume is validating.",10,0
unansweredmsg:
    dc.b "Not rebooting: A filesystem did not answer.",10,0
notnowmsg:
    dc.b "What this run armed or registered takes effect at the next reset.",10,0
    even
expansionname:
    dc.b "expansion.library",0
recordedmsg:
    dc.b "  recorded board memory $%08lx..$%08lx attributes $%04lx pri %ld",10,0
boardsfullmsg:
    dc.b "more regions of board memory to record than the %ld the kick block's table holds: this machine cannot be kicked as it is",10,0
garymsg:
    dc.b "  softkick.gary at $%08lx clears the cold-boot flag an A600 image's Gayle probe sets, over which this socket ROM drops ExecBase",10,0
garyonemsg:
    dc.b "  softkick.gary at $%08lx sets the cold-boot flag once this one-shot kick has booted, so the reset after it is a cold boot to this socket ROM: an A3000's turns off a 68030's MMU, which a reset out of AROS leaves on",10,0
;The residents' names and id strings, which the block carries so editing a stub cannot move them.
residentname:
    dc.b "softkick.resident",0
residentid:
    dc.b "softkick.resident 1.0",13,10,0
earlyname:
    dc.b "softkick.early",0
earlyid:
    dc.b "softkick.early 1.0",13,10,0
residentend:
garyname:
    dc.b "softkick.gary",0
garyid:
    dc.b "softkick.gary 1.0",13,10,0
garyend:
    cnop 0,4
coldkickstub:
    incbin "coldkick.o"
coldkickend:
    ifne coldkickend-coldkickstub-COLDKICK_STUBSIZE
    fail "coldkick.o is not the size stublayout.i records"
    endc
kickresidentstub:
    incbin "kickresident.o"
kickresidentend:
    ifne kickresidentend-kickresidentstub-KICKRESIDENT_STUBSIZE
    fail "kickresident.o is not the size stublayout.i records"
    endc
    cnop 0,4
mmukickstub:
    incbin "mmukick.o"
mmukickend:
    ifne mmukickend-mmukickstub-KICKMMU_STUBSIZE
    fail "mmukick.o is not the size stublayout.i records"
    endc
kickgarystub:
    incbin "kickgary.o"
kickgaryend:
    ifne kickgaryend-kickgarystub-KICKGARY_STUBSIZE
    fail "kickgary.o is not the size stublayout.i records"
    endc
coolcapturestub:
    incbin "coolcapture.o"
coolcaptureend:
    ifne coolcaptureend-coolcapturestub-COOLCAPTURE_STUBSIZE
    fail "coolcapture.o is not the size stublayout.i records"
    endc
    cnop 0,4
kickclaimstub:
    incbin "kickclaim.o"
kickclaimend:
    ifne kickclaimend-kickclaimstub-KICKCLAIM_STUBSIZE
    fail "kickclaim.o is not the size stublayout.i records"
    endc
    cnop 0,4
kickguardstub:
    incbin "kickguard.o"
kickguardend:
    ifne kickguardend-kickguardstub-KICKGUARD_STUBSIZE
    fail "kickguard.o is not the size stublayout.i records"
    endc
    even
