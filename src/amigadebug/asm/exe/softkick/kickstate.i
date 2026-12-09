;Reading the kick state the host's SoftKick reads: the memory list, the running kickstart, the stub, its block and the Kick triple. a6 is ExecBase on entry to every routine here and on exit.
;d0 = an address; d1 = -1 for memory the motherboard decodes (chip below 2 MB, slow), which answers before autoconfig, else 0.
earlyram:
    cmpi.l #$200000,d0
    blo.b .yes
    cmpi.l #SLOWBASE,d0
    blo.b .no
    cmpi.l #SLOWEND,d0
    bhs.b .no
.yes
    moveq.l #-1,d1
    rts
.no
    moveq.l #0,d1
    rts
;a0 = a MemHeader; d0 = its kind as an index into MEMTYPES' order: 0 fast32, 1 fast, 2 slow, 3 chip. From the list alone, as executils.memtype decides it.
memtype:
    moveq.l #3,d0
    btst.b #1,MH_ATTRIBUTES+1(a0)
    bne.b .typed
    moveq.l #0,d0
    cmpi.l #$1000000,MH_LOWER(a0)
    bhs.b .typed
    moveq.l #1,d0
    cmpi.l #SLOWBASE,MH_LOWER(a0)
    blo.b .typed
    cmpi.l #SLOWEND,MH_LOWER(a0)
    bhs.b .typed
    moveq.l #2,d0
.typed
    rts
;d0 = an address, d1 = a size; d0 = -1 when one MemHeader spans the whole range, else 0. Not the same as memory answering there: a prepare boot leaves the bank present and in no MemHeader.
covered:
    movem.l d2/a0,-(sp)
    move.l d0,d2
    add.l d1,d2
    jsr _LVOForbid(a6)
    movea.l EXECMEMLIST(a6),a0
.head
    tst.l LN_SUCC(a0)
    beq.b .none
    cmp.l MH_LOWER(a0),d0
    blo.b .on
    cmp.l MH_UPPER(a0),d2
    bhi.b .on
    jsr _LVOPermit(a6)
    moveq.l #-1,d0
    bra.b .done
.on
    movea.l LN_SUCC(a0),a0
    bra.b .head
.none
    jsr _LVOPermit(a6)
    moveq.l #0,d0
.done
    movem.l (sp)+,d2/a0
    tst.l d0
    rts
;d0 = the 512K window the running kickstart answers in, the running image's.
runningkick:
    move.l d1,-(sp)
    bsr.b runningimage
    andi.l #KICKMASK,d0
    move.l (sp)+,d1
    rts
;d0 = the running image's base, d1 = its size, or 0 when neither size's own size field agrees, in which case d0 is the window exec's own name string lies in.
;A kick whose exec lies apart from its image, or which the MMU maps over the ROM, answers the image its stub names. g_mapped = the ROM window the name lies in when the MMU maps a kick there, else 0.
runningimage:
    movem.l d2-d3/a0,-(sp)
    clr.l g_mapped(a5)
    bsr.b kickblock
    beq.b .window
    subq.l #1,d0
    bne.b .mapped
    move.l COLDKICK_OFF_BASE(a0),d0
    move.l COLDKICK_OFF_SPAN(a0),d1
    bra.b .found
.mapped
    move.l LN_NAME(a6),d0
    andi.l #KICKMASK,d0
    move.l d0,g_mapped(a5)
    move.l COLDKICK_OFF_BASE(a0),d0
    addi.l #KICKMMU_SIZE,d0
    move.l COLDKICK_OFF_SIZE(a0),d1
    subi.l #KICKMMU_SIZE,d1
    bra.b .found
.window
    move.l LN_NAME(a6),d2
    move.l #KICKWINDOW,d1
.size
    move.l d1,d3
    subq.l #1,d3
    not.l d3
    move.l d2,d0
    and.l d3,d0
    movea.l d0,a0
    adda.l d1,a0
    cmp.l -SIZEOFFSET(a0),d1
    beq.b .found
    lsr.l #1,d1
    cmpi.l #KICKWINDOW/2,d1
    bhs.b .size
    move.l d2,d0
    andi.l #KICKMASK,d0
    moveq.l #0,d1
.found
    movem.l (sp)+,d2-d3/a0
    rts
