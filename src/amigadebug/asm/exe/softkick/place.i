;Where a kick goes, ported from softkick.py's choosedest, hiddenchip, chooseblock, reserve and kickregions, on the snapshot snapheads took.
;d0 = the supervisor-stack margin this target needs at the top of chip and slow: pre-v36 targets and AROS carve their stack there. choosedest charges AROS the same in memory no board provides.
stackmargin:
    moveq.l #0,d0
    tst.w k_aros(a5)
    bne.b .margin
    cmpi.l #36,k_version(a5)
    bhs.b .none
.margin
    move.l #STACKMARGIN,d0
.none
    rts
;g_hidlower and g_hidupper = the chip PREPARE CHIP hid from this 1.x host, recorded under the old top, or zero.
hiddenchip:
    movem.l d0-d2/a0-a1,-(sp)
    clr.l g_hidlower(a5)
    clr.l g_hidupper(a5)
    cmpi.w #36,LIB_VERSION(a6)
    bhs.b .done
    move.l MaxLocMem(a6),d2
    beq.b .done
    move.l d2,d0
    moveq.l #4,d1
    bsr covered
    bne.b .done
    lea.l hiddencuts(pc),a1
.cut
    move.l (a1)+,d0
    beq.b .done
    move.l (a1)+,d1
    cmp.l d1,d2
    bne.b .cut
    movea.l d0,a0
    suba.l #STACKMARGIN,a0
    cmpi.l #HIDDENCHIPMAGIC,(a0)
    bne.b .cut
    cmp.l 4(a0),d0
    bne.b .cut
    not.l d0
    cmp.l 8(a0),d0
    bne.b .cut
    not.l d0
    move.l d2,g_hidlower(a5)
    move.l d0,g_hidupper(a5)
.done
    movem.l (sp)+,d0-d2/a0-a1
    rts
;Old top, and the MaxLocMem PREPARE CHIP leaves: 1 MB and 2 MB come back as 512K, 512K as 256K.
hiddencuts:
    dc.l $200000,$80000,$100000,$80000,$80000,$40000,0
;d0 = the image's size, d1 = the MEMTYPE index wanted or -1; k_dest and k_kind = where it goes, the top of the first region that holds it aligned and clear of the stack, widest bus first.
;Every candidate is tried in order, not just the preferred one: wide enough is not the same as holding an aligned placement once the margin is taken.
choosedest:
    movem.l d0-d7/a0-a3,-(sp)
    move.l d0,d7
    move.l d1,d6
    bsr snapcds
    bsr stubwalk
    bsr hiddenchip
    lea.l g_heads(a5),a3
    move.w g_nheads(a5),d0
    mulu.w #HD_SIZE,d0
    lea.l 0(a3,d0.l),a0
    move.l g_hidupper(a5),d0
    beq.b .nohidden
    clr.l HD_NODE(a0)
    move.l g_hidlower(a5),HD_LOWER(a0)
    move.l d0,HD_UPPER(a0)
    move.b #3,HD_TYPE(a0)
    addq.w #1,g_nheads(a5)
.nohidden
    moveq.l #0,d3
    moveq.l #0,d5
    tst.l d6
    bmi.b .type
    move.l d6,d5
.type
    move.l #$FFFFFFFF,d4
.pick
    bclr #10,d3
    suba.l a2,a2
    movea.l a3,a0
    move.w g_nheads(a5),d2
    bra.b .headin
.head
    cmp.b HD_TYPE(a0),d5
    bne.b .nexthead
    move.l HD_UPPER(a0),d0
    cmp.l d4,d0
    bhs.b .nexthead
    sub.l HD_LOWER(a0),d0
    move.l d7,d1
    add.l k_below(a5),d1
    tst.l HD_NODE(a0)
    beq.b .wide
    addi.l #KICKBLOCK_SIZE,d1
.wide
    cmp.l d1,d0
    blo.b .nexthead
    st.b d3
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
    beq.b .nexttype
    move.l HD_UPPER(a2),d4
    move.l d4,d2
    tst.l HD_NODE(a2)
    beq.b .top
    move.l HD_LOWER(a2),d0
    bsr earlyram
    beq.b .late
    bsr stackmargin
    sub.l d0,d2
    bra.b .top
;AROS's supervisor stack tops whatever memory it finds for itself, an A3000's or A4000's motherboard RAM and a TF534's Zorro III RAM too, and the resident's AllocAbs of the image needs its whole slot free.
.late
    tst.w k_aros(a5)
    beq.b .top
    movea.l a2,a0
    bsr unplaced
    beq.b .top
    subi.l #STACKMARGIN,d2
.top
    cmp.l d7,d2
    blo.b .pick
    move.l d7,d1
    subq.l #1,d1
    not.l d1
    move.l d2,d0
    and.l d1,d0
    move.l d0,d1
    add.l d7,d1
    cmp.l d2,d1
    bls.b .aligned
    sub.l d7,d0
;Down a slot at a time rather than refused at the top: the running system can hold the top of a region, as a CD32's 40.60 holds its last 256K of chip, while a slot below is free.
.aligned
    move.l d0,d1
    sub.l k_below(a5),d1
    cmp.l HD_LOWER(a2),d1
    blo .pick
;A slot on a board the stub's walk does not reach is nowhere in the address space when the stub looks for the image, and the kick falls back to the ROM: said once a region, bit 10, and remembered for the refusal, bit 9.
    move.l d0,d2
    move.l d7,d1
    sub.l k_below(a5),d0
    add.l k_below(a5),d1
    bsr stopped
    beq.b .reached
    bset #9,d3
    bset #10,d3
    bne.b .down
    lea.l g_args(a5),a1
    move.l HD_LOWER(a2),(a1)+
    move.l HD_UPPER(a2),(a1)+
    bsr stopargs
    lea.l passedmsg(pc),a0
    bsr printargs
    bra.b .down
;A slot that holds a word the socket ROM writes before the stub runs fails the stub's check the same way, and is passed over the same way.
.reached
    move.l d2,d0
    move.l d7,d1
    sub.l k_below(a5),d0
    add.l k_below(a5),d1
    bsr sizerword
    beq.b .whole
    bset #9,d3
    bset #10,d3
    bne.b .down
    lea.l g_args(a5),a1
    move.l HD_LOWER(a2),(a1)+
    move.l HD_UPPER(a2),(a1)+
    move.l d0,(a1)+
    lea.l sizedwhy(pc),a0
    move.l a0,(a1)+
    lea.l sizedpassedmsg(pc),a0
    bsr printargs
    bra.b .down
.whole
    move.l d2,d0
    bsr slotfree
    bne.b .free
    bset #8,d3
.down
    move.l d2,d0
    cmp.l d7,d0
    blo .pick
    sub.l d7,d0
    bra.b .aligned
.free
    move.l d0,k_dest(a5)
    move.w d5,k_kind(a5)
    bra.b .chosen
.nexttype
    tst.l d6
    bpl.b .none
    addq.w #1,d5
    cmpi.w #4,d5
    blo .type
.none
    move.l g_hidupper(a5),d0
    beq.b .counted
    subq.w #1,g_nheads(a5)
.counted
    move.l d7,d2
    addi.l #KICKBLOCK_SIZE,d2
    moveq.l #10,d1
    lsr.l d1,d2
    btst #8,d3
    bne.b .taken
    btst #9,d3
    bne.b .unreached
    tst.b d3
    bne.b .unaligned
    tst.l d6
    bmi.b .nowide
    move.l d6,d0
    lea.l memtypenames(pc),a0
    bsr pickname
    lea.l g_args(a5),a1
    move.l a0,(a1)+
    move.l d2,(a1)+
    move.l a0,(a1)+
    lea.l nomemtypemsg(pc),a0
    bra refuseargs
.nowide
    move.l d2,g_args(a5)
    lea.l nowidemsg(pc),a0
    bra refuseargs
.taken
    lea.l takenmsg(pc),a0
    bra.b .sized
.unreached
    lea.l unreachedmsg(pc),a0
    bra.b .sized
.unaligned
    lea.l unalignedmsg(pc),a0
.sized
    move.l d7,d0
    moveq.l #10,d1
    lsr.l d1,d0
    move.l d0,g_args(a5)
    bra refuseargs
.chosen
    move.l g_hidupper(a5),d0
    beq.b .done
    subq.w #1,g_nheads(a5)
.done
    movem.l (sp)+,d0-d7/a0-a3
    rts
;d0 = the image's destination, or -1 for none (a prepare), d1 = the MEMTYPE index the block must be in or -1; d0 = where the block goes.
;In memory the motherboard decodes, which answers when ColdCapture runs: slow before chip, the highest first; directly below the image when the image is in that region, so the two are one reservation.
chooseblock:
    movem.l d1-d7/a0-a2,-(sp)
    move.l d0,d7
    move.l d1,d6
    cmpi.l #-1,d7
    beq.b .early
    bsr hiddenchip
    move.l d7,d0
    move.l g_hidupper(a5),d1
    beq.b .early
    cmp.l d1,d0
    bhs.b .early
    move.l g_hidlower(a5),d1
    addi.l #KICKBLOCK_SIZE,d1
    cmp.l d1,d0
    blo.b .early
    cmpi.l #36,k_version(a5)
    blo.b .early
    subi.l #KICKBLOCK_SIZE,d0
    bra .chosen
.early
    suba.l a2,a2
    lea.l g_heads(a5),a0
    move.w g_nheads(a5),d2
    bra.b .headin
.head
    move.l HD_LOWER(a0),d0
    bsr earlyram
    beq.b .nexthead
    move.l HD_UPPER(a0),d0
    sub.l HD_LOWER(a0),d0
    cmpi.l #KICKBLOCK_SIZE,d0
    blo.b .nexthead
    tst.l d6
    bmi.b .any
    cmp.b HD_TYPE(a0),d6
    bne.b .nexthead
.any
    move.l a2,d0
    beq.b .better
    move.b HD_TYPE(a0),d0
    cmp.b HD_TYPE(a2),d0
    blo.b .better
    bhi.b .nexthead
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
    bne.b .best
    lea.l noblockmsg(pc),a0
    bra refuse0
.best
    move.l d7,d0
    cmpi.l #-1,d0
    beq.b .top
    cmp.l HD_LOWER(a2),d0
    blo.b .top
    cmp.l HD_UPPER(a2),d0
    bhs.b .top
    subi.l #KICKBLOCK_SIZE,d0
    bra.b .chosen
.top
    bsr stackmargin
    move.l HD_UPPER(a2),d3
    sub.l d0,d3
    move.l d3,d0
    bsr blockend
    move.l d0,d3
    move.l d3,d4
    subi.l #KICKBLOCK_SIZE,d4
    move.l d4,d0
    move.l #KICKBLOCK_SIZE,d1
    bsr takeable
    bne.b .topfree
;The top of the highest free run under the margin, when the running system holds the region's own top.
    moveq.l #0,d5
    jsr _LVOForbid(a6)
    movea.l HD_NODE(a2),a0
    movea.l MH_FIRST(a0),a0
.run
    move.l a0,d0
    beq.b .runs
    move.l a0,d1
    add.l 4(a0),d1
    cmp.l d3,d1
    bls.b .capped
    move.l d3,d1
.capped
    exg d0,d1
    bsr blockend
    exg d0,d1
    addi.l #KICKBLOCK_SIZE,d0
    cmp.l d1,d0
    bhi.b .nextrun
    cmp.l d5,d1
    bls.b .nextrun
    move.l d1,d5
.nextrun
    movea.l (a0),a0
    bra.b .run
.runs
    jsr _LVOPermit(a6)
    tst.l d5
    bne.b .highest
    lea.l g_args(a5),a1
    move.l HD_LOWER(a2),(a1)+
    move.l d3,(a1)+
    lea.l noblockrunmsg(pc),a0
    bra refuseargs
.highest
    move.l d5,d4
    subi.l #KICKBLOCK_SIZE,d4
    andi.l #$FFFFFFF8,d4
.topfree
    move.l d4,d0
.chosen
    movem.l (sp)+,d1-d7/a0-a2
    rts
