    include "stublayout.i"
;Points the level-7 (NMI) autovector at whatever this kickstart's serial debugger uses as its NMI entry.
;Two families exist and the version number cannot tell them apart -- Hyperion's 3.1.4 and 3.2.x are v46 and v47 and have ROM-Wack, 3.0/3.1 are v39/40 and have SAD -- so each is found by its entry instruction.
;ROM-Wack: the shared exception entry begins move.l #$F1E2D3C4,-(sp) and expects the vector number pushed already, so a stub is allocated to push $1F and jump there, recognised afterwards by NMI_MAGIC just past its code.
;The stub also debounces: ROM-Wack cannot survive being re-entered while it prints, and a mechanical button bounces. See the stub for the test.
;On a 68020 or later nmiprobe.o follows the stub and the jmp goes through it, so a level-7 edge nobody is holding is dropped. See nmiprobe.i.
;Where ROM-Wack's entry zeroes VBR, on a 68010+ below exec 47 (1.3, 2.04, 3.1.4), nmiarm.o follows that and the chain passes through it, so a VBR moved before the NMI comes back after the stay; 3.2's entry keeps VBR.
;AROS: neither Commodore entry exists, so the arossad stub is installed instead, verbatim from arossad.o. Nothing in it is patched: only ORIGNMI and the call stack are filled in, exactly as the host's installarosnmi does.
;AROS is identified positively, through exec's id string rather than the scan coming up empty. See arosdetect.i.
;SAD: the ROM already holds a complete NMI entry beginning move.l #$534144BF,-(sp), the two bytes before it being the do-nothing RTE that is the default, so the vector points straight at that and nothing is allocated.
;SAD on a 68020 or later: the stub and its probe go in front, pushing SAD's own long and entering past SAD's push, and no call stack comes with it, as SAD allocates its own.
;Always match the whole 6-byte instruction, never the bare $F1E2D3C4 constant: it also occurs in v39+ ROMs inside an unrelated exec routine, and again as the cmpi.l operand two instructions later, so a 4-byte match lands mid-instruction or on the wrong one.
_LVOFindResident equ -96
_LVOAllocMem equ -198
_LVOCacheClearU equ -636
rt_EndSkip equ 6
SCANPAST equ $400
SCANWORDS equ ($2000+SCANPAST)/2
LIB_VERSION equ 20
MEMF_PUBLIC equ 1
;ERROR when nothing could be installed, so a script that relies on the entry stops there.
RETURN_ERROR equ 10
;A call stack for the host to run library calls on from an NMI entry, where the interrupted task's
;own stack cannot be borrowed: the 66 bytes below its USP are its just-saved context. Measured
;high-water for a session of exec calls is under 100 bytes, so this is ten times over.
start:
    movea.l $4,a6
    bsr getvbr
    movea.l d0,a5
    move.l $7c(a5),d3
    beq.b .notset
    movea.l d3,a1
    cmp.l #NMI_MAGIC,NMI_OFF_MAGIC(a1)
    beq.b .alreadyset
    cmp.l #AROS_MAGIC,AROS_OFF_MAGIC(a1)
    beq.b .alreadyset
    cmp.l #$2f3c5341,(a1)
    bne.b .notset
    cmp.w #$44bf,4(a1)
    beq.b .alreadyset
.notset
    bsr isaros
    beq .arosinstall
    lea.l execname(pc),a1
    jsr _LVOFindResident(a6)
    tst.l d0
    beq.b .fail
    movea.l d0,a0
;The scan starts SCANPAST above exec's rt_EndSkip and walks down SCANWORDS words: 3.0's exec keeps SAD behind its resident, its NMI entry $19A above (39.106 and 39.65), where every other kickstart's entry lies below.
    movea.l rt_EndSkip(a0),a0
    lea.l SCANPAST(a0),a0
    move.l #SCANWORDS-1,d2
.scan
    subq.l #2,a0
    cmp.l #$2f3cf1e2,(a0)
    bne.b .scannext
    cmp.w #$d3c4,4(a0)
    beq.b .foundwack
.scannext
    dbra d2,.scan
    lea.l SCANWORDS*2(a0),a0 ;the scan walked back exactly SCANWORDS words; retry from the top
    move.l #SCANWORDS-1,d2
.sadscan
    subq.l #2,a0
    cmp.l #$2f3c5341,(a0)
    bne.b .sadnext
    cmp.w #$44bf,4(a0)
    beq.b .foundsad
.sadnext
    dbra d2,.sadscan
    bra.b .fail
.foundsad
    btst.b #1,AttnFlags+1(a6)
    bne.b .sadstub
    move.l a0,d0
    moveq.l #$7c,d1
    bsr vecput
    moveq.l #0,d0
    rts
.sadstub
    lea.l 6(a0),a3
    moveq.l #1,d7
    move.l #NMI_PROBESIZE,d5
    bra.b .sized
.foundwack
    movea.l a0,a3
    moveq.l #0,d7
    move.l #NMI_STUBSIZE,d5
    btst.b #1,AttnFlags+1(a6)
    beq.b .noprobe
    move.l #NMI_PROBESIZE,d5
.noprobe
    btst.b #0,AttnFlags+1(a6)
    beq.b .sized
    cmpi.w #47,LIB_VERSION(a6)
    bhs.b .sized
    move.l #NMI_ARMSIZE,d5
.sized
    move.l d5,d0
    move.l #MEMF_PUBLIC,d1
    jsr _LVOAllocMem(a6)
    tst.l d0
    beq .fail
    movea.l d0,a1
    lea.l stub(pc),a0
