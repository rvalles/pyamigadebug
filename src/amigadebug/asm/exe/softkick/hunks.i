;A hunk ROM such as AROS's aros.rom, laid out and relocated from memory as hunkfile.parse and flatten do: one contiguous image, each hunk aligned to 4, BSS zeroed.
;The reader: a2 = the file, d7 = its size, d6 = where it is; every read past the end is refused, so a truncated file can name nothing outside itself.
hlong:
    move.l d6,d0
    addq.l #4,d0
    cmp.l d7,d0
    bhi.b htrunc
    move.l 0(a2,d6.l),d0
    addq.l #4,d6
    rts
hword:
    move.l d6,d0
    addq.l #2,d0
    cmp.l d7,d0
    bhi.b htrunc
    moveq.l #0,d0
    move.w 0(a2,d6.l),d0
    addq.l #2,d6
    rts
;d0 = longwords to step over.
hskiplongs:
    cmp.l d7,d0
    bhi.b htrunc
    lsl.l #2,d0
;d0 = bytes to step over.
hskip:
    add.l d0,d6
    bcs.b htrunc
    cmp.l d7,d6
    bhi.b htrunc
    rts
;A HUNK_NAME's one name: a count of longwords and that many longwords, with no terminator.
hname:
    bsr.b hlong
    andi.l #SIZEMASK,d0
    bra.b hskiplongs
;The header's zero-terminated list of resident library names, each a count of longwords and that many longwords.
hstrings:
    bsr.b hlong
    tst.l d0
    beq.b .done
    andi.l #SIZEMASK,d0
    bsr.b hskiplongs
    bra.b hstrings
.done
    rts
htrunc:
    lea.l g_args(a5),a1
    move.l o_pos(a5),(a1)+
    move.l d6,(a1)+
    lea.l htruncmsg(pc),a0
    bra refuseargs
;a0 = a hunk file in memory, d0 = its size; g_hunks and g_nhunks = its hunks, g_nrelocs their relocations, d0 = the bytes they take laid out.
;A hunk's size is the header's, as LoadSeg allocates it: a linker makes it larger than the bytes that follow for BSS merged into the hunk.
hunkscan:
    movem.l d1-d7/a0-a3,-(sp)
    movea.l a0,a2
    move.l d0,d7
    moveq.l #0,d6
    clr.l g_nrelocs(a5)
    bsr hlong
    bsr hstrings
    bsr hlong
    move.l d0,d3
    bsr hlong
    move.l d0,d4
    bsr hlong
    tst.l d3
    beq.b .range
    cmp.l d4,d0
    blo.b .range
    cmp.l d3,d0
    blo.b .ranged
.range
    lea.l g_args(a5),a1
    move.l o_pos(a5),(a1)+
    move.l d3,(a1)+
    move.l d4,(a1)+
    move.l d0,(a1)+
    lea.l hrangemsg(pc),a0
    bra refuseargs
.ranged
    sub.l d4,d0
    addq.l #1,d0
    cmpi.l #MAXHUNKS,d0
    bls.b .counted
    lea.l g_args(a5),a1
    move.l o_pos(a5),(a1)+
    move.l d0,(a1)+
    lea.l hmanymsg(pc),a0
    bra refuseargs
.counted
    move.w d0,g_nhunks(a5)
    move.w d0,d5
    subq.w #1,d5
    lea.l g_hunks(a5),a3
.size
    bsr hlong
    move.l d0,d1
    lsl.l #2,d1
    move.l d1,HK_SIZE(a3)
    move.l d0,d1
    andi.l #$C0000000,d1
    cmpi.l #$C0000000,d1
    bne.b .bits
    bsr hlong
    bra.b .flags
.bits
    moveq.l #0,d1
    btst.l #30,d0
    beq.b .notchip
    moveq.l #MEMF_CHIP,d1
.notchip
    btst.l #31,d0
    beq.b .notfast
    ori.l #MEMF_FAST,d1
.notfast
    move.l d1,d0
.flags
    move.l d0,HK_FLAGS(a3)
    lea.l HK_SIZEOF(a3),a3
    dbra d5,.size
    lea.l g_hunks(a5),a3
    move.w g_nhunks(a5),d5
    subq.w #1,d5
    moveq.l #0,d3