;d0 = an end for the kick block; d0 = the highest end at or below it whose block holds none of the words a 2.0 or later cold start writes when it sizes the memory at $C00000: one in the last 4K of every 256K there. Every other register kept.
;A socket whose ExecBase lay on a board has sized that memory before it reaches ColdCapture, and the stub then checks the image by the CRC-32 tables at the block's top.
blockend:
    movem.l d1-d2,-(sp)
    move.l d0,d1
    subq.l #1,d1
    cmpi.l #SLOWBASE,d1
    blo.b .kept
    cmpi.l #SLOWEND,d1
    bhs.b .kept
    andi.l #$FFFC0000,d1
    addi.l #$40000,d1
    move.l d1,d2
    subi.l #$1000,d2
    cmp.l d2,d0
    bhi.b .moved
    subi.l #$40000,d1
    move.l d0,d2
    subi.l #KICKBLOCK_SIZE,d2
    cmp.l d1,d2
    bhs.b .kept
    move.l d1,d2
    subi.l #$1000,d2
.moved
    move.l d2,d0
.kept
    movem.l (sp)+,d1-d2
    rts
;d0 = a range's start, d1 = its size; d0 = the first word in it that the socket ROM will have written before the stub runs, or 0 with Z set: softkick.py's sized, the word blockend keeps the block off.
;A 2.0 or later cold start sizes the memory at $C00000 before its ColdCapture call only where it cannot read ExecBase, as one on a board with no address yet.
sizerword:
    movem.l d1-d3/a0,-(sp)
    move.l d0,d2
    move.l d0,d3
    add.l d1,d3
    move.l a6,d0
    bsr earlyram
    bne.b .none
    bsr socketversion
    cmpi.w #36,d0
    blo.b .none
    move.l #SLOWBASE+$3F09A,d0
.word
    move.l d0,d1
    addq.l #1,d1
    cmp.l d2,d1
    blo.b .next
    cmp.l d3,d0
    blo.b .found
    bra.b .none
.next
    addi.l #$40000,d0
    cmpi.l #SLOWEND,d0
    blo.b .word
.none
    moveq.l #0,d0
.found
    movem.l (sp)+,d1-d3/a0
    tst.l d0
    rts
;d0 = an image slot, d7 = its size; Z clear when reserve can take it, and the block chooseblock would put directly below it too, unless BLOCK was given.
slotfree:
    movem.l d0-d2,-(sp)
    move.l d0,d2
    move.l d7,d1
    sub.l k_below(a5),d0
    add.l k_below(a5),d1
    bsr takeable
    beq.b .done
    tst.w o_blockgiven(a5)
    bne.b .free
;chooseblock walks g_heads, where choosedest has added hidden chip as a region of its own.
    tst.l g_hidupper(a5)
    beq.b .heads
    subq.w #1,g_nheads(a5)
.heads
    move.l d2,d0
    sub.l k_below(a5),d0
    moveq.l #-1,d1
    bsr chooseblock
    tst.l g_hidupper(a5)
    beq.b .counted
    addq.w #1,g_nheads(a5)
.counted
    move.l d2,d1
    sub.l k_below(a5),d1
    subi.l #KICKBLOCK_SIZE,d1
    cmp.l d1,d0
    bne.b .free
    move.l #KICKBLOCK_SIZE,d1
    bsr takeable
    bra.b .done
.free
    moveq.l #-1,d0
.done
    movem.l (sp)+,d0-d2
    rts
;d0 = an address, d1 = bytes; d0 = -1 when reserve can take them: a live KickMem region holds them or no MemHeader covers them, which need no AllocAbs, or one free run holds them whole. Else 0.
takeable:
    movem.l d1-d4/a0-a1,-(sp)
    move.l d0,d3
    move.l d0,d4
    add.l d1,d4
    movea.l KickMemPtr(a6),a0
.list
    move.l a0,d0
    beq.b .notlive
    move.w MEMLIST_NUMENTRIES(a0),d2
    lea.l MEMLIST_ME(a0),a1
    bra.b .entryin
.entry
    move.l (a1)+,d0
    move.l (a1)+,d1
    cmp.l d0,d3
    blo.b .entryin
    add.l d0,d1
    cmp.l d1,d4
    bls.b .yes
