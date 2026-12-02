;freemem-cache: exec 33 and 34 turn a 68020's or 68030's instruction cache on in their CPU test and never clear it, LoadSeg included, so code loaded where other code ran can execute the old code's lines: measured as a command's start running a longword of the program before it.
;The fix clears the instruction cache after every FreeMem, where any code's memory changes owner, through a copy of fmc_code in memory of its own that holds the original FreeMem.
    ifnd _LVOFreeMem
_LVOFreeMem equ -210
    endc
    ifnd _LVOForbid
_LVOForbid equ -132
    endc
    ifnd _LVOPermit
_LVOPermit equ -138
    endc
fmc_pass equ PASS_COLD
fmc_name:
    dc.b "exec FreeMem instruction cache",0
    even
fmc_gate:
    movea.l a6,a0
    move.l #33<<16,d0
    move.l #(34<<16)|$ffff,d1
    bsr rf_window
    bne.b .out
    btst.b #1,AttnFlags+1(a6)
    beq.b .absent
;Already through this wrapper, a soft kick's resident or an earlier romfix having put it there: the same code, the same distance to its slot.
    movea.l a6,a0
    move.w #_LVOFreeMem,d0
    bsr rf_target
    beq.b .wrap
    lea.l fmc_code(pc),a1
    move.w #fmc_slot-fmc_code,d0
    bsr rf_same
    beq.b .notfaulty
.wrap
    moveq.l #FX_INSTALLED,d0
.out
    rts
.absent
    moveq.l #FX_ABSENT,d0
    rts
.notfaulty
    moveq.l #FX_NOTFAULTY,d0
    rts
fmc_install:
    moveq.l #fmc_end-fmc_code,d0
    moveq.l #MEMF_PUBLIC,d1
    jsr _LVOAllocMem(a6)
    tst.l d0
    beq.b .nomem
    movea.l d0,a2
    lea.l fmc_code(pc),a0
    movea.l a2,a1
    moveq.l #(fmc_end-fmc_code)/2-1,d0
.copy
    move.w (a0)+,(a1)+
    dbra d0,.copy
    bsr rf_cacheclear
    jsr _LVOForbid(a6)
    movea.l a6,a1
    movea.w #_LVOFreeMem,a0
    move.l a2,d0
    jsr _LVOSetFunction(a6)
    move.l d0,fmc_slot-fmc_code(a2)
    jsr _LVOPermit(a6)
    moveq.l #FX_INSTALLED,d0
    rts
.nomem
    moveq.l #FX_NOMEM,d0
    rts
;Supervisor(), which 1.x serves from either mode, and not SuperState/UserState: 1.x's UserState drops only the status word of a 68010+ frame. Byte for byte the kick resident's wrapper, so each recognises the other.
    cnop 0,2
fmc_code:
    movea.l fmc_slot(pc),a0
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
fmc_slot:
    dc.l 0
fmc_end:
