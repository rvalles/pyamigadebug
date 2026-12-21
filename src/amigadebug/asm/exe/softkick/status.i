;STATUS: what `amigadebug softkick status` reports, read here rather than through a debugger. Ported from cli/softkick.py's runstatus and _report.
runstatus:
    movem.l d2-d7/a2-a4,-(sp)
    bsr snapheads
    bsr report
;A Blizzard's MapROM puts its RAM behind the ROM window, which report's line names as the ROM.
    bsr findmap
    tst.l d0
    beq.b .unseen
    lea.l g_args(a5),a1
    move.l d0,(a1)+
    addi.l #KICKWINDOW,d0
    move.l d0,(a1)+
    lea.l statusmapmsg(pc),a0
    bsr printargs
    bra.b .nomaprom
;3.2's mmu.library maps the RAM above the memory list away from its own address, so where the MMU translates a board's copy reads as something else there.
.unseen
    tst.l d1
    beq.b .nomaprom
    bsr mmukind
    cmpi.w #KICKMMU_68030,d0
    bne.b .nomaprom
    bsr translates
    tst.l d0
    beq.b .nomaprom
    bsr readtc
    tst.l d0
    bpl.b .nomaprom
    move.l d0,g_args(a5)
    lea.l statusmaptcmsg(pc),a0
    bsr printargs
.nomaprom
    cmpi.l #COLDKICK_TRAILMAGIC,COLDKICK_TRAIL.w
    bne.b .notrail
    lea.l g_args(a5),a1
    moveq.l #0,d0
    move.w COLDKICK_TRAIL+COLDKICK_TRAIL_STEP.w,d0
    move.l d0,d2
    lea.l coldstep(pc),a0
    bsr pickname
    lea.l g_args(a5),a1
    move.l #COLDKICK_TRAIL,(a1)+
    move.l a0,(a1)+
    moveq.l #0,d0
    move.w COLDKICK_TRAIL+COLDKICK_TRAIL_BOOTS.w,d0
    move.l d0,(a1)+
    move.w COLDKICK_TRAIL+COLDKICK_TRAIL_ATTEMPTS.w,d0
    move.l d0,(a1)+
    move.l COLDKICK_TRAIL+COLDKICK_TRAIL_BASE.w,(a1)+
    move.l COLDKICK_TRAIL+COLDKICK_TRAIL_HEAD.w,(a1)+
    lea.l trailmsg(pc),a0
    bsr printargs
.notrail
    bsr tripleinfo
    bsr findstub
    move.l a0,d0
    beq.b .nomodules
    lea.l KICKBLOCK_MODULES(a0),a2
    lea.l KICKBLOCK_FREE(a0),a3
.module
    cmpa.l a3,a2
    bhs.b .nomodules
    move.l (a2)+,d2
    beq.b .nomodules
    move.l (a2)+,d3
    lea.l g_args(a5),a1
    move.l d2,(a1)+
    add.l d2,d3
    move.l d3,(a1)+
    lea.l modulemsg(pc),a0
    bsr printargs
    bra.b .module
.nomodules
    lea.l g_heads(a5),a2
    move.w g_nheads(a5),d2
    bra.b .headin
.head
    lea.l g_args(a5),a1
    move.l HD_LOWER(a2),(a1)+
    move.l HD_UPPER(a2),(a1)+
    moveq.l #0,d0
    move.w HD_ATTRIBUTES(a2),d0
    move.l d0,(a1)+
    move.l HD_FREE(a2),(a1)+
    lea.l memorymsg(pc),a0
    bsr printargs
    lea.l HD_SIZE(a2),a2
.headin
    dbra d2,.head
    movem.l (sp)+,d2-d7/a2-a4
    moveq.l #0,d0
    rts
;Fills nothing itself: a0 = the format, with the arguments already in g_args.
printargs:
    lea.l g_args(a5),a1
    bra print
;_report: where the running kickstart lives, ColdCapture, and what the last kick attempt left in its stub.
report:
    movem.l d2-d7/a2-a4,-(sp)
    bsr runningimage
    move.l d0,d2
    move.l d1,d3
    cmpi.l #$1000000,d2
    bhs.b .ram
    lea.l romplace(pc),a2
    cmpi.l #$F80000,d2
    bhs.b .placed
    lea.l flashplace(pc),a2
    cmpi.l #$E00000,d2
    blo.b .ram
    cmpi.l #$E80000,d2
    blo.b .placed
    cmpi.l #$F00000,d2
    bhs.b .placed
.ram
    lea.l ramplace(pc),a2
    tst.l g_mapped(a5)
    beq.b .unmapped
    lea.l mappedplace(pc),a2
    bra.b .placed
.unmapped
    bsr findstub
    beq.b .placed
    movea.l COLDKICK_OFF_BASE(a0),a1
    lea.l KICKMMU_ENTRY(a1),a0
    cmpa.l 4(a1),a0
    bne.b .placed
    lea.l protectedplace(pc),a2
.placed
    lea.l g_args(a5),a1
    move.l d2,(a1)+
    lea.l runningnosize(pc),a0
    tst.l d3
    beq.b .nosize
    moveq.l #10,d0
    lsr.l d0,d3
    move.l d3,(a1)+
    lea.l runningmsg(pc),a0
.nosize
    move.l a2,(a1)+
    bsr printargs
    bsr armed
    move.l d0,d2
    move.l d1,d3
    tst.l d2
    bne.b .vector
    lea.l clearmsg(pc),a0
    bsr puts
    bra .attempt
