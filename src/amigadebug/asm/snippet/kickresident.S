    include "stublayout.i"
RTC_MATCHWORD equ $4afc
SERPER equ $dff032
SERDAT equ $dff030
SERDATR equ $dff018
RTF_COLDSTART equ 1
NT_UNKNOWN equ 0
ln_Name equ 10
LIB_NEGSIZE equ 16 ;the size of the jump table, so a missing LVO can be detected rather than jumped into
ColdCapture equ 42
KickMemPtr equ 546
KickTagPtr equ 550
KickCheckSum equ 554
SoftVer equ 34 ;first of the 24 words the ExecBase checksum covers
ChkSum equ 82 ;and where it is stored, just past them
_LVOAddMemList equ -618
_LVOAllocAbs equ -204
_LVOForbid equ -132
_LVOPermit equ -138
_LVOSupervisor equ -30
_LVOFreeMem equ -210
_LVOSetFunction equ -420
LibList equ 378
EB_BOARDLIST equ 60 ;expansion.library's ConfigDevs, as 2.04, 3.1 and 3.2.2 lay out ExpansionBase
cd_Flags equ 14
cd_Type equ 16 ;er_Type, inside cd_Rom
cd_Product equ 17
cd_Manufacturer equ 20
cd_BoardAddr equ 32
cd_BoardSize equ 36
CDF_SHUTUP equ 1
CDF_BADMEMORY equ 4
ERT_TYPEMASK equ $c0
ERT_ZORROII equ $c0
PATTERN equ $a55a3cc3 ;written at a board's base, its complement beside it, before the memory is believed
;The module the incoming kickstart runs at RTF_COLDSTART, reached through KickTagPtr. It exists because autoconfig answers once per power-on: a board configured before the kick stays silent through the new exec's scan, so its memory is simply absent unless something puts it back. It is also what makes a kick survive a reset, by putting the stub back in ColdCapture on the way past.
;Entered as a subroutine with a6 = SysBase, and THAT IS THE TARGET'S EXEC, not the host's, so nothing here may assume an LVO exists without checking.
;The data leads the code behind no jump at all, since exec enters at rt_Init and never at offset 0.
start:
    dc.l KICKRESIDENT_MAGIC
    dc.w 0 ;flags, patched at install
    dc.w 0 ;how far we got, so a boot whose memory did not come back can say why
romtag:
    dc.w RTC_MATCHWORD
    dc.l 0 ;rt_MatchTag, patched: exec only accepts a tag that points at itself
    dc.l 0 ;rt_EndSkip, patched
    dc.b RTF_COLDSTART
    dc.b 1 ;rt_Version
    dc.b NT_UNKNOWN ;as alert.hook, strap and diag init are: a module that only runs code
    dc.b KICKRESIDENT_PRI
    dc.l 0 ;rt_Name, patched to a string the host wrote into the block
    dc.l 0 ;rt_IdString, patched
    dc.l 0 ;rt_Init, patched
;Two more entries at fixed offsets, so the host can point at them, each a jmp d16(pc) that vasm cannot shorten: the RTF_SINGLETASK one a RomTag in the kicked image enters, and the check the stub calls at ColdCapture.
early:
    jmp earlyinit(pc)
accept:
    jmp placed(pc)
init:
    movem.l d2-d4/a2-a4,-(sp)
    lea start(pc),a2
    move.w #KICKRESIDENT_ENTERED,KICKRESIDENT_OFF_PROGRESS(a2)
    lea -KICKBLOCK_RESIDENT(a2),a3 ;the kick block, whose first bytes are the coldkick stub and its fields
    moveq #KICKRESIDENT_MARK-256,d1 ;205
    bsr sendmark
;Nothing at all unless this really is the kicked image running. An accepted triple is written back into every ExecBase the machine builds afterwards and survives each warm reset, so without this the module also runs on ordinary ROM boots and re-adds a board expansion.library has already added, which mangles the free list. Measured: that is an 8000 0003 address error at the top of the board's own header.
;Mapped by the MMU: the visible header then names the routine in the area the stub names, which no socket ROM's and no relocated image's does.
    movea.l COLDKICK_OFF_BASE(a3),a0
    lea KICKMMU_ENTRY(a0),a0
    cmpa.l $F80004,a0
    beq.b .kicked