.hunk
    bsr hlong
    andi.l #SIZEMASK,d0
    cmpi.l #HUNK_NAME,d0
    bne.b .notname
    bsr hname
    bra.b .hunk
.notname
    cmpi.l #HUNK_END,d0
    beq.b .hunk
    cmpi.l #HUNK_DEBUG,d0
    beq.b .lead
    cmpi.l #HUNK_SYMBOL,d0
    bne.b .kind
.lead
    bsr hlong
    bsr hskiplongs
    bra.b .hunk
.kind
    cmpi.l #HUNK_CODE,d0
    blo.b .badkind
    cmpi.l #HUNK_BSS,d0
    bls.b .known
.badkind
    lea.l g_args(a5),a1
    move.l o_pos(a5),(a1)+
    move.l d6,d1
    subq.l #4,d1
    move.l d1,(a1)+
    move.l d0,(a1)+
    lea.l hkindmsg(pc),a0
    bra refuseargs
.known
    move.w d0,HK_TYPE(a3)
    move.l d0,d4
    bsr hlong
    move.l d0,d1
    andi.l #$C0000000,d1
    cmpi.l #$C0000000,d1
    bne.b .length
    move.l d0,d1
    bsr hlong
    move.l d1,d0
.length
    andi.l #SIZEMASK,d0
    lsl.l #2,d0
    cmp.l HK_SIZE(a3),d0
    bls.b .room
    move.l d0,HK_SIZE(a3)
.room
    add.l HK_SIZE(a3),d3
    bcs htrunc
    move.l d6,HK_DATA(a3)
    clr.l HK_DATALEN(a3)
    cmpi.w #HUNK_BSS,d4
    beq.b .bss
    move.l d0,HK_DATALEN(a3)
    bsr hskip
.bss
    move.l d6,HK_BLOCKS(a3)
.block
    bsr hlong
    andi.l #SIZEMASK,d0
    cmpi.l #HUNK_END,d0
    beq .ended
    cmpi.l #HUNK_RELOC32,d0
    beq.b .r32
;In a load file 1015 is the short form too: V37's LoadSeg took it for that, and files meant to load under V37 are written with it.
    cmpi.l #HUNK_DREL32,d0
    beq.b .r16
    cmpi.l #HUNK_RELOC32SHORT,d0
    beq.b .r16
    cmpi.l #HUNK_SYMBOL,d0
    beq.b .symbol
    cmpi.l #HUNK_DEBUG,d0
    beq.b .debug
    cmpi.l #HUNK_NAME,d0
    beq.b .name
    lea.l g_args(a5),a1
    move.l o_pos(a5),(a1)+
    move.l d0,(a1)+
    move.l d6,d1
    subq.l #4,d1
    move.l d1,(a1)+
    lea.l hblockmsg(pc),a0
    bra refuseargs
.r32
    bsr hlong
    tst.l d0
    beq.b .block
    add.l d0,g_nrelocs(a5)
    move.l d0,d1
    bsr hlong
    move.l d1,d0
    bsr hskiplongs
    bra.b .r32
.r16
    move.l d6,d4
.r16next
    bsr hword
    tst.l d0
    beq.b .r16end
    add.l d0,g_nrelocs(a5)
    move.l d0,d1
    bsr hword
    move.l d1,d0
    add.l d0,d0
    bsr hskip
    bra.b .r16next
.r16end
    move.l d6,d0
    sub.l d4,d0
    andi.w #2,d0
    beq .block
    bsr hword
    bra .block
.symbol
    bsr hlong
    tst.l d0
    beq .block
    andi.l #SIZEMASK,d0
    addq.l #1,d0
    bsr hskiplongs
    bra.b .symbol
.debug
    bsr hlong
    bsr hskiplongs
    bra .block
.name
    bsr hname
    bra .block
.ended
    lea.l HK_SIZEOF(a3),a3
    dbra d5,.hunk
    move.l d3,d0
    movem.l (sp)+,d1-d7/a0-a3
    rts