.vector
    movea.l d2,a0
    suba.w #KICKGUARD_OFF_CAPTURE,a0
    bsr guardinfo
    beq.b .notguard
    movea.l a0,a2
    lea.l g_args(a5),a1
    move.l d2,(a1)+
    move.l a2,(a1)+
    moveq.l #0,d0
    move.w KICKGUARD_OFF_COUNT(a2),d0
    move.l d0,(a1)+
    move.w KICKGUARD_OFF_METHOD(a2),d0
    bsr checkname
    move.l a0,g_args+12(a5)
    lea.l guardvectormsg(pc),a0
    bsr printargs
    bra.b .attempt
.notguard
    tst.l d3
    bne.b .ours
    move.l d2,g_args(a5)
    lea.l notoursmsg(pc),a0
    bsr printargs
    bsr setpatchnote
    bra.b .attempt
.ours
    movea.l d3,a2
    lea.l g_args(a5),a1
    move.l d2,(a1)+
    move.l COLDKICK_OFF_SIZE(a2),d0
    tst.l COLDKICK_OFF_EXEC(a2)
    beq.b .span
    move.l COLDKICK_OFF_SPAN(a2),d0
.span
    moveq.l #10,d1
    lsr.l d1,d0
    move.l d0,(a1)+
    move.l COLDKICK_OFF_BASE(a2),(a1)+
    moveq.l #0,d0
    move.b COLDKICK_OFF_ESCAPE+1(a2),d0
    move.l d0,(a1)+
    move.w COLDKICK_OFF_FRAMES(a2),d0
    move.l d0,(a1)+
    move.w COLDKICK_OFF_SERPER(a2),d0
    move.l d0,(a1)+
    lea.l armedmsg(pc),a0
    bsr printargs
.attempt
    bsr updatewarning
    bsr findstub
    move.l a0,d0
    beq .reported
    movea.l a0,a4
    moveq.l #0,d0
    move.w COLDKICK_OFF_PROGRESS(a4),d0
    move.l d0,d7
    lea.l coldprogress(pc),a0
    bsr pickname
    lea.l g_args(a5),a1
    move.l a4,(a1)+
    move.l a0,(a1)+
    moveq.l #0,d0
    move.w COLDKICK_OFF_BOOTS(a4),d0
    move.l d0,(a1)+
    move.w COLDKICK_OFF_ATTEMPTS(a4),d0
    move.l d0,(a1)+
    move.w COLDKICK_OFF_METHOD(a4),d0
    move.l a1,-(sp)
    bsr checkname
    movea.l (sp)+,a1
    move.l a0,(a1)+
    moveq.l #0,d0
    move.w COLDKICK_OFF_RETRIES(a4),d0
    addq.l #1,d0
    move.l d0,(a1)+
    move.l COLDKICK_OFF_SYSBASE(a4),d0
    move.l d0,(a1)+
    move.l COLDKICK_OFF_CHKBASE(a4),(a1)+
    lea.l chkrightmsg(pc),a0
    not.l d0
    cmp.l COLDKICK_OFF_CHKBASE(a4),d0
    beq.b .chk
    lea.l chkwrongmsg(pc),a0
.chk
    move.l a0,(a1)+
    lea.l attemptmsg(pc),a0
    bsr printargs
    moveq.l #0,d0
    move.w COLDKICK_OFF_CONFIGURED(a4),d0
    beq.b .noconfig
    move.l d0,g_args(a5)
    lea.l configuredmsg(pc),a0
    bsr printargs
.noconfig
    move.l COLDKICK_OFF_EXEC(a4),d0
    beq.b .noexec
    lea.l g_args(a5),a1
    move.l d0,(a1)+
    add.l COLDKICK_OFF_EXECSIZE(a4),d0
    move.l d0,(a1)+
    lea.l execmsg(pc),a0
    bsr printargs
.noexec
    moveq.l #0,d0
    move.w COLDKICK_OFF_RESETS(a4),d0
    beq.b .noresets
    move.l d0,g_args(a5)
    lea.l resetsmsg(pc),a0
    bsr printargs
.noresets
    move.l COLDKICK_OFF_AUTOCFG(a4),d2
    move.l d2,d0
    moveq.l #24,d1
    lsr.l d1,d0
    andi.w #$F0,d0
    move.l d2,d1
    lsr.l #8,d1
    lsr.l #4,d1
    andi.w #$0F,d1
    or.w d1,d0
    move.w d0,d3
    andi.w #$C0,d0
    cmpi.w #$C0,d0
    bne.b .noboard
    lea.l g_args(a5),a1
    move.l d2,(a1)+
    moveq.l #0,d0
    move.w d3,d0
    move.l d0,(a1)+
    lea.l nomemory(pc),a0
    btst.l #5,d3
    beq.b .kind
    lea.l memorykind(pc),a0
.kind
    move.l a0,(a1)+
    move.w d3,d0
    andi.w #7,d0
    lsl.w #2,d0
    lea.l ertsizes(pc),a0
    move.l 0(a0,d0.w),d0
    moveq.l #10,d1
    lsr.l d1,d0
    move.l d0,(a1)+
    lea.l autocfgmsg(pc),a0
    bsr printargs
    cmpi.w #COLDKICK_BADSUM,d7
    bne.b .noboard
    lea.l unconfiguredmsg(pc),a0
    bsr puts
.noboard
    lea.l KICKBLOCK_RESIDENT(a4),a2
    cmpi.l #KICKRESIDENT_MAGIC,KICKRESIDENT_OFF_MAGIC(a2)
    bne.b .noresident
    moveq.l #0,d0
    move.w KICKRESIDENT_OFF_PROGRESS(a2),d0
    lea.l residentprogress(pc),a0
    bsr pickname
    lea.l g_args(a5),a1
    move.l a2,(a1)+
    move.l a0,(a1)+
    lea.l residentmsg(pc),a0
    bsr printargs
    lea.l KICKBLOCK_TAGS(a4),a0
    bsr printtags