;Anywhere in the image, not in its first 512K window: a 1 MB image names its exec in its kickstart ROM, the upper 512K.
    move.l ln_Name(a6),d0
    sub.l COLDKICK_OFF_BASE(a3),d0
    cmp.l COLDKICK_OFF_SIZE(a3),d0
    blo.b .kicked
;Or in the exec softkick kick --exec placed, which the stub enters in the image's stead.
    move.l ln_Name(a6),d0
    sub.l COLDKICK_OFF_EXEC(a3),d0
    cmp.l COLDKICK_OFF_EXECSIZE(a3),d0
    bhs notkicked
.kicked
    move.w KICKRESIDENT_OFF_FLAGS(a2),d0
    btst #KICKRESIDENT_FREEMEMFLUSH,d0
    beq.b .cacheleft
    bsr cacheguard
.cacheleft
    bsr addboards
    bne out ;its failure is already in progress, and deliberately not re-armed
persist:
    move.w KICKRESIDENT_OFF_FLAGS(a2),d0
    btst #KICKRESIDENT_ONESHOT,d0
    bne.b oneshot
;Persistence is only this: put the stub back where the ROM will find it, and fix the checksum that covers it. The triple is left alone because the incoming exec already carried it forward into this ExecBase.
    move.l a3,ColdCapture(a6)
    bsr sysvarsum
    move.w #KICKRESIDENT_ARMED,KICKRESIDENT_OFF_PROGRESS(a2)
    moveq #KICKRESIDENT_ARMMARK-256,d1 ;193
    bsr.b sendmark
    bra.b out
oneshot:
;One-shot has to clear the triple as well, or the module stays registered in every ExecBase built from here on and runs on plain ROM boots forever. No checksum work: 546/550/554 are OUTSIDE the covered words.
    clr.l KickMemPtr(a6)
    clr.l KickTagPtr(a6)
    clr.l KickCheckSum(a6)
    move.w #KICKRESIDENT_DONE,KICKRESIDENT_OFF_PROGRESS(a2)
    bra.b out
;A failure of the memory step deliberately does NOT re-arm: if the block is not what we think it is, the safe direction is back to the ROM on the next reset rather than into another kick.
notkicked:
    move.w #KICKRESIDENT_NOTKICKED,KICKRESIDENT_OFF_PROGRESS(a2)
    moveq #KICKRESIDENT_ASIDEMARK-256,d1 ;206
    bsr.b sendmark
out:
    movem.l (sp)+,d2-d4/a2-a4
    moveq #0,d0
    rts
;The RTF_SINGLETASK entry, through a RomTag the host writes into the kicked image itself: it runs between expansion.library at 110 and exec's own init at 105, which moves ExecBase into the best memory listed by then.
;Only that image's cold start finds the tag, so the ln_Name test is not needed, and it could not be made: exec names only the copy it moves ExecBase to. Nothing is armed either, since exec builds that copy without ColdCapture; the KickTag entry arms it at RTF_COLDSTART.
earlyinit:
    movem.l d2-d4/a2-a4,-(sp)
    lea start(pc),a2
    lea -KICKBLOCK_RESIDENT(a2),a3
    moveq #KICKRESIDENT_EARLYMARK-256,d1
    bsr sendmark
    bsr addboards
;A loadmodule body on a board is free memory until claimed, and exec's init allocates from the boards next, so the claimer among the kick tags claims now. Whatever addboards answered, as at 108: a body it cannot have gets its module switched off.
    lea KICKBLOCK_TAGS(a3),a0
.tag
    move.l (a0)+,d0
    beq.b out
    bclr #31,d0
    beq.b .resident
    movea.l d0,a0
    bra.b .tag
;Only a tag inside the block, where both loadmodules put the claimer: below a tag in the image, memory need not answer.
.resident
    movea.l d0,a1
    sub.l a3,d0
    cmp.l #KICKBLOCK_SIZE,d0
    bhs.b .tag
    suba.w #KICKCLAIM_OFF_ROMTAG,a1
    cmp.l #KICKCLAIM_MAGIC,(a1)
    bne.b .tag
    jsr KICKCLAIM_OFF_EARLY(a1)
    bra.b out
;d0 = 0 and Z set once the recorded boards are added, or when there is nothing to add; otherwise the progress code it left. Both entries call it with a2 = this module and a3 = the kick block.
addboards:
    move.w KICKRESIDENT_OFF_FLAGS(a2),d0
    btst #KICKRESIDENT_NOADDMEM,d0
    bne.b .none ;asked for, so not a failure: still worth staying armed
