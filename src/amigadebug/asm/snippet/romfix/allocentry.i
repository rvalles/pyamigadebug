;allocentry: exec 33 and 34's AllocEntry backs out the entries it got when a later one fails, but never frees the MemList it allocated first, so each failure keeps 16+8n bytes.
;The fix replaces AllocEntry through its vector, which every caller but exec's cold start uses: the same allocations in the same order, and on a failure the MemList freed too, as V36's does.
    ifnd _LVOFreeMem
_LVOFreeMem equ -210
    endc
    ifnd _LVOAllocEntry
_LVOAllocEntry equ -222
    endc
    ifnd _LVOFreeEntry
_LVOFreeEntry equ -228
    endc
    ifnd ML_NUMENTRIES
ML_NUMENTRIES equ 14
ML_ME equ 16
ME_REQS equ 0
ME_ADDR equ 0
ME_LENGTH equ 4
ME_SIZE equ 8
    endc
ae_pass equ PASS_COLD
ae_name:
    dc.b "exec AllocEntry",0
    even
;33.180's and 34.5's AllocEntry whole, 142 bytes: every branch in it is relative and every call through a6, so a relocated kick has the same.
ae_sig:
    dc.w 0,$8e,0,0
    dc.l $ca602c9a
ae_gate:
    movea.l a6,a0
    move.l #33<<16,d0
    move.l #(34<<16)|$ffff,d1
    bsr rf_window
    bne.b .out
    movea.l a6,a0
    move.w #_LVOAllocEntry,d0
    bsr rf_target
    beq.b .notfaulty
    lea.l ae_sig(pc),a1
    bsr rf_sig
    bne.b .notfaulty
    moveq.l #FX_INSTALLED,d0
.out
    rts
.notfaulty
    moveq.l #FX_NOTFAULTY,d0
    rts
ae_install:
    lea.l ae_alloc(pc),a0
    moveq.l #ae_allocend-ae_alloc,d0
    bsr rf_copy
    beq.b .nomem
    movea.l a6,a1
    movea.w #_LVOAllocEntry,a0
    jsr _LVOSetFunction(a6)
    moveq.l #FX_INSTALLED,d0
    rts
.nomem
    moveq.l #FX_NOMEM,d0
    rts
;a0 = the MemList asked for, a6 = ExecBase as the ROM's relies on: d0 = a new MemList, or the requirements that failed with bit 31 set and nothing kept; d2-d7/a2-a6 kept.
ae_alloc:
    movem.l d2-d4/a2-a3,-(sp)
    movea.l a0,a2
    moveq.l #0,d2
    move.w ML_NUMENTRIES(a2),d2
    addq.l #ML_ME/ME_SIZE,d2
    lsl.l #3,d2
;d3 is the requirement being tried, the MemList's own first, so its failure answers MEMF_CLEAR as 1.2 and 1.3 do.
    move.l #MEMF_CLEAR,d3
    move.l d2,d0
    move.l d3,d1
    jsr _LVOAllocMem(a6)
    movea.l d0,a3
    tst.l d0
    beq.b .failed
    move.w ML_NUMENTRIES(a2),ML_NUMENTRIES(a3)
    moveq.l #ML_ME,d4
.walk
    cmp.l d4,d2
    beq.b .made
    move.l ME_REQS(a2,d4.l),d3
    move.l ME_LENGTH(a2,d4.l),d0
;A zero length gets no call and keeps the cleared list's null address, as the ROM's result has it.
    beq.b .step
    move.l d3,d1
    jsr _LVOAllocMem(a6)
    tst.l d0
    beq.b .undo
    move.l d0,ME_ADDR(a3,d4.l)
    move.l ME_LENGTH(a2,d4.l),ME_LENGTH(a3,d4.l)
.step
    addq.l #ME_SIZE,d4
    bra.b .walk
.made
    move.l a3,d0
.out
    movem.l (sp)+,d2-d4/a2-a3
    rts
;FreeEntry backs out the list, MemList included: every entry not got still holds a zero length at a null address.
.undo
    movea.l a3,a0
    jsr _LVOFreeEntry(a6)
.failed
    move.l d3,d0
    bset.l #31,d0
    bra.b .out
ae_allocend:
