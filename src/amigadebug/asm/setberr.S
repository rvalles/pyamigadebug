;Points the bus error AND spurious interrupt autovectors at the debugger, so a BERR parks the machine with the CPU's own frame still on the supervisor stack.
;Vector 24 as well as 2 because of MC68000UM 6.3.4: BERR asserted during an interrupt acknowledge cycle takes the SPURIOUS INTERRUPT vector, not the bus error one, with a short frame. exec ignores those, which is why most BERRs at an idle prompt appear to do nothing.
;The two stubs push different causes, so XCPT says which happened: 2 is a genuine bus error, 24 is a BERR that landed on an interrupt acknowledge.
;The DEL-during-blink route cannot reach a bus error frame at all: a dead-end alert resets SSP to the top of the system stack before blinking. See task #35.
;ROM-Wack's shared exception entry begins move.l #$F1E2D3C4,-(sp) and expects the vector number pushed already, exactly as for setnmi's level-7 stub.
;No debounce, unlike setnmi: a bus error is not an interrupt and does not chatter, and per MC68000UM 5.4.4 a second one during exception processing is a double bus fault no stub could survive.
;SAD kickstarts need no stub: SAD's crash entry already begins move.l #$53414421,-(sp), so both vectors point straight at it, at the cost of not telling the two apart.
_LVOFindResident equ -96
_LVOAllocMem equ -198
rt_EndSkip equ 6
MEMF_PUBLIC equ 1
MAGIC equ $42455221 ;BER!
BERRVEC equ $08 ;vector 2, absolute: every one of these tools assumes VBR is 0, as this rig's is
SPURVEC equ $60 ;vector 24
CAUSE_BERR equ 2
CAUSE_SPUR equ 24
start:
    movea.l $4,a6
    move.l BERRVEC,d3
    beq.b .notset
    movea.l d3,a1
    cmp.l #MAGIC,OFF_MAGIC(a1)
    beq.b .alreadyset
    cmp.l #$2f3c5341,(a1)
    bne.b .notset
    cmp.w #$4421,4(a1)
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
    cmp.w #$4421,4(a0)
    beq.b .foundsad
.sadnext
    dbra d2,.sadscan
    bra.b .fail
.foundsad
    move.l a0,BERRVEC
    move.l a0,SPURVEC
    moveq.l #0,d0
    rts
.foundwack
    movea.l a0,a3
    move.l #STUBSIZE*2,d0
    move.l #MEMF_PUBLIC,d1
    jsr _LVOAllocMem(a6)
    tst.l d0
    beq.b .fail
    move.l d0,d4
    movea.l d0,a1
    lea.l stub(pc),a0
    move.l #STUBSIZE-1,d2
.copyberr
    move.b (a0)+,(a1)+
    dbra d2,.copyberr
    lea.l stub(pc),a0
    move.l #STUBSIZE-1,d2
.copyspur
    move.b (a0)+,(a1)+
    dbra d2,.copyspur
    movea.l d4,a1
    move.l #CAUSE_BERR,OFF_CAUSE(a1)
    move.l a3,OFF_ENTRYOP(a1)
    move.l d3,OFF_ORIG(a1)
    lea.l STUBSIZE(a1),a1
    move.l #CAUSE_SPUR,OFF_CAUSE(a1)
    move.l a3,OFF_ENTRYOP(a1)
    move.l SPURVEC,d1
    move.l d1,OFF_ORIG(a1)
    move.l d4,BERRVEC
    move.l a1,SPURVEC
    moveq.l #0,d0
    rts
.alreadyset
    moveq.l #1,d0
    rts
.fail
    moveq.l #-1,d0
    rts
execname:
    dc.b "exec.library",0
    even
;The template, copied twice. The cause and the jump target are patched afterwards; the rest is position independent.
;The cause longword is the bare vector number, matching what the guru path leaves as XCPT rather than the $80000002 alert code the blink-loop entry shows.
stub:
stubcauseop:
    move.l #0,-(sp)
stubentryop:
    jmp $deadbeef
stubmagic:
    dc.l MAGIC
stuborig:
    dc.l 0
stubend:
STUBSIZE equ stubend-stub
OFF_CAUSE equ stubcauseop-stub+2
OFF_ENTRYOP equ stubentryop-stub+2
OFF_MAGIC equ stubmagic-stub
OFF_ORIG equ stuborig-stub