.noresident
    bsr boardsinfo
    movea.l a4,a0
    bsr findfault
    move.l a0,d0
    beq.b .reported
    tst.w KICKFAULT_OFF_COUNT(a0)
    beq.b .reported
    movea.l a0,a2
    bsr decodefault
    lea.l g_args(a5),a1
    moveq.l #0,d0
    move.w KICKFAULT_OFF_VECTOR(a2),d0
    move.l d0,-(sp)
    bsr vectorname
    move.l a0,(a1)+
    move.l (sp)+,(a1)+
    move.l g_fpc(a5),(a1)+
    move.l g_fsr(a5),(a1)+
    move.l KICKFAULT_OFF_SSP(a2),(a1)+
    moveq.l #0,d0
    move.w KICKFAULT_OFF_COUNT(a2),d0
    move.l d0,(a1)+
    lea.l caughtmsg(pc),a0
    bsr printargs
    bsr accessline
    movea.l a2,a0
    bsr printregs
.reported
    movem.l (sp)+,d2-d7/a2-a4
    rts
;a0 = a vector number in d0's place; a0 = its name. Keeps a1.
vectorname:
    move.l a1,-(sp)
    lea.l vectornames(pc),a0
    cmpi.l #24,d0
    bls.b .known
    moveq.l #0,d0
.known
    bsr pickname
    movea.l (sp)+,a1
    rts
;a0 = a KickTag array; prints its tags on one line after what is already printed, then ends the line.
printtags:
    movem.l d2/a2,-(sp)
    movea.l a0,a2
.tag
    movea.l a2,a0
    bsr nexttag
    movea.l a0,a2
    tst.l d0
    beq.b .ended
    move.l d0,g_args(a5)
    lea.l tagmsg(pc),a0
    bsr printargs
    bra.b .tag
.ended
    lea.l newline(pc),a0
    bsr puts
    movem.l (sp)+,d2/a2
    rts
;What decodefault last found accessed, as one line, where the frame names an access.
accessline:
    move.l g_fline(a5),d0
    beq.b .none
    movea.l d0,a0
    lea.l g_fargs(a5),a1
    bra print
.none
    rts
;a0 = a kickfault record; prints its d and a registers.
printregs:
    move.l a0,-(sp)
    lea.l KICKFAULT_OFF_REGS(a0),a1
    lea.l dregsmsg(pc),a0
    bsr print
    movea.l (sp),a0
    lea.l KICKFAULT_OFF_REGS+32(a0),a1
    lea.l aregsmsg(pc),a0
    bsr print
    addq.l #4,sp
    rts
;a0 = a kickfault record; g_fsr and g_fpc from its frame, and g_fline with g_fargs where the frame names an access, as decodefault reads it.
;A 68010 stacks format $8 and a 68020 or 68030 $A or $B, with the vector's offset $008 or $00C below it; a 68000 stacks there the instruction it was executing, which none of those six words can be.
;A 68060 stacks format 4 for an access error, a 68040 format 7, and both format 2 for an address error. $4008 and $400C are NEGX.B on an address register, but $7008 is MOVEQ #8,D0 and $200C MOVE.L A4,D0, so those two take exec calling the CPU a 68010 or later, none of which stacks a 68000's frame, and fs-uae's 68010, which does for an address error, cannot have either word as the instruction, since neither touches memory.
decodefault:
    movem.l d2-d3/a0-a2,-(sp)
    clr.l g_fline(a5)
    clr.l g_fsr(a5)
    lea.l KICKFAULT_OFF_FRAME(a0),a1
    lea.l g_fargs(a5),a2
    move.w KICKFAULT_OFF_VECTOR(a0),d0
    cmpi.w #2,d0
    blo .short
    cmpi.w #3,d0
    bhi .short
    move.w 6(a1),d1
    move.w d1,d2
    andi.w #$0FFF,d2
    cmpi.w #8,d2
    beq.b .offset
    cmpi.w #12,d2
    bne .group0
.offset
    moveq.l #12,d2
    lsr.w d2,d1
    cmpi.w #8,d1
    beq .format8
    cmpi.w #4,d1
    beq .format4
    cmpi.w #7,d1
    beq.b .tie
    cmpi.w #2,d1
    beq.b .tie
    cmpi.w #$A,d1
    blo .group0
    cmpi.w #$B,d1
    bhi .group0
    moveq.l #0,d2
    move.w 10(a1),d2
    btst.l #8,d2
    beq .short
    move.l 16(a1),(a2)+
    move.l d2,(a2)+
    andi.l #7,d2
    move.l d2,(a2)
    bra .accessed
.tie
    movea.l $4.w,a0
    move.b AttnFlags+1(a0),d3
    andi.b #AFF_68010|AFF_68020|AFF_68030|AFF_68040|AFF_68060,d3
    beq .group0
    cmpi.w #2,d1
    beq.b .format2
    moveq.l #0,d2
    move.w 12(a1),d2
    move.l d2,(a2)+
    moveq.l #7,d3
    and.l d2,d3
    lea.l fetchword(pc),a0
    cmpi.w #2,d3
    beq.b .how7
    cmpi.w #6,d3
    beq.b .how7
    lea.l readword(pc),a0
    btst.l #8,d2
    bne.b .how7
    lea.l writeword(pc),a0
.how7
    move.l a0,(a2)+
    move.l 20(a1),(a2)+
    move.l d3,(a2)+
    lea.l atcword(pc),a0
    btst.l #10,d2
    bne.b .atc
    lea.l buserrword(pc),a0
.atc
    move.l a0,(a2)
    lea.l format7msg(pc),a0
    move.l a0,g_fline(a5)
    bra.b .short
.format2
    move.l 8(a1),d2
    bset.l #0,d2
    move.l d2,(a2)
    lea.l format2msg(pc),a0
    move.l a0,g_fline(a5)
    bra.b .short