;a0 = the block of the running kick when exec's name lies outside the image, found as the host finds it: KickTagPtr's array, else among the first Residents, where the block's own ranks, so a one-shot kick is found too.
;d0 = 1 when its stub names an exec holding the name, 2 when the name lies in ROM space and the visible header at $F80004 names the routine the block's MMU area names, which no socket ROM's does; d0 = 0 and a0 = 0 with Z set when neither.
kickblock:
    movem.l d1-d3/a1-a2,-(sp)
    move.l LN_NAME(a6),d2
    move.l KickTagPtr(a6),d0
    beq.b .residents
    bclr.l #31,d0
    subi.l #KICKBLOCK_TAGS,d0
    bsr.b .judge
    bne.b .done
.residents
    movea.l ResModules(a6),a2
    moveq.l #RESIDENTHEAD-1,d3
.resident
    move.l (a2)+,d0
    beq.b .none
    bmi.b .none
    subi.l #KICKBLOCK_RESIDENT+KICKRESIDENT_OFF_ROMTAG,d0
    bsr.b .judge
    bne.b .done
    dbra d3,.resident
.none
    suba.l a0,a0
    moveq.l #0,d0
.done
    movem.l (sp)+,d1-d3/a1-a2
    tst.l d0
    rts
.judge
    movea.l d0,a0
    bsr.b stubin
    beq.b .no
    move.l COLDKICK_OFF_EXEC(a0),d0
    beq.b .rom
    cmp.l d0,d2
    blo.b .rom
    add.l COLDKICK_OFF_EXECSIZE(a0),d0
    cmp.l d0,d2
    bhs.b .rom
    moveq.l #1,d0
    rts
.rom
    cmpi.l #$F00000,d2
    bhs.b .inrom
    cmpi.l #$E00000,d2
    blo.b .no
    cmpi.l #$E80000,d2
    bhs.b .no
.inrom
    movea.l COLDKICK_OFF_BASE(a0),a1
    move.l a1,d0
    addi.l #KICKMMU_ENTRY,d0
    cmp.l 4(a1),d0
    bne.b .no
    cmp.l $F80004,d0
    bne.b .no
    moveq.l #2,d0
    rts
.no
    moveq.l #0,d0
    rts
;a0 = a candidate block; d0 = a0 when a coldkick stub starts there, else 0, with the flags set from it.
;Only chip and slow as exec sized them are read, where every block lies: under an MMU that maps only what its exec lists, as AROS's does, a read past either is a bus fault.
stubin:
    move.l a0,d0
    bmi.b .not
    addi.l #KICKBLOCK_SIZE,d0
    cmp.l MaxLocMem(a6),d0
    bls.b stubinfo
    cmpa.l #SLOWBASE,a0
    blo.b .not
    cmp.l MaxExtMem(a6),d0
    bls.b stubinfo
.not
    moveq.l #0,d0
    rts
;a0 = an address; d0 = a0 when a coldkick stub starts there, else 0, with the flags set from it.
stubinfo:
    move.l a0,d0
    btst.l #0,d0
    bne.b .not
    cmpi.l #COLDKICK_MAGIC,COLDKICK_OFF_MAGIC(a0)
    beq.b .is
.not
    moveq.l #0,d0
.is
    tst.l d0
    rts
;d0 = what ColdCapture holds, d1 = the same when it is one of our stubs, else 0.
armed:
    move.l a0,-(sp)
    move.l ColdCapture(a6),d0
    moveq.l #0,d1
    tst.l d0
    beq.b .done
    movea.l d0,a0
    move.l d0,-(sp)
    bsr stubinfo
    move.l d0,d1
    move.l (sp)+,d0
.done
    movea.l (sp)+,a0
    rts
;a0 = the kick block whose stub names the running image, found as the host's findstub finds it, or ColdCapture's stub when a kick is armed but not yet booted; 0 when neither.
;stubin reads only chip and slow, where every block the host or this tool places lives: a ROM kickstart's window has I/O and ROM space for neighbours.
findstub:
    movem.l d0-d4/a1,-(sp)
    bsr kickblock
    bne.b .done
    bsr runningkick
    move.l d0,d3
    move.l d0,d4
    subi.l #KICKBLOCK_SIZE,d4
    bsr.b .try
    move.l d3,d4
    addi.l #KICKWINDOW/2-KICKBLOCK_SIZE,d4
    bsr.b .try
    jsr _LVOForbid(a6)
    movea.l EXECMEMLIST(a6),a1
.head
    tst.l LN_SUCC(a1)
    beq.b .heads
    move.l MH_LOWER(a1),d0
    bsr earlyram
    beq.b .nexthead
    move.l MH_UPPER(a1),d4
    jsr _LVOPermit(a6)
    bsr.b .try
    jsr _LVOForbid(a6)