;The target exec may predate AddMemList entirely, and its jump table is the one thing that says so.
    cmp.w #-_LVOAddMemList,LIB_NEGSIZE(a6)
    blo.b .nolvo
    cmp.l #KICKBOARD_MAGIC,KICKBLOCK_BOARDS(a3)
    bne.b .notable
    moveq #0,d3
    move.w KICKBLOCK_BOARDS+KICKBOARD_COUNT(a3),d3
    beq.b .none
    lea KICKBLOCK_BOARDS+KICKBOARD_FIRST(a3),a4
.board
    move.l KICKBOARD_BASE(a4),d4
    move.l KICKBOARD_SIZE(a4),d1
    add.l d4,d1 ;the top the board had before the kick took a bite out of it
    bsr inlist
    beq.b .absent
;The incoming exec listed this memory itself, image and all, as AROS and the A3000/A4000 builds do motherboard RAM, so the image comes out of its free list here: AROS loads top-down, straight over it. A refusal changes nothing.
    move.l COLDKICK_OFF_BASE(a3),d0
    move.l COLDKICK_OFF_SPAN(a3),d2
    bsr takeout
;So does kick --exec's exec, which need not lie beside the image.
    move.l COLDKICK_OFF_EXEC(a3),d0
    move.l COLDKICK_OFF_EXECSIZE(a3),d2
    bsr takeout
    bra.b .next
.absent
;Truncated against the image, the block and kick --exec's exec SEPARATELY, because none need lie beside another: the block belongs in memory that answers from reset, which is rarely where the image wants to live.
    move.l COLDKICK_OFF_BASE(a3),d0
    move.l COLDKICK_OFF_SIZE(a3),d2
    bsr clip
    move.l a3,d0
    move.l #KICKBLOCK_SIZE,d2
    bsr clip
    move.l COLDKICK_OFF_EXEC(a3),d0
    move.l COLDKICK_OFF_EXECSIZE(a3),d2
    bsr clip
    sub.l d4,d1
    moveq #MEMHEADER_SIZE,d0
    cmp.l d0,d1
    bls.b .next ;nothing left that could even hold the header exec builds at the base
;Only memory that answers: a board nothing gave an address has none, and a header laid over nothing ends the next walk of the list in the floating bus. MEASURED under 1.3 behind a TF534's Zorro III RAM, which stops ConfigChain.
;The complement goes in beside the pattern so that a bus which only remembers what was last driven cannot hand the pattern back.
    movea.l d4,a0
    move.l #PATTERN,d0
    move.l d0,(a0)
    not.l d0
    move.l d0,4(a0)
    not.l d0
    cmp.l (a0),d0
    bne.b .next
    move.l d1,d0
    moveq #0,d1
    move.w KICKBOARD_ATTRIBUTES(a4),d1
    move.w KICKBOARD_PRI(a4),d2
    ext.l d2
    move.l d4,a0
    lea KICKBOARD_NAME(a4),a1
    jsr _LVOAddMemList(a6)
;AROS's MMU and AmigaOS 3.2's mmu.library map RAM by MemHeader alone, so their kicks ask for what the kick holds on a board to lie inside one: the header just built at the board's base then ends at the board's own top again, and what was cut out stays out of its free list as if allocated.
;Unasked the header stays cut and what the kick holds is in none, as a ROM is: old programs take the top of a header without allocating.
    btst #KICKRESIDENT_INHEADER,KICKRESIDENT_OFF_FLAGS+1(a2)
    beq.b .next
    movea.l d4,a0
    move.l KICKBOARD_SIZE(a4),d1
    add.l d4,d1
    move.l d1,MEMHEADER_OFF_UPPER(a0)
.next
    lea KICKBOARD_ENTRY(a4),a4
    subq.w #1,d3
    bne.b .board
.none
    moveq #0,d0
    rts
.nolvo
    moveq #KICKRESIDENT_NOLVO,d0
    bra.b .failed
.notable
    moveq #KICKRESIDENT_NOTABLE,d0
.failed
    move.w d0,KICKRESIDENT_OFF_PROGRESS(a2)
    rts