.format4
    move.l 12(a1),d2
    move.l d2,(a2)+
    lea.l fetchword(pc),a0
    tst.w d2
    bmi.b .how4
;RW, bits 23 and 24: 01 a write, 10 a read, 11 a read-modify-write.
    move.l d2,d3
    swap d3
    lsr.w #7,d3
    andi.w #3,d3
    lea.l accessword(pc),a0
    subq.w #1,d3
    bmi.b .how4
    lea.l writeword(pc),a0
    beq.b .how4
    lea.l readword(pc),a0
    subq.w #1,d3
    beq.b .how4
    lea.l rmwword(pc),a0
.how4
    move.l a0,(a2)+
    move.l 8(a1),(a2)+
    swap d2
    andi.l #7,d2
    move.l d2,(a2)
    lea.l format4msg(pc),a0
    move.l a0,g_fline(a5)
    bra.b .short
.group0
    move.w 8(a1),g_fsr+2(a5)
    move.l 10(a1),g_fpc(a5)
    move.l 2(a1),(a2)+
    moveq.l #0,d2
    move.w (a1),d2
    move.l d2,(a2)+
    andi.l #7,d2
    move.l d2,(a2)
    lea.l accessedmsg(pc),a0
    move.l a0,g_fline(a5)
    bra.b .done
.format8
    move.l 10(a1),(a2)+
    moveq.l #0,d2
    move.w 8(a1),d2
    move.l d2,(a2)+
    andi.l #7,d2
    move.l d2,(a2)
.accessed
    lea.l accessedmsg(pc),a0
    move.l a0,g_fline(a5)
.short
    move.w (a1),g_fsr+2(a5)
    move.l 2(a1),g_fpc(a5)
.done
    movem.l (sp)+,d2-d3/a0-a2
    rts
;Every board the running block recorded, its identity, and who put it in the memory list now.
boardsinfo:
    movem.l d2-d7/a2-a4,-(sp)
    lea.l KICKBLOCK_BOARDS(a4),a2
    cmpi.l #KICKBOARD_MAGIC,(a2)
    bne .done
    move.w KICKBOARD_COUNT(a2),d7
    lea.l KICKBOARD_FIRST(a2),a2
    bra .boardin
.board
    move.l KICKBOARD_BASE(a2),d2
    move.l d2,d3
    add.l KICKBOARD_SIZE(a2),d3
    lea.l g_args(a5),a1
    move.l d2,(a1)+
    move.l d3,(a1)+
    moveq.l #0,d0
    move.w KICKBOARD_MANUFACTURER(a2),d0
    move.l d0,(a1)+
    move.w KICKBOARD_PRODUCT(a2),d0
    move.l d0,(a1)+
    lea.l noidentitymsg(pc),a0
    tst.l KICKBOARD_MANUFACTURER(a2)
    beq.b .identity
    lea.l identitymsg(pc),a0
.identity
    bsr printargs
    lea.l g_heads(a5),a3
    move.w g_nheads(a5),d4
    bra.b .headin
.head
    move.l HD_LOWER(a3),d0
    subi.l #MEMHEADER_SIZE,d0
    cmp.l d3,d0
    bhs.b .nexthead
    cmp.l HD_UPPER(a3),d2
    blo.b .covering
.nexthead
    lea.l HD_SIZE(a3),a3
.headin
    dbra d4,.head
    lea.l g_args(a5),a1
    move.l d2,(a1)+
    move.l d3,(a1)+
    lea.l notlistedmsg(pc),a0
    bsr printargs
    bra.b .next
.covering
    lea.l g_args(a5),a1
    move.l d2,(a1)+
    move.l d3,(a1)+
    move.l HD_LOWER(a3),(a1)+
    move.l HD_UPPER(a3),(a1)+
;A header over the image is not the resident's, which ends at it: the exec built it, or it is the host's before the reset. What matters then is measured, whether anything took the image out.
    move.l COLDKICK_OFF_BASE(a4),d0
    move.l HD_LOWER(a3),d1
    subi.l #MEMHEADER_SIZE,d1
    cmp.l d1,d0
    blo.b .attributes
    cmp.l HD_UPPER(a3),d0
    bhs.b .attributes
    move.l COLDKICK_OFF_SPAN(a4),d1
    movea.l HD_NODE(a3),a0
    bsr rangefree
    lea.l imageheldmsg(pc),a0
    tst.l d0
    beq.b .who
    move.l d0,(a1)+
    lea.l imagefreemsg(pc),a0
    bra.b .who
.attributes
    moveq.l #0,d0
    move.w HD_ATTRIBUTES(a3),d0
    move.l d0,(a1)+
    lea.l weaddedmsg(pc),a0
    cmp.w KICKBOARD_ATTRIBUTES(a2),d0
    beq.b .who
    move.w KICKBOARD_ATTRIBUTES(a2),d0
    move.l d0,(a1)+
    lea.l execaddedmsg(pc),a0
.who
    bsr printargs
.next
    lea.l KICKBOARD_ENTRY(a2),a2
.boardin
    dbra d7,.board
.done
    movem.l (sp)+,d2-d7/a2-a4
    rts
;a0 = a MemHeader, d0 = an address, d1 = a size; d0 = how many of those bytes its free list holds.
rangefree:
    movem.l d2-d5/a2,-(sp)
    movea.l a0,a2
    move.l d0,d2
    move.l d0,d3
    add.l d1,d3
    moveq.l #0,d5
    jsr _LVOForbid(a6)
    movea.l MH_FIRST(a2),a2
.run
    move.l a2,d0
    beq.b .runs
    move.l d0,d1
    add.l 4(a2),d1
    cmp.l d2,d0
    bhs.b .low
    move.l d2,d0
.low
    cmp.l d3,d1
    bls.b .high
    move.l d3,d1
