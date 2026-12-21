;MAPROM, cli/softkick.py's runmaprom on the Amiga: a 256K or 512K kickstart image written over the RAM a Blizzard board's MapROM shows in the ROM window, read back through the window and reset into.
;No stub, table or ColdCapture: the board keeps that RAM in the window through every reset until the machine is switched off, so nothing of ours is armed.
mapromopts:
    dc.b OPT_MULTI,0
    dc.w o_patch
    dc.b "PATCH",0
    even
    dc.b OPT_SWITCH,0
    dc.w o_nofix
    dc.b "NOFIX",0
    even
    dc.b OPT_SWITCH,0
    dc.w o_exact
    dc.b "EXACT",0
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
runmaprom:
    movem.l d2-d7/a2-a4,-(sp)
    tst.l o_pos(a5)
    bne.b .named
    lea.l mapnoimagemsg(pc),a0
    bra refuse0
.named
    movea.l o_pos(a5),a0
    lea.l k_src(a5),a2
    bsr opensource
    moveq.l #4,d2
    cmp.l SR_SIZE(a2),d2
    bhi.b .flat
    moveq.l #0,d1
    lea.l g_scratch(a5),a0
    bsr fetch
    cmpi.l #HUNK_HEADER,g_scratch(a5)
    bne.b .flat
    move.l o_pos(a5),g_args(a5)
    lea.l maphunkmsg(pc),a0
    bra refuseargs
.flat
    move.l SR_SIZE(a2),d0
    cmpi.l #$100000,d0
    bne.b .notwhole
;The kickstart half alone, as the board's own copy at power-on takes it: MapROM shows memory exec hands out at $E00000.
    move.l #KICKWINDOW,d0
    move.l d0,SR_OFF(a2)
    move.l d0,SR_SIZE(a2)
    move.l o_pos(a5),g_args(a5)
    lea.l mapwholemsg(pc),a0
    bsr printargs
    move.l #KICKWINDOW,d0
.notwhole
    cmpi.l #$40000,d0
    beq.b .size
    cmpi.l #KICKWINDOW,d0
    beq.b .size
    lea.l g_args(a5),a1
    move.l o_pos(a5),(a1)+
    move.l d0,(a1)+
    lea.l mapsizemsg(pc),a0
    bra refuseargs
.size
    move.l d0,k_size(a5)
    move.l d0,d6
    bsr romhead
    bsr imagerelease
    lea.l g_args(a5),a1
    move.l o_pos(a5),(a1)+
    move.l d6,d0
    moveq.l #10,d1
    lsr.l d1,d0
    move.l d0,(a1)+
    move.l k_version(a5),(a1)+
    move.l k_release(a5),d0
    andi.l #$FFFF,d0
    move.l d0,(a1)+
    move.l k_base(a5),(a1)+
    move.l k_entry(a5),(a1)+
    move.l k_sum(a5),(a1)+
    lea.l asisname,a0
    tst.w k_order(a5)
    beq.b .order
    lea.l swappedname,a0
.order
    move.l a0,(a1)+
    lea.l mapimagemsg(pc),a0
    bsr printargs
    tst.w o_exact(a5)
    beq.b .patches
    tst.w o_npatch(a5)
    beq.b .patches
    lea.l mapexactpatchmsg(pc),a0
    bra refuse0
.patches
    lea.l o_patch(a5),a1
    move.w o_npatch(a5),d2
    bra.b .patchin
.patch
    movea.l (a1)+,a0
    move.l k_sum(a5),d0
    bsr loadpatch
.patchin
    dbra d2,.patch
    bsr cpu
    cmpi.w #2,d0
    bhs.b .cpu020
    move.l d0,g_args(a5)
    lea.l mapcpumsg(pc),a0
    bra refuseargs
.cpu020
    bsr mmukind
    cmpi.w #KICKMMU_68040,d0
    bne.b .not040
    lea.l map040msg(pc),a0
    bra refuse0
.not040
    cmpi.w #KICKMMU_68030,d0
    bne.b .mmuoff
    bsr translates
    tst.l d0
    beq.b .mmuoff
    bsr readtc
    tst.l d0
    bpl.b .mmuoff
    move.l d0,g_args(a5)
    lea.l maptcmsg(pc),a0
    bra refuseargs
