;UNKICK, the host's disarm: both captures and the Kick triple cleared, and ExecBase's checksum left wrong so the next reset rebuilds it with nothing of the kick in it.
rununkick:
    move.l d2,-(sp)
    bsr armed
    move.l d0,d2
    jsr _LVODisable(a6)
    clr.l ColdCapture(a6)
    clr.l CoolCapture(a6)
    clr.l KickMemPtr(a6)
    clr.l KickTagPtr(a6)
    clr.l KickCheckSum(a6)
    bsr spoilsysvars
    jsr _LVOEnable(a6)
    lea.l wasclearmsg(pc),a0
    tst.l d2
    beq.b .said
    move.l d2,g_args(a5)
    lea.l nowclearmsg(pc),a0
.said
    bsr printargs
    lea.l unkickmsg(pc),a0
    bsr puts
;Nothing of ours runs at the next reset, so where the socket has a cold-boot flag it is what turns off an MMU the running system leaves on.
    bsr coldbootflag
    beq.b .warm
    bset.b #7,GARYCOLDBOOT
    lea.l coldsetmsg(pc),a0
    btst.b #7,GARYCOLDBOOT
    bne.b .cold
    lea.l coldnotmsg(pc),a0
.cold
    bsr puts
.warm
    move.l (sp)+,d2
    moveq.l #0,d0
    rts
MEMPATTERN equ $a55a3cc3
;RESTOREMEM, the host's restore: the boards the running kick recorded, put back in the memory list truncated clear of the image, the block and an exec placed apart, unless one is there already.
runrestore:
    movem.l d2-d7/a2-a4,-(sp)
    clr.l -(sp) ;boards left out, which make it a WARN so a script can tell
    bsr findstub
    move.l a0,d0
    bne.b .block
    lea.l nostubmsg(pc),a0
    bra refuse0
.block
    movea.l a0,a4
    lea.l KICKBLOCK_BOARDS(a4),a2
    cmpi.l #KICKBOARD_MAGIC,(a2)
    beq.b .table
    move.l a2,g_args(a5)
    lea.l notablemsg(pc),a0
    lea.l g_args(a5),a1
    bra refuse
.table
    bsr snapheads
    move.l COLDKICK_OFF_BASE(a4),d5
    move.l COLDKICK_OFF_SIZE(a4),d6
    add.l d5,d6
    move.w KICKBOARD_COUNT(a2),d7
    lea.l KICKBOARD_FIRST(a2),a2
    bra .boardin
.board
    move.l KICKBOARD_BASE(a2),d2
    move.l d2,d3
    add.l KICKBOARD_SIZE(a2),d3
    move.l d3,d4
    lea.l g_heads(a5),a3
    move.w g_nheads(a5),d0
    bra.b .headin
.head
    cmp.l HD_LOWER(a3),d3
    bls.b .nexthead
    cmp.l HD_UPPER(a3),d2
    blo.b .present
.nexthead
    lea.l HD_SIZE(a3),a3
.headin
    dbra d0,.head
    cmp.l d6,d2
    bhs.b .image
    cmp.l d5,d3
    bls.b .image
    move.l d5,d3
.image
    move.l a4,d0
    addi.l #KICKBLOCK_SIZE,d0
    cmp.l d0,d2
    bhs.b .pastblock
    cmp.l a4,d3
    bls.b .pastblock
    move.l a4,d3
.pastblock
    move.l COLDKICK_OFF_EXEC(a4),d0
    add.l COLDKICK_OFF_EXECSIZE(a4),d0
    cmp.l d0,d2
    bhs.b .clear
    cmp.l COLDKICK_OFF_EXEC(a4),d3
    bls.b .clear
    move.l COLDKICK_OFF_EXEC(a4),d3
.clear
    move.l d3,d0
    sub.l d2,d0
    cmpi.l #MEMHEADER_SIZE,d0
    bls .skipped