.high
    sub.l d0,d1
    bls.b .nextrun
    add.l d1,d5
.nextrun
    movea.l (a2),a2
    bra.b .run
.runs
    jsr _LVOPermit(a6)
    move.l d5,d0
    movem.l (sp)+,d2-d5/a2
    rts
;The Kick triple and everything its tags name: the guard, the claimer, kickfault's record, and the memory it reserves.
tripleinfo:
    movem.l d2-d7/a2-a4,-(sp)
    move.l KickTagPtr(a6),d0
    beq .notriple
    bsr triplesum
    move.l d0,d2
    lea.l g_args(a5),a1
    move.l KickMemPtr(a6),(a1)+
    move.l KickTagPtr(a6),(a1)+
    move.l KickCheckSum(a6),(a1)+
    move.l d2,(a1)+
    lea.l triplemsg(pc),a0
    cmp.l KickCheckSum(a6),d2
    beq.b .summed
    lea.l badtriplemsg(pc),a0
.summed
    bsr printargs
    movea.l KickTagPtr(a6),a4
.tag
    movea.l a4,a0
    bsr nexttag
    movea.l a0,a4
    tst.l d0
    beq .tagged
    movea.l d0,a2
    lea.l g_args(a5),a1
    move.l a2,(a1)+
    move.b RT_PRI(a2),d0
    ext.w d0
    ext.l d0
    move.l d0,(a1)+
    moveq.l #0,d0
    move.b RT_VERSION(a2),d0
    move.l d0,(a1)+
    move.l RT_NAME(a2),d0
    bne.b .named
    lea.l noname(pc),a0
    move.l a0,d0
.named
    move.l d0,(a1)+
    lea.l kicktagmsg(pc),a0
    bsr printargs
    lea.l -KICKGUARD_OFF_ROMTAG(a2),a0
    bsr guardinfo
    beq.b .noguard
    movea.l a0,a3
    moveq.l #0,d0
    move.w KICKGUARD_OFF_PROGRESS(a3),d0
    lea.l guardprogress(pc),a0
    bsr pickname
    lea.l g_args(a5),a1
    moveq.l #0,d0
    move.w KICKGUARD_OFF_BOOTS(a3),d0
    move.l d0,(a1)+
    move.l a0,(a1)+
    move.w KICKGUARD_OFF_COUNT(a3),d0
    move.l d0,(a1)+
    move.l #KICKGUARD_ENTRIES,(a1)+
    lea.l guardmsg(pc),a0
    bsr printargs
    move.w KICKGUARD_OFF_METHOD(a3),d0
    bsr checkname
    move.l a0,d5
    move.w KICKGUARD_OFF_COUNT(a3),d3
    lea.l KICKGUARD_OFF_TABLE(a3),a3
    bra.b .bodyin
.body
    lea.l g_args(a5),a1
    move.l KICKGUARD_ENTRY_BASE(a3),d0
    move.l d0,(a1)+
    add.l KICKGUARD_ENTRY_SIZE(a3),d0
    move.l d0,(a1)+
    move.l d5,(a1)+
    move.l KICKGUARD_ENTRY_CHECK(a3),(a1)+
    move.l KICKGUARD_ENTRY_CHECK+4(a3),(a1)+
    lea.l guardbodymsg(pc),a0
    bsr printargs
    lea.l KICKGUARD_ENTRY(a3),a3
.bodyin
    dbra d3,.body
.noguard
    movea.l a2,a0
    bsr claiminfo
    beq .tag
    movea.l a0,a3
    moveq.l #0,d0
    move.w KICKCLAIM_OFF_PROGRESS(a3),d0
;The code alone here; which pass claimed rides in the word's top bits, said after it.
    andi.w #$ffff-(1<<KICKCLAIM_EARLYBIT)-(1<<KICKCLAIM_ASIDEBIT)-(1<<KICKCLAIM_LATEBIT),d0
    lea.l claimprogress(pc),a0
    bsr pickname
    lea.l g_args(a5),a1
    move.l a0,(a1)+
    lea.l asidepassmsg(pc),a0
    btst.b #KICKCLAIM_ASIDEBIT-8,KICKCLAIM_OFF_PROGRESS(a3)
    bne.b .pass
    lea.l earlypassmsg(pc),a0
    btst.b #KICKCLAIM_EARLYBIT-8,KICKCLAIM_OFF_PROGRESS(a3)
    bne.b .pass
    lea.l latepassmsg(pc),a0
    btst.b #KICKCLAIM_LATEBIT-8,KICKCLAIM_OFF_PROGRESS(a3)
    bne.b .pass
    lea.l claimbodymsg(pc),a0
.pass
    move.l a0,(a1)+
    moveq.l #0,d0
    move.w KICKCLAIM_OFF_COUNT(a3),d0
    move.l d0,(a1)+
    move.l #KICKCLAIM_ENTRIES,(a1)+
    lea.l claimmsg(pc),a0
    bsr printargs
    move.w KICKCLAIM_OFF_COUNT(a3),d3
    move.w KICKCLAIM_OFF_UNCHECKED(a3),d6
    move.w KICKCLAIM_OFF_BAD(a3),d7
    moveq.l #0,d4
    lea.l KICKCLAIM_OFF_TABLE(a3),a3
    bra.b .claimin
.claimed
    lea.l g_args(a5),a1
    move.l KICKCLAIM_ENTRY_BASE(a3),d0
    move.l d0,(a1)+
    add.l KICKCLAIM_ENTRY_SIZE(a3),d0
    move.l d0,(a1)+
    movea.l KICKCLAIM_ENTRY_TAG(a3),a0
    move.l a0,(a1)+