.nexthead
    movea.l LN_SUCC(a1),a1
    bra.b .head
.heads
    jsr _LVOPermit(a6)
    bsr armed
    movea.l d1,a0
    bra.b .done
.try
    movea.l d4,a0
    bsr stubin
    beq.b .tried
    move.l COLDKICK_OFF_BASE(a0),d0
    andi.l #KICKMASK,d0
    cmp.l d0,d3
    blo.b .tried
    move.l COLDKICK_OFF_BASE(a0),d0
    add.l COLDKICK_OFF_SIZE(a0),d0
    cmp.l d0,d3
    bhs.b .tried
    addq.l #4,sp
.done
    movem.l (sp)+,d0-d4/a1
    move.l a0,-(sp)
    tst.l (sp)+
    rts
.tried
    rts
;Copies the memory list into g_heads under Forbid, so it can be read while printing, which breaks a Forbid; g_nheads = how many.
snapheads:
    movem.l d0-d1/a0-a1,-(sp)
    lea.l g_heads(a5),a1
    moveq.l #0,d1
    jsr _LVOForbid(a6)
    movea.l EXECMEMLIST(a6),a0
.head
    tst.l LN_SUCC(a0)
    beq.b .heads
    cmpi.w #MAXHEADS,d1
    bhs.b .heads
    move.l a0,HD_NODE(a1)
    move.l MH_LOWER(a0),HD_LOWER(a1)
    move.l MH_UPPER(a0),HD_UPPER(a1)
    move.l MH_FREE(a0),HD_FREE(a1)
    move.w MH_ATTRIBUTES(a0),HD_ATTRIBUTES(a1)
    move.b LN_PRI(a0),HD_PRI(a1)
    move.l LN_NAME(a0),HD_NAME(a1)
    bsr memtype
    move.b d0,HD_TYPE(a1)
    lea.l HD_SIZE(a1),a1
    addq.w #1,d1
    movea.l LN_SUCC(a0),a0
    bra.b .head
.heads
    jsr _LVOPermit(a6)
    move.w d1,g_nheads(a5)
    movem.l (sp)+,d0-d1/a0-a1
    rts
;a0 = a module guard's base; d0 = -1 when one is there, else 0.
guardinfo:
    moveq.l #0,d0
    move.l a0,d1
    ble.b .not
    btst.l #0,d1
    bne.b .not
    cmpi.l #KICKGUARD_MAGIC,KICKGUARD_OFF_MAGIC(a0)
    bne.b .not
    moveq.l #-1,d0
.not
    tst.l d0
    rts
;a0 = a RomTag; a0 = the claimer it belongs to and d0 = -1, or d0 = 0.
claiminfo:
    moveq.l #0,d0
    move.l a0,d1
    subi.l #KICKCLAIM_OFF_ROMTAG,d1
    bmi.b .not
    btst.l #0,d1
    bne.b .not
    movea.l d1,a0
    cmpi.l #KICKCLAIM_MAGIC,KICKCLAIM_OFF_MAGIC(a0)
    bne.b .not
    moveq.l #-1,d0
.not
    tst.l d0
    rts
;a0 = a cursor into a KickTag array; d0 = the next Resident, 0 at the end, a0 past it. A set bit 31 continues the array at the rest of the longword, which is the link and not a Resident.
nexttag:
    move.l a0,d0
    beq.b .end
.next
    move.l (a0)+,d0
    beq.b .end
    bclr.l #31,d0
    beq.b .tag
    movea.l d0,a0
    bra.b .next
.tag
    tst.l d0
    rts
.end
    suba.l a0,a0
    moveq.l #0,d0
    rts
;a0 = KickTagPtr, a1 = KickMemPtr; d0 = the sum the receiving exec compares with KickCheckSum. Commodore's: from -1, each MemList's own 2*ml_NumEntries+4 longwords, then every Resident and never a continuation.
sumkick:
    movem.l d1-d2/a0-a2,-(sp)
    moveq.l #-1,d0
.list
    move.l a1,d1
    beq.b .tags
    movea.l a1,a2
    move.w MEMLIST_NUMENTRIES(a1),d1
    add.w d1,d1
    addq.w #4-1,d1
.long
    add.l (a2)+,d0
    dbra d1,.long
    movea.l (a1),a1
    bra.b .list
.tags
    move.l d0,d2