;kickresident.S's test: a board nothing gave an address reads the floating bus, and a header laid there ends the next walk of the memory list for ever.
;The complement goes in beside the pattern so that a bus which only remembers what was last driven cannot hand the pattern back.
    movea.l d2,a0
    move.l #MEMPATTERN,d0
    move.l d0,(a0)
    not.l d0
    move.l d0,4(a0)
    not.l d0
    cmp.l (a0),d0
    bne .silent
    move.l d3,d0
    sub.l d2,d0
    moveq.l #0,d1
    move.w KICKBOARD_ATTRIBUTES(a2),d1
    move.l d2,-(sp)
    move.w KICKBOARD_PRI(a2),d2
    ext.l d2
    movea.l (sp),a0
    lea.l KICKBOARD_NAME(a2),a1
    jsr _LVOAddMemList(a6)
    move.l (sp)+,d2
    lea.l g_args(a5),a1
    move.l d2,(a1)+
    move.l d3,(a1)+
    move.w KICKBOARD_PRI(a2),d0
    ext.l d0
    move.l d0,(a1)+
    moveq.l #0,d0
    move.w KICKBOARD_ATTRIBUTES(a2),d0
    move.l d0,(a1)+
    pea.l KICKBOARD_NAME(a2)
    move.l (sp)+,(a1)+
    move.l d4,(a1)+
    lea.l readdedmsg(pc),a0
    cmp.l d4,d3
    beq.b .whole
    lea.l truncatedmsg(pc),a0
.whole
    bsr printargs
    bra.b .next
.present
    move.l d2,g_args(a5)
    move.l d4,g_args+4(a5)
    lea.l presentmsg(pc),a0
    bsr printargs
    bra.b .next
.skipped
    move.l d2,g_args(a5)
    lea.l skippedmsg(pc),a0
    bsr printargs
    bra.b .next
.silent
    move.l d2,g_args(a5)
    move.l d4,g_args+4(a5)
    lea.l silentmsg(pc),a0
    bsr printargs
    addq.l #1,(sp)
.next
    lea.l KICKBOARD_ENTRY(a2),a2
.boardin
    dbra d7,.board
    bsr snapheads
    lea.l g_heads(a5),a2
    move.w g_nheads(a5),d2
    bra.b .listin
.list
    lea.l g_args(a5),a1
    move.l HD_LOWER(a2),(a1)+
    move.l HD_UPPER(a2),(a1)+
    move.l HD_FREE(a2),(a1)+
    lea.l memorynowmsg(pc),a0
    bsr printargs
    lea.l HD_SIZE(a2),a2
.listin
    dbra d2,.list
    move.l (sp)+,d0
    beq.b .allin
    moveq.l #RETURN_WARN,d0
.allin
    movem.l (sp)+,d2-d7/a2-a4
    rts
wasclearmsg:
    dc.b "ColdCapture was already clear.",10,0
nowclearmsg:
    dc.b "ColdCapture was $%08lx and is now clear.",10,0
unkickmsg:
    dc.b "The Kick triple is cleared too, and ExecBase's checksum is deliberately wrong so the ROM rebuilds it. A kick that has already booted leaves its resident registered even with ColdCapture gone, so clearing the vector alone is not enough.",10,0
coldsetmsg:
    dc.b "The cold-boot flag at $DE0002 is set, so this socket ROM takes the next reset as a cold boot: it drops ExecBase, and an A3000's turns off a 68030's MMU, which a reset out of AROS leaves on.",10,0
coldnotmsg:
    dc.b "This socket ROM tests the cold-boot flag at $DE0002, but the flag reads back clear after being set. A reset out of AROS on a 68030 leaves its MMU on, and this ROM then does not come up without a power cycle.",10,0
nostubmsg:
    dc.b "no kick stub below the running kickstart, so there is no board table to restore from.",10,0
notablemsg:
    dc.b "no board table at $%08lx; this page was not written by a kick.",10,0
presentmsg:
    dc.b "left $%08lx..$%08lx alone: it is already in the memory list, and adding it again would hand its memory out twice",10,0
readdedmsg:
    dc.b "re-added $%08lx..$%08lx pri %ld attributes $%04lx '%s'",10,0
truncatedmsg:
    dc.b "re-added $%08lx..$%08lx pri %ld attributes $%04lx '%s'   (truncated from $%08lx to clear the image)",10,0
skippedmsg:
    dc.b "skipped $%08lx: nothing left of it once the image is cleared",10,0
silentmsg:
    dc.b "left $%08lx..$%08lx out: nothing answers at its base, so no board has that address now, and a header laid there would break the memory list",10,0
memorynowmsg:
    dc.b "  memory now $%08lx..$%08lx free $%lx",10,0
    even