;The stub's question at ColdCapture when nothing asks at $E80000: has the socket ROM placed every recorded board itself, where the table puts it, and nothing besides? It does that only to reach an ExecBase on a board: its expansion.library places the boards, then calls ColdCapture with that ExecBase in a6, while $4 already holds its own new one in chip.
;Read from the socket's own ConfigDevs, so no board's RAM is touched. Z set to take the boards as they are, Z clear for the stub's reset as before; the reason goes in COLDKICK_OFF_ACCEPT beside the boot it belongs to. a1 = the kick block; d0, d1, d3, a0 and a2 are the stub's to lose.
placed:
    movem.l d2/d4-d6/a3-a4,-(sp)
    lea start(pc),a2
    moveq #KICKACCEPT_DISABLED,d0
    move.w KICKRESIDENT_OFF_FLAGS(a2),d1
    btst #KICKRESIDENT_ACCEPT,d1
    beq .verdict
;The cold start's own call has a6 = $4, before any board has an address; only expansion.library's call passes another.
    moveq #KICKACCEPT_EARLY,d0
    cmpa.l $4.w,a6
    beq .verdict
    moveq #KICKACCEPT_NOEXPANSION,d0
    movea.l $4.w,a0
    movea.l LibList(a0),a0
    moveq #15,d5
.library
    move.l (a0),d1
    beq .verdict
    movea.l ln_Name(a0),a3
    lea expansionname(pc),a4
.name
    move.b (a4)+,d2
    cmp.b (a3)+,d2
    bne.b .another
    tst.b d2
    bne.b .name
    bra.b .found
.another
    movea.l d1,a0
    dbra d5,.library
    bra .verdict
.found
    movea.l EB_BOARDLIST(a0),a0
    lea KICKBLOCK_BOARDS(a1),a4
    moveq #0,d4 ;a bit per table entry a ConfigDev matched
    moveq #31,d5
.configdev
    move.l (a0),d1
    beq.b .counted
    moveq #KICKACCEPT_FOREIGN,d0
    move.b cd_Flags(a0),d2
    and.b #CDF_SHUTUP|CDF_BADMEMORY,d2
    bne .verdict
    move.b cd_Type(a0),d2
    and.b #ERT_TYPEMASK,d2
    cmp.b #ERT_ZORROII,d2
    bne .verdict
    moveq #0,d2
    move.w KICKBOARD_COUNT(a4),d3
    beq .verdict
    lea KICKBOARD_FIRST(a4),a3
.entry
    btst d2,d4
    bne.b .skip
    move.w KICKBOARD_MANUFACTURER(a3),d6
    beq.b .skip
    cmp.w cd_Manufacturer(a0),d6
    bne.b .skip
    move.w KICKBOARD_PRODUCT(a3),d6
    cmp.b cd_Product(a0),d6
    bne.b .skip
    move.l KICKBOARD_BASE(a3),d6
    cmp.l cd_BoardAddr(a0),d6
    bne.b .skip
    move.l KICKBOARD_SIZE(a3),d6
    cmp.l cd_BoardSize(a0),d6
    beq.b .matched
.skip
    lea KICKBOARD_ENTRY(a3),a3
    addq.w #1,d2
    subq.w #1,d3
    bne.b .entry
    bra.b .verdict
.matched
    bset d2,d4
    movea.l d1,a0
    dbra d5,.configdev
    bra.b .verdict
;Every recorded board with an identity must be among them: one the socket left unplaced would be placed by nobody.
.counted
    moveq #KICKACCEPT_MISSING,d0
    move.w KICKBOARD_COUNT(a4),d3
    lea KICKBOARD_FIRST(a4),a3
    moveq #0,d2
.every
    tst.w KICKBOARD_MANUFACTURER(a3)
    beq.b .noboard
    btst d2,d4
    beq.b .verdict
.noboard
    lea KICKBOARD_ENTRY(a3),a3
    addq.w #1,d2
    subq.w #1,d3
    bne.b .every
    moveq #KICKACCEPT_TAKEN,d0
.verdict
    move.b COLDKICK_OFF_BOOTS+1(a1),COLDKICK_OFF_ACCEPT(a1)
    move.b d0,COLDKICK_OFF_ACCEPT+1(a1)
    cmp.b #KICKACCEPT_TAKEN,d0
    bne.b .refused
    addq.w #1,COLDKICK_OFF_ACCEPTS(a1)
    movea.l a1,a3
    moveq #COLDKICK_ACCEPTMARK,d1
    bsr sendmark
    moveq #0,d0
    bra.b .back
.refused
    moveq #1,d0
