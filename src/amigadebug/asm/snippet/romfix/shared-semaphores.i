;shared-semaphores: exec 37's ReleaseSemaphore wakes every shared waiter uncounted, and a woken waiter counts itself only when it runs; a release to 0 before then hands the semaphore to an exclusive waiter beside them, and ss_Owner stays set.
;The fix keeps the ROM's ReleaseSemaphore but hands over nothing while woken waiters have yet to run, counting them as QueueCount+1 less the queue's length; the last of them to leave hands over.
    ifnd _LVOSignal
_LVOSignal equ -324
    endc
    ifnd TDNestCnt
TDNestCnt equ 295
    endc
ss_pass equ PASS_COLD
ss_name:
    dc.b "shared semaphores",0
    even
ss_gate:
    movea.l a6,a0
    move.l #37<<16|50,d0
    move.l #37<<16|152,d1
    bsr rf_window
    bne.b .out
    movea.l a6,a0
    move.w #-570,d0
    bsr rf_target
    beq.b .notfaulty
    lea.l ss_relsig(pc),a1
    bsr rf_sig
    bne.b .notfaulty
    movea.l a6,a0
    move.w #-678,d0
    bsr rf_target
    beq.b .notfaulty
    lea.l ss_shrsig(pc),a1
    bsr rf_sig
    bne.b .notfaulty
    moveq.l #FX_INSTALLED,d0
.out
    rts
.notfaulty
    moveq.l #FX_NOTFAULTY,d0
    rts
ss_install:
    lea.l ss_code(pc),a0
    move.l #ss_codeend-ss_code,d0
    bsr rf_copy
    beq.b .nomem
    movea.l a0,a3
    movea.l a6,a0
    move.w #-570,d0
    bsr rf_target
    move.l d0,ss_orig-ss_code(a3)
    movea.l a0,a1
    movea.l a3,a0
    lea.l ss_fill(pc),a2
    bsr rf_fill
    movea.l a6,a1
    movea.w #-570,a0
    move.l a3,d0
    jsr _LVOSetFunction(a6)
    moveq.l #FX_INSTALLED,d0
    rts
.nomem
    moveq.l #FX_NOMEM,d0
    rts
;What is copied: the ROM's ReleaseSemaphore, put in by ss_fill, but for the count of woken waiters before any hand-over, the way out through Permit, and the branches these move. Every register is kept, as the ROM's is.
ss_code:
    dcb.b 18,0
    bge.b .wake
.permit
    jmp _LVOPermit(a6)
.nz
    dcb.b 8,0
;The count went below 0: undone, and the ROM's own routine raises its alert.
.corrupt
    addq.w #1,14(a0)
    move.l ss_orig(pc),-(sp)
    rts
.wake
    dcb.b 6,0
    movea.l 16(a2),a1
    moveq.l #0,d0
.count
    tst.l (a1)
    beq.b .counted
    addq.l #1,d0
    movea.l (a1),a1
    bra.b .count
.counted
    move.w 44(a2),d1
    ext.l d1
    addq.l #1,d1
    cmp.l d0,d1
    bgt.b .done
    dcb.b 30,0
    bne.b .shared
    dcb.b 10,0
.done
    dcb.b 4,0
    bra.b .permit
.shared
    dcb.b 10,0
.more
    dcb.b 2,0
    beq.b .done
    dcb.b 28,0
SS_AGAIN equ *-ss_code
    dcb.b 6,0
    bra.b .more
ss_orig:
    dc.l 0
ss_codeend:
;What ss_fill takes from the ROM, in order: the count down to a release, the nested release, the saved registers, the first waiter taken off and told apart, the exclusive hand-over, the shared one, the walk to the next, and the hand-over's waking of a task once more for the walk.
ss_fill:
    dc.w 0,0,18,$18,$18,8,$2a,$3a,6,$4c,$40,30,$6c,$60,14,$7c,$72,12,$8a,$80,28,SS_AGAIN,$76,6,0,0,0
;37.175's ReleaseSemaphore and ObtainSemaphoreShared, less the position-dependent words: the jumps to Permit and the AddTail call.
ss_relsig:
    dc.w 0,$14,$18,$6e-$18,$72,$9e-$72,0,0
    dc.l $6671e38b
ss_shrsig:
    dc.w 0,$0e,$12,$38-$12,$3a,$4c-$3a,0,0
    dc.l $f21a8286