.mmuoff
    bsr mapram
    move.l d0,d5
    lea.l g_args(a5),a1
    move.l d5,(a1)+
    addi.l #KICKWINDOW,d0
    move.l d0,(a1)+
    lea.l mapramsmsg(pc),a0
    bsr printargs
    move.l #KICKWINDOW,d0
    moveq.l #MEMF_FAST|MEMF_PUBLIC,d1
    bsr tempalloc
    move.l d0,d4
    movea.l d0,a0
    lea.l k_src(a5),a2
    moveq.l #0,d1
    move.l d6,d2
    bsr fetch
    move.l d6,d0
    bsr undoorder
    move.l k_sum(a5),d1
    bsr intact
    bsr closesources
    tst.w o_exact(a5)
    beq.b .prepare
    lea.l mapexactmsg(pc),a0
    bsr puts
    bra .prepared
.prepare
    move.l k_base(a5),d1
    bsr keymapsites
    move.w g_nkeymap(a5),d1
    bmi.b .nowack
    cmpi.w #1,d1
    beq.b .wack
    ext.l d1
    move.l d1,g_args(a5)
    lea.l keymapmsg,a0
    bra refuseargs
.wack
    move.l g_keymap(a5),d1
    clr.l 0(a0,d1.l)
.nowack
    move.l k_base(a5),d1
    bsr applypatchfiles
    movea.l a0,a2
    move.l d0,d7
    bsr romfixes
    bsr resum
    lea.l g_args(a5),a1
    moveq.l #0,d1
    move.w g_nkeymap(a5),d1
    bpl.b .keymaps
    moveq.l #0,d1
.keymaps
    move.l d1,(a1)+
    move.w g_nromfix(a5),d1
    move.l d1,(a1)+
    move.w g_nfilewrites(a5),d1
    move.l d1,(a1)+
    move.l -SUMOFFSET(a0,d0.l),(a1)+
    lea.l mappatchedmsg(pc),a0
    bsr printargs
.prepared
;A 256K ROM answers twice in the 512K window, so its image fills it twice.
    cmpi.l #KICKWINDOW,d6
    beq.b .filled
    movea.l d4,a0
    movea.l d4,a1
    adda.l d6,a1
    move.l d6,d0
    jsr _LVOCopyMem(a6)
.filled
;A window that holds this image already gains nothing from a reset, and a Startup-Sequence running this line at every boot would never get past it.
    tst.w o_force(a5)
    bne.b .write
    movea.l d4,a0
    lea.l $1000000-KICKWINDOW,a1
    move.l #KICKWINDOW/4,d0
.same
    cmpm.l (a0)+,(a1)+
    bne.b .write
    subq.l #1,d0
    bne.b .same
    lea.l mapsamemsg(pc),a0
    bsr puts
    move.w #1,g_idle(a5)
    movem.l (sp)+,d2-d7/a2-a4
    moveq.l #0,d0
    rts
.write
    bsr settle
    beq.b .settled
    lea.l mapnotnowmsg(pc),a0
    bsr puts
    movem.l (sp)+,d2-d7/a2-a4
    moveq.l #RETURN_WARN,d0
    rts
.settled
    lea.l maprommodule,a4
    lea.l g_args(a5),a1
    move.l d4,(a1)+
    move.l a4,(a1)+
    move.l d5,(a1)+
    move.l k_entry(a5),(a1)+
    lea.l mapgoingmsg(pc),a0
    bsr printargs
    tst.w o_dryrun(a5)
    beq.b .go
    jmp dryend
.go
    bsr shut
    movea.l d4,a0
    movea.l d5,a1
    lea.l $1000000-KICKWINDOW,a2
    movea.l k_entry(a5),a3
    move.l #KICKWINDOW,d0
    jsr (a4)
;Back only where the window did not read back what was written, so no reset comes: the disks get their Inhibits lifted.
    move.l d0,-(sp)
    bsr unshut
    bsr unsettle
    move.l (sp)+,d0
    lea.l g_args(a5),a1
    move.l d0,(a1)+
    move.l d5,(a1)+
    lea.l mapbackmsg(pc),a0
    bra refuseargs
;d0 = the RAM findmap finds, or no return: the refusal names what it found instead.
mapram:
    bsr.b findmap
    tst.l d0
    bne.b .found
    tst.l d1
    bne.b .unlike
    lea.l mapnoramsg(pc),a0
    bra refuse0
.unlike
    move.l d1,g_args(a5)
    lea.l mapunlikemsg(pc),a0
    bra refuseargs
.found
    rts
;d0 = the RAM a board shows in the ROM window, as a Blizzard's MapROM does, or 0 with d1 the last header that spans a power of two with it, or 0 for none: its firmware lists its RAM less the top 512K it shows there, and a SIMM's size is a power of two, so the header and that 512K span one.
;Taken where that 512K reads as the window does, compared a longword at a time so that what is not a copy stops at its first.
findmap:
    movem.l d2-d3/a0-a2,-(sp)
    moveq.l #0,d3
    jsr _LVOForbid(a6)
    movea.l EXECMEMLIST(a6),a2