.tag
    bsr nexttag
    add.l d0,d2
    tst.l d0
    bne.b .tag
    move.l d2,d0
    movem.l (sp)+,d1-d2/a0-a2
    rts
;The same for AROS (rom/exec/sumkickdata.c): from 0, every longword of the array, links included, then six longwords of each MemList, and a zero total with anything summed becomes -1.
sumkickaros:
    movem.l d1-d2/a0-a1,-(sp)
    moveq.l #0,d0
    moveq.l #0,d2
    move.l a0,d1
    beq.b .lists
.entry
    move.l (a0)+,d1
    beq.b .lists
    add.l d1,d0
    bclr.l #31,d1
    bne.b .link
    moveq.l #-1,d2
    bra.b .entry
.link
    movea.l d1,a0
    bra.b .entry
.lists
    move.l a1,d1
    beq.b .summed
    moveq.l #-1,d2
    moveq.l #MEMLIST_ENTRY/4-1,d1
.long
    add.l (a1)+,d0
    dbra d1,.long
    movea.l -MEMLIST_ENTRY(a1),a1
    bra.b .lists
.summed
    tst.l d2
    beq.b .done
    tst.l d0
    bne.b .done
    moveq.l #-1,d0
.done
    movem.l (sp)+,d1-d2/a0-a1
    rts
;d0 = the sum KickCheckSum must hold for the running triple, Commodore's or AROS's by the running exec.
triplesum:
    movem.l a0-a1,-(sp)
    movea.l KickTagPtr(a6),a0
    movea.l KickMemPtr(a6),a1
    cmpi.w #AROSEXEC,LIB_VERSION(a6)
    bhs.b .aros
    bsr sumkick
    bra.b .done
.aros
    bsr sumkickaros
.done
    movem.l (sp)+,a0-a1
    rts
;d0 = the complement of the word sum of the 24 words from SoftVer, which is what ChkSum must hold for the next reset to keep this ExecBase.
sysvarsum:
    move.l a0,-(sp)
    lea.l SoftVer(a6),a0
    moveq.l #0,d0
    moveq.l #24-1,d1
.word
    add.w (a0)+,d0
    dbra d1,.word
    not.w d0
    movea.l (sp)+,a0
    rts
;Refits ChkSum after the captures or MaxLocMem change. Below 36 with CoolCapture set, MaxLocMem above 512K is first held at $80000, as the host does, since a 1.x exec rebuilds itself otherwise.
setsysvars:
    cmpi.w #36,LIB_VERSION(a6)
    bhs.b .sum
    tst.l CoolCapture(a6)
    beq.b .sum
    cmpi.l #$80000,MaxLocMem(a6)
    bls.b .sum
    move.l #$80000,MaxLocMem(a6)
.sum
    bsr.b sysvarsum
    move.w d0,ChkSum(a6)
    rts
;Leaves ChkSum wrong by construction, so the next reset rebuilds ExecBase and everything still living there goes with it.
spoilsysvars:
    bsr.b sysvarsum
    not.w d0
    move.w d0,ChkSum(a6)
    rts
;Z clear when the socket ROM tests the A3000's and A4000's cold-boot flag in its first $400 bytes, as btst #7,$DE0002. d0 = that answer.
coldbootflag:
    movem.l d1/a0,-(sp)
    bsr socketrom
    lea.l 32(a0),a0
    move.w #($400-8)/2,d1
    moveq.l #1,d0
.scan
    cmpi.l #$08390007,(a0)
    bne.b .next
    cmpi.l #GARYCOLDBOOT,4(a0)
    beq.b .done
.next
    addq.l #2,a0
    dbra d1,.scan
    moveq.l #0,d0
.done
    movem.l (sp)+,d1/a0
    tst.l d0
    rts
;Clears the cold-boot flag an unkick leaves set, over which a socket that tests it would drop ExecBase and whatever was just armed in it.
warmboot:
    move.l d0,-(sp)
    bsr.b coldbootflag
    beq.b .none
    bclr.b #7,GARYCOLDBOOT
.none
    move.l (sp)+,d0
    rts
;d0 = which of the stub's two MMU-off sequences this CPU runs, KICKMMU_68030, KICKMMU_68040 or 0: by AttnFlags from exec 36 on. An older exec calls a 68030 and a 68040 a 68020, so there the CPU is asked.
mmukind:
    move.l d1,-(sp)
    bsr.b cpu
    moveq.l #0,d1
    cmpi.w #2,d0
    blo.b .kind
    bhi.b .known
    cmpi.w #36,LIB_VERSION(a6)
    bhs.b .kind
    bsr mmuprobe
    move.w d0,d1
    bra.b .kind