.back
    movem.l (sp)+,d2/d4-d6/a3-a4
    rts
expansionname:
    dc.b "expansion.library",0
    even
;A board some MemHeader already covers has to be left alone. Measured on the boot that crashes: the incoming exec had built its own ExecBase INSIDE the board, $4 reading $200830, which can only happen if the board was in the memory list before this module ran. Adding it again lays a fresh header over memory that is already in use and marks all of it free, so exec hands the same addresses out twice -- the mangled free list the guard above was written for, arriving by a route that guard cannot see.
;d4 = the board's base and d1 = its top; comes back with Z CLEAR when something already covers it.
inlist:
    movem.l a0-a1,-(sp)
    movea.l EXEC_MEMLIST(a6),a0
.node
    move.l (a0),d0
    beq.b .clear ;the tail sentinel, so nothing in the list overlaps
    movea.l d0,a1
    move.l MEMHEADER_OFF_LOWER(a0),d0
    cmp.l d1,d0
    bcc.b .step ;starts at or above our top
    move.l MEMHEADER_OFF_UPPER(a0),d0
    cmp.l d4,d0
    bls.b .step ;ends at or below our base
    moveq #1,d0
    bra.b .done
.step
    movea.l a1,a0
    bra.b .node
.clear
    moveq #0,d0
.done
    movem.l (sp)+,a0-a1
    tst.l d0
    rts
;One reserved range out of a board the incoming exec listed: d0 = its base and d2 = its size, AllocAbs'd when it starts inside the board d4..d1. d1 and d4 survive.
takeout:
    cmp.l d4,d0
    blo.b .out
    cmp.l d1,d0
    bhs.b .out
    move.l d1,-(sp)
    movea.l d0,a1
    move.l d2,d0
    jsr _LVOAllocAbs(a6)
    move.l (sp)+,d1
.out
    rts
;One reserved range against one board: d0 = its base, d2 = its size, d4 = the board's base, and d1 = the top so far, which comes back cut down to the range's base when the range falls inside the board.
clip:
    add.l d0,d2 ;the range's end
    cmp.l d2,d4
    bcc.b .clear ;the board starts at or above it, so there is nothing to cut
    cmp.l d0,d1
    bls.b .clear ;the board ends at or below its base, likewise
    move.l d0,d1
.clear
    rts
;The same trick the stub uses and for the same reason: at RTF_COLDSTART nothing owns the serial port yet and there is no other way to say what happened. d1 = the byte, and SERPER is set from what the host recorded rather than trusted, since the incoming exec's RawIOInit may not have run yet.
sendmark:
    move.w KICKRESIDENT_OFF_FLAGS(a2),d0
    btst #KICKRESIDENT_DEBUG,d0
    beq.b .done
    btst #KICKRESIDENT_KEEPSERPER,d0
    bne.b .wait
    move.w COLDKICK_OFF_SERPER(a3),SERPER
    or.w #$0100,d1 ;the stop bit an 8-bit byte needs
.wait
    move.w SERDATR,d0
    btst #13,d0
    beq.b .wait
    move.w d1,SERDAT
.done
    rts
sysvarsum:
    lea SoftVer(a6),a0
    moveq #23,d1
    moveq #0,d0
.sum
    add.w (a0)+,d0
    dbra d1,.sum
    not.w d0
    move.w d0,ChkSum(a6)
    rts
;1.x turns a 68020/030's instruction cache on and never clears it, not even in LoadSeg, so new code can run stale lines of code freed before it; FreeMem is where code's memory changes owner.
cacheguard:
    jsr _LVOForbid(a6)
    lea freemem(pc),a0
    move.l a0,d0
    movea.l a6,a1
    movea.w #_LVOFreeMem,a0
    jsr _LVOSetFunction(a6)
    lea oldfreemem(pc),a0
    move.l d0,(a0)
    jsr _LVOPermit(a6)
    rts
;Supervisor(), which 1.x serves from either mode, and not SuperState/UserState: 1.x's UserState drops only the status word of a 68010+ frame.
freemem:
    movea.l oldfreemem(pc),a0
    jsr (a0)
    move.l a5,-(sp)
    lea .clear(pc),a5
    jsr _LVOSupervisor(a6)
    movea.l (sp)+,a5
    rts
.clear
    machine 68020
    movec cacr,d0
    ori.w #$0008,d0
    movec d0,cacr
    machine 68000
    rte
oldfreemem:
    dc.l 0