.entryin
    dbra d2,.entry
    movea.l (a0),a0
    bra.b .list
.notlive
    move.l d3,d0
    move.l d4,d1
    sub.l d3,d1
    bsr covered
    beq.b .yes
    jsr _LVOForbid(a6)
    movea.l EXECMEMLIST(a6),a0
.head
    tst.l LN_SUCC(a0)
    beq.b .no
    cmp.l MH_LOWER(a0),d3
    blo.b .nexthead
    cmp.l MH_UPPER(a0),d4
    bls.b .runs
.nexthead
    movea.l LN_SUCC(a0),a0
    bra.b .head
.runs
    movea.l MH_FIRST(a0),a0
.run
    move.l a0,d0
    beq.b .no
    cmp.l d0,d3
    blo.b .nextrun
    add.l 4(a0),d0
    cmp.l d0,d4
    bls.b .permit
.nextrun
    movea.l (a0),a0
    bra.b .run
.permit
    jsr _LVOPermit(a6)
.yes
    moveq.l #-1,d0
    bra.b .done
.no
    jsr _LVOPermit(a6)
    moveq.l #0,d0
.done
    movem.l (sp)+,d1-d4/a0-a1
    tst.l d0
    rts
;d0 = an address, d1 = bytes, a0 = what it is, for the refusal; takes it out of the running system's free memory with AllocAbs, unless a live KickMem region already holds it or no MemHeader covers it.
;Only so the running system does not hand it out before the reset; afterwards the image is kept by its own ROM range table and the block by KickMemPtr.
reserve:
    movem.l d0-d4/a0-a2,-(sp)
    move.l d0,d3
    move.l d1,d4
    movea.l a0,a2
    movea.l KickMemPtr(a6),a0
.list
    move.l a0,d0
    beq.b .notlive
    move.w MEMLIST_NUMENTRIES(a0),d2
    lea.l MEMLIST_ME(a0),a1
    bra.b .entryin
.entry
    move.l (a1)+,d0
    move.l (a1)+,d1
    cmp.l d0,d3
    blo.b .entryin
    add.l d0,d1
    move.l d3,d0
    add.l d4,d0
    cmp.l d1,d0
    bls.b .live
.entryin
    dbra d2,.entry
    movea.l (a0),a0
    bra.b .list
;A real run writes over what the running kick holds there, so a dry run cannot lay it out.
.live
    tst.w o_dryrun(a5)
    beq.b .done
    lea.l g_args(a5),a1
    move.l a2,(a1)+
    move.l d3,(a1)+
    lea.l drylivemsg,a0
    bra refuseargs
.notlive
    move.l d3,d0
    move.l d4,d1
    bsr covered
    beq.b .done
    move.l d4,d0
    movea.l d3,a1
    jsr _LVOAllocAbs(a6)
    cmp.l d3,d0
    bne.b .owned
    move.l d3,d0
    move.l d4,d1
    bsr reserved
.done
    movem.l (sp)+,d0-d4/a0-a2
    rts
.owned
    lea.l g_args(a5),a1
    move.l d4,(a1)+
    move.l d3,(a1)+
    move.l a2,(a1)+
    move.l d0,(a1)+
    lea.l ownedmsg(pc),a0
    bra refuseargs
;k_regions and k_nregions = what KickMemPtr names: the block always, and the image too when it is in memory the motherboard decodes and the incoming exec can allocate it; adjacent ones merged; none when the block is on a board.
kickregions:
    movem.l d0-d3/a0,-(sp)
    clr.w k_nregions(a5)
    move.l k_block(a5),d0
    bsr earlyram
    beq .done
    lea.l k_regions(a5),a0
    move.l k_dest(a5),d0
    bsr earlyram
    beq.b .blockonly
    move.l k_dest(a5),d0
    move.l k_total(a5),d1
    bsr covered
    bne.b .named
    move.l k_dest(a5),d0
    add.l k_total(a5),d0
    cmpi.l #$200000,d0
    bhi.b .blockonly
    cmpi.l #36,k_version(a5)
    blo.b .blockonly