.known
    cmpi.w #3,d0
    beq.b .is030
    moveq.l #KICKMMU_68040,d1
    bra.b .kind
.is030
    moveq.l #KICKMMU_68030,d1
.kind
    move.l d1,d0
    move.l (sp)+,d1
    rts
;a0 = the socket ROM as the hardware holds it, read once into the globals: its top 32 bytes, then its first $400. A 68030 reads it through socketsnap with translation off for the moment, since a mapped kick shows its image at those addresses.
socketrom:
    lea.l g_socket(a5),a0
    tst.w g_socketread(a5)
    bne.b .done
    movem.l d0/a0/a2,-(sp)
    bsr.b mmukind
    cmpi.w #KICKMMU_68030,d0
    bne.b .plain
    bsr socketsnap
    bra.b .read
.plain
    bsr socketcopy
.read
    move.w #1,g_socketread(a5)
    movem.l (sp)+,d0/a0/a2
.done
    rts
;d0 = the socket ROM's version, from its header.
socketversion:
    move.l a0,-(sp)
    bsr.b socketrom
    moveq.l #0,d0
    move.w 32+12(a0),d0
    movea.l (sp)+,a0
    rts
;d0 = the socket ROM's own bare reset, just before the start its header names: $FC00D0 under 1.2 and 1.3, $F800D0 under 2.04 and 3.1. 0 where no reset is there.
socketreset:
    movem.l d1/a0,-(sp)
    bsr.b socketrom
    move.l 32+4(a0),d0
    subq.l #2,d0
;Its offset in the snapshot's first $400: the address less the ROM's base, which is 16 MB less its size.
    move.l d0,d1
    add.l 12(a0),d1
    sub.l #$1000000,d1
    cmp.l #$400-2,d1
    bhs.b .none
    cmpi.w #$4E70,32(a0,d1.w)
    beq.b .found
.none
    moveq.l #0,d0
.found
    movem.l (sp)+,d1/a0
    rts
;d0 = 1 where this 68030's MMU translates, asked of the MMU itself by mmutest, which the host runs too; 0 where it does not.
translates:
    movem.l d1/a0-a1,-(sp)
    move.l #MMUTEST_SIZE,d0
    moveq.l #MEMF_PUBLIC,d1
    jsr _LVOAllocMem(a6)
    tst.l d0
    bne.b .room
    lea.l g_args(a5),a1
    move.l #MMUTEST_SIZE,(a1)+
    lea.l mmutestmemmsg(pc),a0
    bra refuseargs
.room
    movea.l d0,a0
    move.l d0,-(sp)
    bsr mmutest
    movea.l (sp)+,a1
    move.l d0,-(sp)
    move.l #MMUTEST_SIZE,d0
    jsr _LVOFreeMem(a6)
    move.l (sp)+,d0
    movem.l (sp)+,d1/a0-a1
    rts
mmutestmemmsg:
    dc.b "no %ld bytes free for the test of whether the MMU translates.",10,0
    even
;d0 = the CPU from AttnFlags: 0 for a 68000, 1 a 68010, 2 a 68020, 3 a 68030, 4 a 68040, 5 a 68060.
cpu:
    move.w AttnFlags(a6),d1
    moveq.l #5,d0
    btst.l #7,d1
    bne.b .is
    moveq.l #4,d0
    btst.l #3,d1
    bne.b .is
    moveq.l #3,d0
    btst.l #2,d1
    bne.b .is
    moveq.l #2,d0
    btst.l #1,d1
    bne.b .is
    moveq.l #1,d0
    btst.l #0,d1
    bne.b .is
    moveq.l #0,d0
.is
    rts
;d0 = the check coldkick and kickguard use here: Fletcher-64W on a 68000 or 68010, CRC-32 on anything faster.
checkmethod:
    bsr.b cpu
    cmpi.w #2,d0
    blo.b .fletcher
    moveq.l #CHECK_CRC32,d0
    rts
.fletcher
    moveq.l #CHECK_FLETCHER,d0
    rts