;The restorer's snapshot is allocated past the image, not copied.
    move.l d5,d6
    cmp.l #NMI_ARMSIZE,d6
    bne.b .counted
    move.l #NMI_OFF_SNAP,d6
.counted
    subq.l #1,d6
.copy
    move.b (a0)+,(a1)+
    dbra d6,.copy
    movea.l d0,a1
    move.l d0,d4
    move.l d0,d2
    add.l #NMI_OFF_COUNT,d2
    move.l d2,NMI_OFF_COUNTOP(a1)
;The chain is linked from its far end: the debugger's entry, the restorer in front of it where there is one, the probe in front of that.
    cmp.l #NMI_ARMSIZE,d5
    bne.b .noarm
    move.l a3,NMI_OFF_REALENTRY(a1)
    lea.l NMI_OFF_ARM(a1),a3
.noarm
    btst.b #1,AttnFlags+1(a6)
    beq.b .chained
    move.l a3,NMI_OFF_NEXT(a1)
    lea.l NMI_OFF_PROBE(a1),a3
.chained
    move.l a3,NMI_OFF_ENTRY(a1)
    move.l d3,NMI_OFF_ORIG(a1)
    tst.l d7
    beq.b .wackstack
    move.l #$534144bf,NMI_OFF_PUSH(a1)
    bra.b .nostack
.wackstack
    move.l #CALLSTACKSIZE,d0
    move.l #MEMF_PUBLIC,d1
    jsr _LVOAllocMem(a6)
    movea.l d4,a1
    tst.l d0
    beq.b .nostack ;the stub is worth installing without one; the host refuses to call instead
    move.l d0,NMI_OFF_STACK(a1)
    move.l #CALLSTACKSIZE,NMI_OFF_STACKSIZE(a1)
.nostack
    bsr cacheclear
    move.l d4,d0
    moveq.l #$7c,d1
    bsr vecput
    moveq.l #0,d0
    rts
.arosinstall
    move.l #AROS_STUBSIZE,d0
    move.l #MEMF_PUBLIC,d1
    jsr _LVOAllocMem(a6)
    tst.l d0
    beq.b .fail
    move.l d0,d4
    movea.l d0,a1
    lea.l arosimage(pc),a0
    move.l #AROS_STUBSIZE-1,d2
.aroscopy
    move.b (a0)+,(a1)+
    dbra d2,.aroscopy
    movea.l d4,a1
    move.l d3,AROS_OFF_ORIGNMI(a1) ;whatever the vector held. Under AROS that is a real handler of its own, not the spare slot its source comments describe.
    move.l #CALLSTACKSIZE,d0
    move.l #MEMF_PUBLIC,d1
    jsr _LVOAllocMem(a6)
    movea.l d4,a1
    tst.l d0
    beq.b .arosnostack ;worth installing without one; the host refuses to call instead
    move.l d0,AROS_OFF_STACK(a1)
    move.l #CALLSTACKSIZE,AROS_OFF_STACKSIZE(a1)
.arosnostack
    bsr cacheclear
    move.l d4,d0 ;written last, so a stray NMI cannot land on a half-built stub
    moveq.l #$7c,d1
    bsr vecput
    moveq.l #0,d0
    rts
.fail
    moveq.l #RETURN_ERROR,d0
    rts
.alreadyset
    moveq.l #0,d0
    rts
;A 68020+ may hold instruction cache lines for the memory the stub was just copied into, from code that ran there before: CacheClearU from 37, by hand below it.
cacheclear:
    btst.b #1,AttnFlags+1(a6)
    beq.b .done
    cmpi.w #37,LIB_VERSION(a6)
    blo.b .byhand
    jmp _LVOCacheClearU(a6)
.byhand
    move.l a5,-(sp)
    lea.l .clear(pc),a5
    jsr _LVOSupervisor(a6)
    movea.l (sp)+,a5
.done
    rts
.clear
    machine 68020
    movec cacr,d0
    ori.w #$0808,d0
    movec d0,cacr
    machine 68000
    rte
execname:
    dc.b "exec.library",0
    even
;The template copied into the allocated stub. Three longwords are patched afterwards, and the pushed one in front of SAD; the rest is position independent.
;A saved mask of 7 means the edge arrived while the previous NMI was still being handled, since the CPU raises the mask to 7 when it takes one. Neither debugger lowers it all session, so this catches release bounce too.
;btst and an absolute counter rather than a masked compare and PC-relative: the stub must reach the debugger with every register as the interrupted code left it.
stub:
    btst #0,(sp)
    beq.b stubenter
    btst #1,(sp)
    beq.b stubenter
    btst #2,(sp)
    beq.b stubenter
stubcountop:
    addq.l #1,$deadbeef
    rte
stubenter:
    move.l #$1f,-(sp)
stubentryop:
    jmp $deadbeef
stubmagic:
    dc.l NMI_MAGIC
stuborig:
    dc.l 0
stubcount:
    dc.l 0
stubstack:
    dc.l 0
stubstacksize:
    dc.l 0
stubend:
;Straight after the stub in the allocation's own order, so one copy takes all three.
probeimage:
    incbin "nmiprobe.o"
armimage:
    incbin "nmiarm.o"
arosimage:
    incbin "arossad.o" ;the one built image, so this cannot drift from what the host installs
    even
    include "arosdetect.i"
    include "getvbr.i"
    include "vecput.i"