.head
    tst.l LN_SUCC(a2)
    beq.b .none
    moveq.l #MEMF_FAST,d0
    and.w MH_ATTRIBUTES(a2),d0
    beq.b .next
    move.l MH_UPPER(a2),d0
    move.l d0,d1
    sub.l MH_LOWER(a2),d1
    addi.l #MH_SIZE+KICKWINDOW,d1
    move.l d1,d2
    subq.l #1,d2
    and.l d1,d2
    bne.b .next
    move.l d0,d3
    movea.l d0,a0
    lea.l $1000000-KICKWINDOW,a1
    move.l #KICKWINDOW/4,d1
.same
    cmpm.l (a0)+,(a1)+
    bne.b .next
    subq.l #1,d1
    bne.b .same
    jsr _LVOPermit(a6)
    move.l d3,d0
    move.l d3,d1
    bra.b .out
.next
    movea.l LN_SUCC(a2),a2
    bra.b .head
.none
    jsr _LVOPermit(a6)
    moveq.l #0,d0
    move.l d3,d1
.out
    movem.l (sp)+,d2-d3/a0-a2
    rts
;d0 = this 68030's TC; only once translates has found an MMU, since a 68EC030 has no TC to read.
readtc:
    move.l a5,-(sp)
    lea.l .super(pc),a5
    jsr _LVOSupervisor(a6)
    movea.l (sp)+,a5
    rts
.super
    machine 68030
    subq.l #4,sp
    pmove tc,(sp)
    machine 68000
    move.l (sp)+,d0
    rte
mapnoimagemsg:
    dc.b "MAPROM needs the image's path",10,0
maphunkmsg:
    dc.b "%s is a hunk ROM, which its own relocations place: KICK takes it, where MAPROM takes an image built for the ROM window",10,0
mapwholemsg:
    dc.b "%s: a 1 MB ROM, of which the kickstart half is taken, as the board's own copy at power-on takes it; the extended half is left out, since MapROM shows memory exec hands out at $E00000, so the modules it holds are in no boot unless loaded from disk",10,0
mapexactpatchmsg:
    dc.b "EXACT writes the image as the file holds it, so it takes no PATCH",10,0
mapexactmsg:
    dc.b "  EXACT: written as the file holds it, with no keymap patch, patch set or ROM fix",10,0
mapsizemsg:
    dc.b "%s is %ld bytes, not a 256K or 512K kickstart image",10,0
mapimagemsg:
    dc.b "%s: %ldK, version %ld.%ld, for $%08lx, entry $%08lx, checksum $%08lx, %s",10,0
mapcpumsg:
    dc.b "the CPU is a 680%ld0, and MAPROM's routine clears and stops the caches as a 68020's or 68030's are",10,0
map040msg:
    dc.b "the CPU is a 68040 or 68060, and MAPROM's routine clears and stops the caches as a 68020's or 68030's are",10,0
maptcmsg:
    dc.b "the MMU translates (TC $%08lx), as under 3.2's mmu.library, which maps the board's RAM away from where MapROM shows it: run MAPROM where the MMU is off",10,0
mapnoramsg:
    dc.b "no fast memory header spans a power of two with the 512K above it, which is how a Blizzard's MapROM leaves the RAM it shows in the ROM window out of the memory list: MapROM is off, or there is none",10,0
mapunlikemsg:
    dc.b "the 512K above $%08lx does not read as the ROM window does, so the board does not show it there",10,0
mapramsmsg:
    dc.b "  MapROM: the board's RAM at $%08lx..$%08lx shows at $00f80000..$01000000, out of the memory list",10,0
mappatchedmsg:
    dc.b "  patched: keymap %ld, ROM fixes %ld, %ld write(s) from PATCH files, checksum now $%08lx",10,0
mapgoingmsg:
    dc.b "  staged at $%08lx; the routine at $%08lx writes it over $%08lx, reads it back through the window and resets into $%08lx, where it stays through every reset until the Amiga is switched off or another image is written over it",10,0
mapbackmsg:
    dc.b "the window read back unlike what was written, first at $%08lx, so the board does not show $%08lx there after all: nothing was kicked, and the ROM is as it was",10,0
mapsamemsg:
    dc.b "The ROM window holds exactly this image already, so nothing was written and there is no reset: FORCE writes it again.",10,0
mapnotnowmsg:
    dc.b "Nothing was written to the board's RAM.",10,0
    even