;A zero rt_Flags is the claimer saying it could not have the memory, or that what was there did not check out.
    tst.b RT_FLAGS(a0)
    lea.l claimbodymsg(pc),a0
    bne.b .live
    lea.l neuteredmsg(pc),a0
    btst.l d4,d7
    beq.b .live
    lea.l badbodymsg(pc),a0
.live
    move.l a0,d5
    lea.l uncheckedbodyfmt(pc),a0
    btst.l d4,d6
    bne.b .bodyfmt
    move.l KICKCLAIM_ENTRY_CHECK0(a3),(a1)+
    move.l KICKCLAIM_ENTRY_CHECK1(a3),(a1)+
    lea.l claimbodyfmt(pc),a0
.bodyfmt
    move.l d5,(a1)
    bsr printargs
    lea.l KICKCLAIM_ENTRY(a3),a3
    addq.w #1,d4
.claimin
    dbra d3,.claimed
    bra .tag
.tagged
    movea.l KickTagPtr(a6),a0
    bsr faultmodule
    move.l a0,d0
    bne.b .record
    bsr findfault
    move.l a0,d0
    beq.b .noguru
.record
    movea.l a0,a2
    move.l a2,g_args(a5)
    lea.l recordmsg(pc),a0
    bsr printargs
    bsr faultline
    tst.w KICKFAULT_OFF_COUNT(a2)
    beq.b .regsdone
    bsr accessline
    movea.l a2,a0
    bsr printregs
.regsdone
    btst.b #KICKFAULT_FLAGBIT_TOOK,KICKFAULT_OFF_FLAGS+1(a2)
    beq.b .noguru
    lea.l g_args(a5),a1
    move.l KICKFAULT_OFF_LASTALERT(a2),(a1)+
    move.l KICKFAULT_OFF_LASTALERT+4(a2),(a1)+
    move.l KICKFAULT_OFF_HELP(a2),(a1)+
    move.l KICKFAULT_OFF_ALERTDATA(a2),(a1)+
    move.l KICKFAULT_OFF_GURUTASK(a2),(a1)+
    lea.l drawnmsg(pc),a0
    btst.b #KICKFAULT_FLAGBIT_CLEAR,KICKFAULT_OFF_FLAGS+1(a2)
    beq.b .drawn
    lea.l clearedmsg(pc),a0
.drawn
    move.l a0,(a1)+
    lea.l gurumsg(pc),a0
    bsr printargs
.noguru
    movea.l KickMemPtr(a6),a2
.memlist
    move.l a2,d0
    beq.b .done
    lea.l g_args(a5),a1
    move.l MEMLIST_ME(a2),d0
    move.l d0,(a1)+
    add.l MEMLIST_ME+4(a2),d0
    move.l d0,(a1)+
    lea.l kickmemmsg(pc),a0
    bsr printargs
    movea.l (a2),a2
    bra.b .memlist
.notriple
    suba.l a0,a0
    bsr findfault
    move.l a0,d0
    beq.b .done
    movea.l a0,a2
    move.l a2,g_args(a5)
    lea.l orphanmsg(pc),a0
    bsr printargs
    bsr faultline
    tst.w KICKFAULT_OFF_COUNT(a2)
    beq.b .done
    bsr accessline
.done
    movem.l (sp)+,d2-d7/a2-a4
    rts
;a2 = a kickfault record; the rest of its line, what it caught or that it caught nothing.
faultline:
    tst.w KICKFAULT_OFF_COUNT(a2)
    bne.b .caught
    lea.l nothingmsg(pc),a0
    bra puts
.caught
    movea.l a2,a0
    bsr decodefault
    lea.l g_args(a5),a1
    moveq.l #0,d0
    move.w KICKFAULT_OFF_VECTOR(a2),d0
    move.l d0,-(sp)
    bsr vectorname
    move.l a0,(a1)+
    move.l (sp)+,(a1)+
    move.l g_fpc(a5),(a1)+
    move.l g_fsr(a5),(a1)+
    moveq.l #0,d0
    move.w KICKFAULT_OFF_COUNT(a2),d0
    move.l d0,(a1)+
    move.l KICKFAULT_OFF_SYSBASE(a2),(a1)+
    lea.l faultmsg(pc),a0
    bra printargs
romplace:
    dc.b "the ROM",0
flashplace:
    dc.b "flash or extended ROM space, so a soft kick from it is live",0
ramplace:
    dc.b "RAM, so a soft kick is live",0
mappedplace:
    dc.b "RAM, mapped by the MMU over the ROM, so a soft kick is live",0
protectedplace:
    dc.b "RAM, write protected by the MMU, so a soft kick is live",0
runningmsg:
    dc.b "running kickstart: $%08lx, %ldK, %s",10,0
runningnosize:
    dc.b "running kickstart: $%08lx, %s",10,0
clearmsg:
    dc.b "ColdCapture: clear, so the next reset boots normally",10,0
guardvectormsg:
    dc.b "ColdCapture: $%08lx, the module guard at $%08lx, so the next reset opens its escape window and checks %ld body(s) by %s",10,0
notoursmsg:
    dc.b "ColdCapture: $%08lx, which is NOT one of our stubs",10,0
armedmsg:
    dc.b "ColdCapture: $%08lx, armed for %ldK at $%08lx, escape $%02lx for %ld counts, two a frame, at serper %ld",10,0
attemptmsg:
    dc.b "last kick attempt, from the stub at $%08lx: %s on entry %ld after %ld %s attempt(s) of %ld, ExecBase at handover $%08lx, its ChkBase $%08lx (%s)",10,0
chkrightmsg:
    dc.b "the ROM had it right",0
chkwrongmsg:
    dc.b "NOT ~ExecBase",0
configuredmsg:
    dc.b "  and gave %ld board(s) the address the kick recorded, before checking the image",10,0
execmsg:
    dc.b "  its exec, placed by kick --exec, at $%08lx..$%08lx, checked after the image and entered in its stead",10,0