.named
    move.l k_dest(a5),d2
    move.l k_total(a5),d3
    move.l k_block(a5),d0
    move.l #KICKBLOCK_SIZE,d1
    cmp.l d0,d2
    blo.b .imagefirst
    move.l d0,(a0)+
    move.l d1,(a0)+
    move.l d2,(a0)+
    move.l d3,(a0)+
    bra.b .two
.imagefirst
    move.l d2,(a0)+
    move.l d3,(a0)+
    move.l d0,(a0)+
    move.l d1,(a0)+
.two
    move.w #2,k_nregions(a5)
    lea.l k_regions(a5),a0
    move.l (a0),d0
    add.l 4(a0),d0
    cmp.l 8(a0),d0
    bne.b .done
    move.l 12(a0),d0
    add.l d0,4(a0)
    move.w #1,k_nregions(a5)
    bra.b .done
.blockonly
    move.l k_block(a5),(a0)+
    move.l #KICKBLOCK_SIZE,(a0)+
    move.w #1,k_nregions(a5)
.done
    movem.l (sp)+,d0-d3/a0
    rts
;Writes k_regions as KickMemPtr's chain, one MemEntry per MemList, at the block's KICKBLOCK_MEMLIST; k_memlist = its head, or 0 with nothing to name.
writememlists:
    movem.l d0-d2/a0-a2,-(sp)
    clr.l k_memlist(a5)
    move.w k_nregions(a5),d2
    beq.b .done
    movea.l k_block(a5),a0
    lea.l KICKBLOCK_MEMLIST(a0),a0
    move.l a0,k_memlist(a5)
    lea.l k_regions(a5),a1
    subq.w #1,d2
.list
    lea.l MEMLIST_ENTRY(a0),a2
    tst.w d2
    bne.b .linked
    suba.l a2,a2
.linked
    move.l a2,(a0)+
    clr.l (a0)+
    move.b #NT_MEMORY,(a0)+
    clr.b (a0)+
    clr.l (a0)+
    move.w #1,(a0)+
    move.l (a1)+,(a0)+
    move.l (a1)+,(a0)+
    dbra d2,.list
.done
    movem.l (sp)+,d0-d2/a0-a2
    rts
;MEMTYPE's names, in MEMTYPES' order.
memtypenames:
    dc.w .t0-*
    dc.w .t1-*
    dc.w .t2-*
    dc.w .t3-*
    dc.w -1
.t0
    dc.b "FAST32",0
.t1
    dc.b "FAST",0
.t2
    dc.b "SLOW",0
.t3
    dc.b "CHIP",0
nowidemsg:
    dc.b "no memory region is %ldK wide, so there is nowhere to put the image and its block",10,0
nomemtypemsg:
    dc.b "no %s region is %ldK wide, so MEMTYPE %s cannot be honoured",10,0
unalignedmsg:
    dc.b "no region holds a %ldK image aligned to itself and kept clear of the top",10,0
takenmsg:
    dc.b "no free %ldK slot: the running system holds every aligned one in each region wide enough",10
    dc.b "an image or a table kept in RAM: holds memory a slot needs, where one read from a disk does not",10,0
passedmsg:
    dc.b "  passed over $%08lx..$%08lx: board $%04lx/$%02lx at $%08lx has no address when the kick stub looks for the image, its walk ending at board $%04lx/$%02lx",10,0
sizedpassedmsg:
    dc.b "  passed over $%08lx..$%08lx: it holds $%08lx, %s",10,0
sizedwhy:
    dc.b "a word the socket ROM's cold start writes when it sizes the memory at $C00000, which it does before it can reach an ExecBase on a board, as this one is",0
unreachedmsg:
    dc.b "no memory the kick stub can read at the reset holds a %ldK image",10,0
noblockmsg:
    dc.b "no chip or slow RAM wide enough for the kick block, and nowhere else answers when ColdCapture runs",10,0
noblockrunmsg:
    dc.b "no free run in $%08lx..$%08lx holds the 32K kick block",10,0
ownedmsg:
    dc.b "AllocAbs of $%lx at $%08lx for %s answered $%08lx: something already owns that memory",10,0
imagewhat:
    dc.b "the image",0
blockwhat:
    dc.b "the kick block",0
    even