;a0 = a kick block, or 0 to use the running one's; a0 = the kickfault record found by its magic in the block's free space, or 0. Only the free space: kickresident carries the magic as its compare's operand.
findfault:
    movem.l d0-d1,-(sp)
    move.l a0,d0
    bne.b .block
    bsr findstub
    move.l a0,d0
    bne.b .block
    cmpi.l #COLDKICK_TRAILMAGIC,COLDKICK_TRAIL.w
    bne.b .none
    move.l COLDKICK_TRAIL+COLDKICK_TRAIL_BASE.w,d0
    beq.b .none
.block
    movea.l d0,a0
    bsr earlyram
    beq.b .none
    lea.l KICKBLOCK_FREE(a0),a0
    move.w #(KICKBLOCK_SIZE-KICKBLOCK_FREE)/2-2,d1
.scan
    cmpi.l #KICKFAULT_MAGIC,(a0)
    beq.b .found
    addq.l #2,a0
    dbra d1,.scan
.none
    suba.l a0,a0
.found
    movem.l (sp)+,d0-d1
    rts
;a0 = a KickTag array; a0 = the record kickfault keeps straight after its Resident, when one of the tags is kickfault and the magic is there, else 0.
faultmodule:
    movem.l d0-d1/a1-a2,-(sp)
.tag
    bsr nexttag
    tst.l d0
    beq.b .none
    movea.l d0,a1
    move.l RT_NAME(a1),d1
    beq.b .tag
    movea.l d1,a2
    lea.l kickfaultname(pc),a1
.char
    cmpm.b (a1)+,(a2)+
    bne.b .tag
    tst.b -1(a1)
    bne.b .char
    movea.l d0,a1
    lea.l RT_SIZEOF(a1),a1
    cmpi.l #KICKFAULT_MAGIC,KICKFAULT_OFF_MAGIC(a1)
    bne.b .tag
    movea.l a1,a0
    bra.b .done
.none
    suba.l a0,a0
.done
    movem.l (sp)+,d0-d1/a1-a2
    rts
kickfaultname:
    dc.b "kickfault",0
    even
;d0 = the Resident AmigaOS 3.9's ROM update leaves, or 0 with Z set; only exec 40 to 45 can carry it. Keeps every register but d0-d1/a0-a1.
romupdate:
    move.l a6,-(sp)
    movea.l $4.w,a6
    moveq.l #0,d0
    cmpi.w #40,LIB_VERSION(a6)
    blo.b .done
    cmpi.w #45,LIB_VERSION(a6)
    bhi.b .done
    lea.l romupdatename(pc),a1
    jsr _LVOFindResident(a6)
.done
    movea.l (sp)+,a6
    tst.l d0
    rts
;After a foreign ColdCapture is reported: with that update resident, exec 45 is its exec update, which SetPatch keeps there across warm reboots and puts back over a kick's stub.
setpatchnote:
    movem.l d0-d1/a0-a1/a6,-(sp)
    movea.l $4.w,a6
    cmpi.w #45,LIB_VERSION(a6)
    blo.b .done
    bsr.b romupdate
    beq.b .done
    moveq.l #0,d0
    move.w LIB_REVISION(a6),d0
    move.l d0,-(sp)
    move.w LIB_VERSION(a6),d0
    move.l d0,-(sp)
    lea.l setpatchexecmsg(pc),a0
    movea.l sp,a1
    bsr print
    addq.l #8,sp
.done
    movem.l (sp)+,d0-d1/a0-a1/a6
    rts
;Before a kick and in the status: the update installed without its exec, which the kicked system's SetPatch installs again.
updatewarning:
    movem.l d0-d1/a0-a1/a6,-(sp)
    movea.l $4.w,a6
    cmpi.w #45,LIB_VERSION(a6)
    bhs.b .done
    bsr.b romupdate
    beq.b .done
    lea.l updatewarnmsg(pc),a0
    bsr puts
.done
    movem.l (sp)+,d0-d1/a0-a1/a6
    rts
romupdatename:
    dc.b "AmigaOS ROM Update",0
setpatchexecmsg:
    dc.b "It holds exec %ld.%ld, the exec update AmigaOS 3.9's SetPatch installs: a warm reboot keeps it, and SetPatch puts it back over a kick's own. Give SetPatch NOROMUPDATE in S:Startup-Sequence, switch the Amiga off and on, and kick then",10,0
updatewarnmsg:
    dc.b "WARNING: AmigaOS 3.9's ROM update is installed, and the SetPatch that installed it will install it again on the kicked system, which can leave it rebooting over and over. Give SetPatch NOROMUPDATE in S:Startup-Sequence, switch the Amiga off and on, and kick then",10,0
    even