resetsmsg:
    dc.b "  having reset %ld time(s) since the kick because the socket ROM had configured the boards before ColdCapture",10,0
autocfgmsg:
    dc.b "  $E80000 read $%08lx at ColdCapture: er_Type $%02lx, a Zorro II %sboard asking for %ldK and still waiting for an address",10,0
nomemory:
    dc.b 0
memorykind:
    dc.b "memory ",0
unconfiguredmsg:
    dc.b "  which is why the image failed its check: its memory does not exist yet. Retrying cannot reach an unconfigured board.",10,0
residentmsg:
    dc.b "  its resident at $%08lx: %s, tags",0
tagmsg:
    dc.b " $%08lx",0
newline:
    dc.b 10,0
identitymsg:
    dc.b "  board $%08lx..$%08lx manufacturer $%04lx product $%02lx",10,0
noidentitymsg:
    dc.b "  board $%08lx..$%08lx NO identity, so the stub will never configure it",10,0
notlistedmsg:
    dc.b "  board $%08lx..$%08lx is not in the memory list: the resident adds it on a kicked boot where memory answers at its base, and leaves it out where none does",10,0
imageheldmsg:
    dc.b "  board $%08lx..$%08lx is in the memory list as $%08lx..$%08lx with the image inside, and the image is out of its free list",10,0
imagefreemsg:
    dc.b "  board $%08lx..$%08lx is in the memory list as $%08lx..$%08lx with the image inside, and $%lx bytes of the image are FREE memory in it",10,0
weaddedmsg:
    dc.b "  board $%08lx..$%08lx is in the memory list as $%08lx..$%08lx with the attributes $%04lx we replay, so the resident added it",10,0
execaddedmsg:
    dc.b "  board $%08lx..$%08lx is in the memory list as $%08lx..$%08lx with attributes $%04lx, not the $%04lx we replay, so exec registered it and the resident left it alone",10,0
caughtmsg:
    dc.b "  A FAULT WAS CAUGHT: %s (vector %ld) at PC $%08lx, SR $%04lx, SSP $%08lx, %ld in all",10,0
accessedmsg:
    dc.b "    dereferencing $%08lx, special status $%04lx, function code %ld",10,0
format7msg:
    dc.b "    68040 format 7, special status $%04lx: %s $%08lx in transfer modifier %ld, %s",10,0
format4msg:
    dc.b "    68060 format 4, fault status $%08lx: %s $%08lx in transfer modifier %ld",10,0
format2msg:
    dc.b "    68040/68060 format 2: an instruction fetch from the odd address $%08lx, which the frame holds with bit 0 cleared",10,0
fetchword:
    dc.b "an instruction fetch from",0
readword:
    dc.b "a read from",0
writeword:
    dc.b "a write to",0
rmwword:
    dc.b "a read-modify-write of",0
accessword:
    dc.b "an access to",0
atcword:
    dc.b "an ATC fault",0
buserrword:
    dc.b "a bus error",0
dregsmsg:
    dc.b "    d %08lx %08lx %08lx %08lx %08lx %08lx %08lx %08lx",10,0
aregsmsg:
    dc.b "    a %08lx %08lx %08lx %08lx %08lx %08lx %08lx",10,0
statusmapmsg:
    dc.b "MapROM: the board's RAM at $%08lx..$%08lx shows in the ROM window, so the kickstart running there is that RAM's, kept through every reset until the power goes off",10,0
statusmaptcmsg:
    dc.b "MapROM: not seen, as the MMU translates (TC $%08lx), as under 3.2's mmu.library, which maps the board's RAM away from its own address: STATUS where the MMU is off says whether the ROM window shows it",10,0
trailmsg:
    dc.b "chip trail at $%lx: %s on boot %ld, %ld attempt(s), stub at $%08lx reading $%08lx",10,0
triplemsg:
    dc.b "Kick triple: KickMemPtr $%08lx KickTagPtr $%08lx KickCheckSum $%08lx",10,0
badtriplemsg:
    dc.b "Kick triple: KickMemPtr $%08lx KickTagPtr $%08lx KickCheckSum $%08lx -- WHICH DOES NOT MATCH the $%08lx it sums to, so the ROM will run none of it",10,0
kicktagmsg:
    dc.b "  kick tag $%08lx pri %ld version %ld %s",10,0
noname:
    dc.b "(no name)",0
guardmsg:
    dc.b "    the module guard: entered on %ld boot(s), last %s, checking %ld of %ld",10,0
guardbodymsg:
    dc.b "      body $%08lx..$%08lx, %s $%08lx $%08lx",10,0
claimmsg:
    dc.b "    the body claimer: %s%s, holding %ld of %ld",10,0
asidepassmsg:
    dc.b " in the RTF_SINGLETASK pass, so its RTF_COLDSTART entry stood aside",0
earlypassmsg:
    dc.b " in the RTF_SINGLETASK pass, and its RTF_COLDSTART entry has not run since",0
latepassmsg:
    dc.b ", after a second try at priority 104 for a body missing at 108",0
claimbodyfmt:
    dc.b "      body $%08lx..$%08lx, RomTag copy $%08lx, Fletcher-64W $%08lx $%08lx%s",10,0
uncheckedbodyfmt:
    dc.b "      body $%08lx..$%08lx, RomTag copy $%08lx, not checked, as NOCHECK asked%s",10,0
badbodymsg:
    dc.b " -- NEUTERED: it did not check out after the reset, so this boot skipped the module rather than run what was there",0
claimbodymsg:
    dc.b 0
neuteredmsg:
    dc.b " -- NEUTERED: its rt_Flags is zero, so this boot skipped the module rather than run it on memory it does not own",0
recordmsg:
    dc.b "  kickfault record at $%08lx: ",0