;a0 = the image's buffer, d0 = the address it is for, d1 = its slot's bytes; the hunks hunkscan found laid out there and relocated, the rest of the slot zeroed.
hunkflatten:
    movem.l d0-d7/a0-a4,-(sp)
    movea.l a0,a4
    move.l d0,d4
    move.l d1,d0
    lsr.l #2,d0
    bra.b .clearin
.clear
    clr.l (a0)+
.clearin
    subq.l #1,d0
    bpl.b .clear
    lea.l g_hunks(a5),a3
    move.w g_nhunks(a5),d5
    subq.w #1,d5
    move.l d4,d0
.address
    move.l d0,HK_ADDR(a3)
    add.l HK_SIZE(a3),d0
    lea.l HK_SIZEOF(a3),a3
    dbra d5,.address
    lea.l g_hunks(a5),a3
    move.w g_nhunks(a5),d5
    subq.w #1,d5
.copy
    move.l HK_DATALEN(a3),d0
    beq.b .nodata
    movea.l k_src+SR_MEM(a5),a0
    adda.l HK_DATA(a3),a0
    movea.l a4,a1
    adda.l HK_ADDR(a3),a1
    suba.l d4,a1
    jsr _LVOCopyMem(a6)
.nodata
    lea.l HK_SIZEOF(a3),a3
    dbra d5,.copy
    movea.l k_src+SR_MEM(a5),a2
    move.l k_src+SR_SIZE(a5),d7
    lea.l g_hunks(a5),a3
    moveq.l #0,d5
.hunk
    move.l HK_BLOCKS(a3),d6
    movea.l a4,a1
    adda.l HK_ADDR(a3),a1
    suba.l d4,a1
.block
    bsr hlong
    andi.l #SIZEMASK,d0
    cmpi.l #HUNK_END,d0
    beq .ended
    cmpi.l #HUNK_RELOC32,d0
    beq.b .r32
;In a load file 1015 is the short form too: V37's LoadSeg took it for that, and files meant to load under V37 are written with it.
    cmpi.l #HUNK_DREL32,d0
    beq.b .r16
    cmpi.l #HUNK_RELOC32SHORT,d0
    beq.b .r16
    cmpi.l #HUNK_SYMBOL,d0
    beq .symbol
    cmpi.l #HUNK_NAME,d0
    beq .name
    bsr hlong
    bsr hskiplongs
    bra.b .block
.r32
    bsr hlong
    move.l d0,d3
    beq.b .block
    bsr hlong
    bsr .target
.r32site
    bsr hlong
    bsr .apply
    subq.l #1,d3
    bne.b .r32site
    bra.b .r32
.r16
    move.l d6,-(sp)
.r16next
    bsr hword
    move.l d0,d3
    beq.b .r16end
    bsr hword
    bsr .target
.r16site
    bsr hword
    bsr .apply
    subq.l #1,d3
    bne.b .r16site
    bra.b .r16next
.r16end
    move.l d6,d0
    sub.l (sp)+,d0
    andi.w #2,d0
    beq .block
    bsr hword
    bra .block
.symbol
    bsr hlong
    tst.l d0
    beq .block
    andi.l #SIZEMASK,d0
    addq.l #1,d0
    bsr hskiplongs
    bra.b .symbol
.name
    bsr hname
    bra .block
.ended
    lea.l HK_SIZEOF(a3),a3
    addq.w #1,d5
    cmp.w g_nhunks(a5),d5
    blo .hunk
    movem.l (sp)+,d0-d7/a0-a4
    rts
;d0 = a hunk number; d2 = where that hunk was laid out.
.target
    moveq.l #0,d1
    move.w g_nhunks(a5),d1
    cmp.l d1,d0
    bhs.b .badtarget
    mulu.w #HK_SIZEOF,d0
    lea.l g_hunks(a5),a0
    move.l HK_ADDR(a0,d0.l),d2
    rts
.badtarget
    lea.l g_args(a5),a1
    move.l o_pos(a5),(a1)+
    move.l d5,(a1)+
    move.l d0,(a1)+
    lea.l htargetmsg(pc),a0
    bra refuseargs
