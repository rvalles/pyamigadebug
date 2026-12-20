;PREPARE, cli/softkick.py's runprepare: one boot with ExecBase in chip and MaxExtMem zeroed, so slow is free for an image; or with CHIP, a 1.x host's chip cut so an image fits above it. Either reboots at once.
prepareopts:
    dc.b OPT_SWITCH,0
    dc.w o_chip
    dc.b "CHIP",0
    even
    dc.b OPT_NUMBER,0
    dc.w o_block
    dc.b "BLOCK",0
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
    dc.b OPT_SWITCH,0
    dc.w o_stubdebug
    dc.b "STUBDEBUG",0
    even
    dc.b OPT_SWITCH,0
    dc.w o_dryrun
    dc.b "DRYRUN",0
    even
    dc.b 0
    even
runprepare:
    movem.l d2-d7/a2-a4,-(sp)
    bsr snapheads
    tst.w o_chip(a5)
    bne .chip
;The socket ROM's cold start runs the stub: 2.x and later rebuild ExecBase and size slow again once it returns, and 1.x rejects a 2.x ExecBase.
    bsr socketversion
    moveq.l #0,d1
    move.w LIB_VERSION(a6),d1
    cmpi.w #36,d0
    bhs.b .later
    cmpi.w #36,d1
    blo.b .both1x
.later
    lea.l g_args(a5),a1
    move.l d0,(a1)+
    move.l d1,(a1)+
    lea.l latermsg(pc),a0
    bra .nothingargs
.both1x
    move.l MaxExtMem(a6),d7
    bne.b .slow
    lea.l noextmsg(pc),a0
    bra .nothing
.slow
    move.l o_block(a5),d0
    tst.w o_blockgiven(a5)
    bne.b .blocked
    moveq.l #-1,d0
    moveq.l #3,d1
    bsr chooseblock
.blocked
    move.l d0,k_block(a5)
    move.l #KICKBLOCK_SIZE,d1
    lea.l blockwhat(pc),a0
    bsr reserve
    move.l k_block(a5),g_args(a5)
    lea.l prepblockmsg(pc),a0
    bsr printargs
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
    moveq.l #0,d3
    moveq.l #1,d4
    moveq.l #1,d5
    movem.l d0-d2,-(sp)
    bsr armstub
    movem.l (sp)+,d0-d2
    lea.l g_args(a5),a1
    move.l k_block(a5),(a1)+
    move.l d2,(a1)+
    move.l d1,(a1)+
    move.l d0,(a1)+
    move.l d7,(a1)+
    lea.l preparedmsg(pc),a0
    bsr printargs
    bra .reboot
;$80000 mirrors $0 with only 512K of chip, and is the hidden chip of a 1 MB host already cut.
.chip
    moveq.l #0,d0
    move.w LIB_VERSION(a6),d0
    cmpi.w #36,d0
    blo.b .old
    move.l d0,g_args(a5)
    lea.l sizesitselfmsg(pc),a0
    bra .nothingargs
.old
    move.l MaxLocMem(a6),d7
    move.l #$80000,d6
    cmp.l d6,d7
    bne.b .cut
    lea.l 0.w,a0
    movea.l d6,a1
    moveq.l #16/4-1,d0
.mirror
    cmpm.l (a0)+,(a1)+
    dbne d0,.mirror
    bne.b .cut
    move.l #$40000,d6
.cut
    cmp.l d6,d7
    bhi.b .above
    lea.l g_args(a5),a1
    move.l d7,(a1)+
    move.l d6,d0
    moveq.l #10,d1
    lsr.l d1,d0
    move.l d0,(a1)+
    lea.l nochipmsg(pc),a0
    bra .nothingargs
.above
;The next boot AllocAbs's every KickMem region, and one in the chip cut away is then in no MemHeader, so what it holds is lost: a kick's block, or a module
    cmpi.w #33,LIB_VERSION(a6)
    blo.b .kept
    movea.l KickMemPtr(a6),a0
.list
    move.l a0,d0
    beq.b .kept
    move.w MEMLIST_NUMENTRIES(a0),d2
    lea.l MEMLIST_ME(a0),a1
    bra.b .in
.entry
    move.l (a1)+,d0
    move.l (a1)+,d1
    add.l d0,d1
    cmp.l d7,d0
    bhs.b .in
    cmp.l d6,d1
    bhi.b .lost
.in
    dbra d2,.entry
    movea.l (a0),a0
    bra.b .list
.lost
    lea.l g_args(a5),a1
    move.l d0,(a1)+
    move.l d1,(a1)+
    move.l d6,(a1)+
    lea.l kickmemcutmsg(pc),a0
    bra refuseargs
