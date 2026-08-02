;Points the level-7 (NMI) autovector at whatever this kickstart's serial debugger
;uses as its NMI entry. Two families exist and the version number cannot tell them
;apart -- Hyperion 3.2.x is v45/47 and has ROM-Wack, while 3.0/3.1 are v39/40 and
;have SAD -- so each is found by searching for its entry instruction instead.
;ROM-Wack: the shared exception entry begins move.l #$F1E2D3C4,-(sp) and expects
;the vector number to have been pushed already, so a 20-byte stub is allocated to
;push $1F and jump there. Recognised afterwards by MAGIC just past its code.
;SAD: the ROM already holds a complete NMI entry beginning move.l #$534144BF,-(sp)
;(the two bytes before it are the do-nothing RTE that is the default), so the
;vector points straight at that and nothing is allocated.
;Always match the whole 6-byte instruction, never the bare $F1E2D3C4 constant: it
;also occurs in v39+ ROMs inside an unrelated exec routine, and in ROM-Wack ROMs
;it occurs again as the operand of the cmpi.l two instructions later, so a 4-byte
;match lands mid-instruction or on the wrong one.
_LVOFindResident equ -96
_LVOAllocMem equ -198
rt_EndSkip equ 6
MEMF_PUBLIC equ 1
MAGIC equ $4E4D4921 ;NMI!
start:
    movea.l $4,a6
    move.l $7c,d3
    beq.b .notset
    movea.l d3,a1
    cmp.l #MAGIC,12(a1)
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
    move.l #20,d0
    move.l #MEMF_PUBLIC,d1
    jsr _LVOAllocMem(a6)
    tst.l d0
    beq.b .fail
    movea.l d0,a1
    move.w #$2f3c,(a1)+
    move.l #$1f,(a1)+
    move.w #$4ef9,(a1)+
    move.l a3,(a1)+
    move.l #MAGIC,(a1)+
    move.l d3,(a1)+
    move.l d0,$7c.w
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