;d0 = an offset in this hunk, a1 = its bytes, d2 = the target's address; the longword there moved by it.
.apply
    btst.l #0,d0
    bne.b .odd
    move.l d0,d1
    addq.l #4,d1
    cmp.l HK_SIZE(a3),d1
    bhi.b .past
    add.l d2,0(a1,d0.l)
    rts
.odd
    lea.l g_args(a5),a1
    move.l o_pos(a5),(a1)+
    move.l d5,(a1)+
    move.l d0,(a1)+
    lea.l hoddmsg(pc),a0
    bra refuseargs
.past
    lea.l g_args(a5),a1
    move.l o_pos(a5),(a1)+
    move.l d5,(a1)+
    move.l d0,(a1)+
    move.l HK_SIZE(a3),(a1)+
    lea.l hpastmsg(pc),a0
    bra refuseargs
;g_kicktags and g_nkicktags = the RomTags of the MEMF_KICK hunks, which AROSBootstrap would hand the image; k_checked = where the last hunk that is not BSS ends.
;BSS is working memory every boot writes, so the check stops before it: AROS's stack was the only hunk a first boot changed.
hunktags:
    movem.l d0-d5/a0-a3,-(sp)
    clr.w g_nkicktags(a5)
    clr.l k_checked(a5)
    lea.l g_kicktags(a5),a2
    lea.l g_hunks(a5),a3
    move.w g_nhunks(a5),d5
    subq.w #1,d5
.hunk
    move.l HK_ADDR(a3),d4
    cmpi.w #HUNK_BSS,HK_TYPE(a3)
    beq.b .bss
    move.l d4,d0
    sub.l k_dest(a5),d0
    add.l HK_DATALEN(a3),d0
    cmp.l k_checked(a5),d0
    bls.b .bss
    move.l d0,k_checked(a5)
.bss
    move.l HK_FLAGS(a3),d0
    andi.l #MEMF_KICK,d0
    beq.b .next
    movea.l k_buf(a5),a0
    adda.l d4,a0
    suba.l k_dest(a5),a0
    move.l HK_SIZE(a3),d3
    subi.l #26,d3
    ble.b .next
    moveq.l #0,d2
.scan
    cmpi.w #RTC_MATCHWORD,0(a0,d2.l)
    bne.b .notag
    move.l d4,d0
    add.l d2,d0
    cmp.l 2(a0,d2.l),d0
    bne.b .notag
    cmpi.w #MAXKICKTAGS,g_nkicktags(a5)
    bhs.b .full
    move.l d0,(a2)+
    addq.w #1,g_nkicktags(a5)
.notag
    addq.l #2,d2
    cmp.l d3,d2
    blo.b .scan
.next
    lea.l HK_SIZEOF(a3),a3
    dbra d5,.hunk
    movem.l (sp)+,d0-d5/a0-a3
    rts
.full
    lea.l g_args(a5),a1
    move.l o_pos(a5),(a1)+
    move.l #MAXKICKTAGS,(a1)+
    lea.l hfullmsg(pc),a0
    bra refuseargs
htruncmsg:
    dc.b "%s ends inside a block at $%lx",10,0
hrangemsg:
    dc.b "%s: the header claims %ld hunks numbered %ld..%ld, which is not a range this file can hold",10,0
hmanymsg:
    dc.b "%s has %ld hunks, and softkick lays out at most 16",10,0
hkindmsg:
    dc.b "%s: expected HUNK_CODE, HUNK_DATA or HUNK_BSS at $%lx, found %ld",10,0
hblockmsg:
    dc.b "%s: unsupported block %ld at $%lx; only code, data, bss and 32-bit relocations are handled",10,0
htargetmsg:
    dc.b "%s: hunk %ld relocates against hunk %ld, which this file does not have",10,0
hoddmsg:
    dc.b "%s: hunk %ld has a relocation at the odd offset $%lx, which a 68000 cannot write",10,0
hpastmsg:
    dc.b "%s: hunk %ld has a relocation at $%lx, past its own $%lx bytes",10,0
hfullmsg:
    dc.b "%s's MEMF_KICK hunks hold more RomTags than the %ld the kick block's KickTagPtr array has room for",10,0
    even
