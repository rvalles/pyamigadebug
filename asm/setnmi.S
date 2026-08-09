;Points the level-7 (NMI) autovector at whatever this kickstart's serial debugger uses as its NMI entry.
;Two families exist and the version number cannot tell them apart -- Hyperion 3.2.x is v45/47 and has ROM-Wack, 3.0/3.1 are v39/40 and have SAD -- so each is found by its entry instruction.
;ROM-Wack: the shared exception entry begins move.l #$F1E2D3C4,-(sp) and expects the vector number pushed already, so a stub is allocated to push $1F and jump there, recognised afterwards by MAGIC just past its code.
;The stub also debounces: ROM-Wack cannot survive being re-entered while it prints, and a mechanical button bounces. See the stub for the test.
;SAD: the ROM already holds a complete NMI entry beginning move.l #$534144BF,-(sp), the two bytes before it being the do-nothing RTE that is the default, so the vector points straight at that and nothing is allocated.
;Always match the whole 6-byte instruction, never the bare $F1E2D3C4 constant: it also occurs in v39+ ROMs inside an unrelated exec routine, and again as the cmpi.l operand two instructions later, so a 4-byte match lands mid-instruction or on the wrong one.
_LVOFindResident equ -96
_LVOAllocMem equ -198
rt_EndSkip equ 6
MEMF_PUBLIC equ 1
;A call stack for the host to run library calls on from an NMI entry, where the interrupted task's
;own stack cannot be borrowed: the 66 bytes below its USP are its just-saved context. Measured
;high-water for a session of exec calls is under 100 bytes, so this is ten times over.
CALLSTACKSIZE equ 1024
MAGIC equ $4E4D4921 ;NMI!
start:
    movea.l $4,a6
    move.l $7c,d3
    beq.b .notset
    movea.l d3,a1
    cmp.l #MAGIC,OFF_MAGIC(a1)
    beq.b .alreadyset
    cmp.l #$2f3c5341,(a1)
    bne.b .notset
    cmp.w #$44bf,4(a1)
    beq.b .alreadyset
.notset
    lea.l execname(pc),a1
    jsr _LVOFindResident(a6)
    tst.l d0
    beq.b .fail
    movea.l d0,a0
    movea.l rt_EndSkip(a0),a0
    move.l #$0fff,d2
.scan
    subq.l #2,a0
    cmp.l #$2f3cf1e2,(a0)
    bne.b .scannext
    cmp.w #$d3c4,4(a0)
    beq.b .foundwack
.scannext
    dbra d2,.scan
    lea.l $2000(a0),a0 ;the scan walked back exactly $1000 words; retry from the top
    move.l #$0fff,d2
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
    move.l a0,$7c.w
    moveq.l #0,d0
    rts
.foundwack
    movea.l a0,a3
    move.l #STUBSIZE,d0
    move.l #MEMF_PUBLIC,d1
    jsr _LVOAllocMem(a6)
    tst.l d0
    beq.b .fail
    movea.l d0,a1
    lea.l stub(pc),a0
    move.l #STUBSIZE-1,d2
.copy
    move.b (a0)+,(a1)+
    dbra d2,.copy
    movea.l d0,a1
    move.l d0,d4
    move.l d0,d2
    add.l #OFF_COUNT,d2
    move.l d2,OFF_COUNTOP(a1)
    move.l a3,OFF_ENTRYOP(a1)
    move.l d3,OFF_ORIG(a1)
    move.l #CALLSTACKSIZE,d0
    move.l #MEMF_PUBLIC,d1
    jsr _LVOAllocMem(a6)
    movea.l d4,a1
    tst.l d0
    beq.b .nostack ;the stub is worth installing without one; the host refuses to call instead
    move.l d0,OFF_STACK(a1)
    move.l #CALLSTACKSIZE,OFF_STACKSIZE(a1)
.nostack
    move.l d4,$7c.w
    moveq.l #0,d0
    rts
.fail
    moveq.l #-1,d0
    rts
.alreadyset
    moveq.l #0,d0
    rts
execname:
    dc.b "exec.library",0
    even
;The template copied into the allocated stub. Three longwords are patched afterwards; the rest is position independent.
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
    dc.l MAGIC
stuborig:
    dc.l 0
stubcount:
    dc.l 0
stubstack:
    dc.l 0
stubstacksize:
    dc.l 0
stubend:
STUBSIZE equ stubend-stub
OFF_COUNTOP equ stubcountop-stub+2
OFF_ENTRYOP equ stubentryop-stub+2
OFF_MAGIC equ stubmagic-stub
OFF_ORIG equ stuborig-stub
OFF_COUNT equ stubcount-stub
OFF_STACK equ stubstack-stub
OFF_STACKSIZE equ stubstacksize-stub