orphanmsg:
    dc.b "kickfault record at $%08lx, found by its magic since no triple points at it: ",0
nothingmsg:
    dc.b "armed, nothing caught",10,0
faultmsg:
    dc.b "%s (vector %ld) pc $%08lx sr $%04lx, %ld fault(s), SysBase was $%08lx",10,0
gurumsg:
    dc.b "    and an alert was still pending when that boot started: LastAlert $%08lx $%08lx, address 0 held $%08lx, AlertData $%08lx, ThisTask $%08lx, %s",10,0
clearedmsg:
    dc.b "and LastAlert was cleared so alert.hook drew no guru",0
drawnmsg:
    dc.b "and it was left alone, so a guru was drawn",0
kickmemmsg:
    dc.b "  kick memory $%08lx..$%08lx",10,0
modulemsg:
    dc.b "  loaded module $%08lx..$%08lx",10,0
memorymsg:
    dc.b "  memory $%08lx..$%08lx attributes $%04lx free $%lx",10,0
    even
;er_Type's three size bits as bytes: zero is the largest.
ertsizes:
    dc.l $800000,$10000,$20000,$40000,$80000,$100000,$200000,$400000
coldprogress:
    dc.w .p0-*
    dc.w .p1-*
    dc.w .p2-*
    dc.w .p3-*
    dc.w .p4-*
    dc.w .p5-*
    dc.w .p6-*
    dc.w .p7-*
    dc.w -1
.p0
    dc.b "never ran",0
.p1
    dc.b "entered",0
.p2
    dc.b "stood aside, left button held",0
.p3
    dc.b "stood aside, escape character received",0
.p4
    dc.b "refused, the image failed its check on every attempt",0
.p5
    dc.b "handed over to the image",0
.p6
    dc.b "prepared: MaxExtMem zeroed and the ROM given the machine back",0
.p7
    dc.b "stood aside, ESC pressed",0
    even
coldstep:
    dc.w .s0-*
    dc.w .s1-*
    dc.w .s2-*
    dc.w .s3-*
    dc.w .s4-*
    dc.w -1
.s0
    dc.b "never ran",0
.s1
    dc.b "entered",0
.s2
    dc.b "past the escape window",0
.s3
    dc.b "image summed, handing over",0
.s4
    dc.b "configured a board",0
    even
residentprogress:
    dc.w .r0-*
    dc.w .r1-*
    dc.w .r2-*
    dc.w .r3-*
    dc.w .r4-*
    dc.w .r5-*
    dc.w .r6-*
    dc.w -1
.r0
    dc.b "never ran",0
.r1
    dc.b "entered",0
.r2
    dc.b "stood aside, this boot is not the kicked image",0
.r3
    dc.b "no board table in the block",0
.r4
    dc.b "the target exec has no AddMemList",0
.r5
    dc.b "memory re-added, one-shot so the tag is gone",0
.r6
    dc.b "memory re-added and ColdCapture re-armed",0
    even
claimprogress:
    dc.w .c0-*
    dc.w .c1-*
    dc.w .c2-*
    dc.w .c3-*
    dc.w .c4-*
    dc.w .c5-*
    dc.w .c6-*
    dc.w -1
.c0
    dc.b "never ran",0
.c1
    dc.b "entered",0
.c2
    dc.b "the target exec has no AllocAbs",0
.c3
    dc.b "every body claimed",0
.c4
    dc.b "a body was already owned, and its module was neutered",0
.c5
    dc.b "a body was missing at priority 108, and the pass at 104 that tries it again has not run",0
.c6
    dc.b "a body did not check out after the reset, and its module was neutered",0
    even
guardprogress:
    dc.w .g0-*
    dc.w .g1-*
    dc.w .g2-*
    dc.w .g3-*
    dc.w .g4-*
    dc.w .g5-*
    dc.w .g6-*
    dc.w .g7-*
    dc.w -1
.g0
    dc.b "never ran",0
.g1
    dc.b "entered",0
.g2
    dc.b "every check matched",0
.g3
    dc.b "the left button dropped every module",0
.g4
    dc.b "the escape character dropped every module",0
.g5
    dc.b "a body's check did not match, so every module was dropped",0
.g6
    dc.b "every check matched, and the boot rejoined past 1.x's MaxLocMem gate, keeping its chip",0
.g7
    dc.b "ESC dropped every module",0
    even
;By vector number, 0 to 24; a vector kickfault never hooks reads "?".
vectornames:
    dc.w .v0-*
    dc.w .v0-*
    dc.w .v2-*
    dc.w .v3-*
    dc.w .v4-*
    dc.w .v5-*
    dc.w .v6-*
    dc.w .v7-*
    dc.w .v8-*
    dc.w .v9-*
    dc.w .v10-*
    dc.w .v11-*
    dc.w .v0-*
    dc.w .v13-*
    dc.w .v14-*
    dc.w .v15-*
    dc.w .v0-*
    dc.w .v0-*
    dc.w .v0-*
    dc.w .v0-*
    dc.w .v0-*
    dc.w .v0-*
    dc.w .v0-*
    dc.w .v0-*
    dc.w .v24-*
    dc.w -1
.v0
    dc.b "?",0
.v2
    dc.b "bus error",0
.v3
    dc.b "address error",0
.v4
    dc.b "illegal instruction",0
.v5
    dc.b "divide by zero",0
.v6
    dc.b "CHK",0
.v7
    dc.b "TRAPV",0
.v8
    dc.b "privilege violation",0
.v9
    dc.b "trace",0
.v10
    dc.b "line A",0
.v11
    dc.b "line F",0
.v13
    dc.b "coprocessor protocol violation",0
.v14
    dc.b "format error",0
.v15
    dc.b "uninitialised interrupt",0
.v24
    dc.b "spurious interrupt",0
    even