.kept
    move.l d7,d0
    bsr markhiddenchip
    move.l d0,d5
    tst.w o_dryrun(a5)
    bne.b .unwritten
    jsr _LVODisable(a6)
    move.l d6,MaxLocMem(a6)
    bsr setsysvars
    jsr _LVOEnable(a6)
.unwritten
    lea.l g_args(a5),a1
    move.l d7,(a1)+
    move.l d6,(a1)+
    move.l d6,d0
    moveq.l #10,d1
    lsr.l d1,d0
    move.l d0,(a1)+
    move.l d6,d0
    subi.l #$1800,d0
    move.l d0,(a1)+
    move.l d6,(a1)+
    move.l d7,(a1)+
    lea.l cutmsg(pc),a0
    bsr printargs
    lea.l hidrecordedmsg(pc),a0
    move.l d5,g_args(a5)
    bne.b .record
    lea.l hidnotrecordedmsg(pc),a0
    move.l d7,g_args(a5)
.record
    bsr printargs
    lea.l lastsmsg(pc),a0
    bsr puts
.reboot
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
.nothingargs
    bsr printargs
    bra.b .warn
.nothing
    bsr puts
.warn
    movem.l (sp)+,d2-d7/a2-a4
    moveq.l #RETURN_WARN,d0
    rts
;d0 = the chip top a CHIP prepare hides; d0 = where its record went, under that old top, or 0 when there is no record for that top or its memory is taken. Written while the host still owns it; the AllocAbs keeps everything else off it until the reset.
markhiddenchip:
    movem.l d1-d2/a0-a1,-(sp)
    move.l d0,d2
    lea.l hiddencuts(pc),a0
.top
    move.l (a0)+,d0
    beq.b .none
    addq.l #4,a0
    cmp.l d0,d2
    bne.b .top
    move.l d2,d1
    subi.l #STACKMARGIN,d1
    movea.l d1,a1
    moveq.l #16,d0
    jsr _LVOAllocAbs(a6)
    move.l d2,d1
    subi.l #STACKMARGIN,d1
    cmp.l d1,d0
    bne.b .none
    movea.l d0,a1
    tst.w o_dryrun(a5)
    beq.b .write
;A dry run takes the record's room only to see that it is free: a record left in memory it gives back would mislead a later KICK.
    moveq.l #16,d1
    bsr reserved
    bra.b .done
.write
    move.l #HIDDENCHIPMAGIC,(a1)+
    move.l d2,(a1)+
    move.l d2,d1
    not.l d1
    move.l d1,(a1)+
    clr.l (a1)
    bra.b .done
.none
    moveq.l #0,d0
.done
    movem.l (sp)+,d1-d2/a0-a1
    rts
noextmsg:
    dc.b "MaxExtMem is already zero: this machine has no external memory to take away, so a prepare boot would change nothing",10,0
latermsg:
    dc.b "the socket ROM is v%ld and exec v%ld: a 2.x or later cold start sizes slow RAM itself once ColdCapture returns, so a prepare boot would change nothing; nothing armed, no reboot",10,0
prepblockmsg:
    dc.b "  kick block at $%08lx, in chip because slow is what is being taken away",10,0
preparedmsg:
    dc.b "armed: ColdCapture $%08lx, escape $%02lx for %ld counts, two a frame, at serper %ld",10
    dc.b "  the next reset moves ExecBase into chip and zeroes MaxExtMem, which is $%lx now, and hands the machine straight back to the ROM",10
    dc.b "  ONE BOOT ONLY: the ROM clears ColdCapture before calling the stub, so the boot after that is an ordinary one and the memory comes back",10,0
sizesitselfmsg:
    dc.b "exec is v%ld, which sizes chip itself on every boot whatever MaxLocMem it is handed, so CHIP would change nothing; a 512K image goes at $80000 here without a prepare",10,0
kickmemcutmsg:
    dc.b "the kick memory $%lx..$%lx lies in the chip above $%lx that CHIP would hide, so the next boot could not keep it and would lose the kick or module it holds: UNKICK first.",10,0
nochipmsg:
    dc.b "MaxLocMem is $%lx: there is no chip above %ldK to cut, so CHIP would change nothing",10,0
cutmsg:
    dc.b "MaxLocMem cut from $%lx to $%lx and ExecBase's checksum refitted",10
    dc.b "  the host comes back with %ldK of chip, its stack at $%lx, and $%lx..$%lx in no MemHeader",10,0
hidrecordedmsg:
    dc.b "  recorded at $%lx, so KICK finds that chip and puts the image at its top",10,0
hidnotrecordedmsg:
    dc.b "  NOT recorded (no record for a top of $%lx, or that memory is taken), so KICK needs DEST and BLOCK by hand",10,0
lastsmsg:
    dc.b "  it lasts as long as this ExecBase does: UNKICK, a hard reboot or a power-off gives the chip back",10,0
    even
