;memory-pools: exec 39.27 to 40.11's FreePooled tests a puddle for emptiness with the longword at +32, past its MemHeader, where mh_Free is +28; nothing writes +32.
;So an emptied puddle stays until DeletePool, and one whose stale +32 equals the puddle size is freed with live blocks still in it.
;Nothing in the ROM calls FreePooled, so a replacement in exec's vector reaches every caller: the ROM's routine reading +28, calling the ROM's own Deallocate as its bsr does.
;An image fixed in place has $001C for the routine's $0020 at +$56, has neither build's signature and is left alone.
    ifnd _LVOFreePooled
_LVOFreePooled equ -714
    endc
PL_CALL equ $2a ;where FreePooled hands the chunk to Deallocate, in 39.27's routine and in the later one alike
PL_LEN equ $8c
pl_pass equ PASS_COLD
pl_name:
    dc.b "exec FreePooled empty puddle test",0
    even
;FreePooled whole, less its call's displacement, in each of its two builds, with what the build's fill takes: 3.0's and 3.1's, then exec 39.27's, whose unlink is two bytes longer.
pl_sig:
    dc.w 0,PL_CALL+4,PL_CALL+6,PL_LEN-PL_CALL-6,0,0
    dc.l $5d0cafa6
pl_fill:
    dc.w 8,8,4,14,14,8,24,24,4,30,30,14,50,48,36,90,88,18,112,110,30,0,0,0
pl_sig27:
    dc.w 0,PL_CALL+4,PL_CALL+6,PL_LEN+2-PL_CALL-6,0,0
    dc.l $b19b036a
pl_fill27:
    dc.w 8,8,4,14,14,8,24,24,4,30,30,14,50,48,36,90,88,18,112,112,30,0,0,0
;a0 = FreePooled's code: Z set, a3 = it and a2 = its fill table when it is one of the two builds.
pl_build:
    movea.l a0,a3
    lea.l pl_sig(pc),a1
    lea.l pl_fill(pc),a2
    bsr rf_sig
    beq.b .done
    movea.l a3,a0
    lea.l pl_sig27(pc),a1
    lea.l pl_fill27(pc),a2
    bsr rf_sig
.done
    rts
pl_gate:
    movea.l a6,a0
    move.l #(39<<16)|27,d0
    move.l #(40<<16)|11,d1
    bsr rf_window
    bne.b .done
    movea.l a6,a0
    move.w #_LVOFreePooled,d0
    bsr rf_target
    beq.b .notfaulty
    bsr.b pl_build
    bne.b .notfaulty
    moveq.l #FX_INSTALLED,d0
.done
    rts
.notfaulty
    moveq.l #FX_NOTFAULTY,d0
    rts
pl_install:
    movea.l a6,a0
    move.w #_LVOFreePooled,d0
    bsr rf_target
    bsr.b pl_build
    lea.l pl_code(pc),a0
    move.l #pl_codeend-pl_code,d0
    bsr rf_copy
    beq.b .nomem
    movea.l a3,a1
    bsr rf_fill
    movea.w PL_CALL+4(a3),a1
    lea.l PL_CALL+4(a3,a1.l),a1
    move.l a1,PL_DEALLOC(a0)
    move.l a0,d0
    movea.l a6,a1
    movea.w #_LVOFreePooled,a0
    jsr _LVOSetFunction(a6)
    moveq.l #FX_INSTALLED,d0
    rts
.nomem
    moveq.l #FX_NOMEM,d0
    rts
;What is copied: the ROM's routine, put in by its build's fill, but for the test reading +28, the call of Deallocate made absolute with the branches across it, and the unlink in its shorter form.
;a0 = the pool, a1 = the memory, d0 = its size; every register ends as the ROM's leaves it, and a6 is used only where the ROM's uses it, for FreeVec and Alert.
pl_code:
    move.l a0,d1
    beq.b .out
    move.l a1,d1
    beq.b .out
    dcb.b 4,0
    bhs.b .large
    dcb.b 8,0
    beq.b .alert
    dcb.b 4,0
    beq.b .alert
    dcb.b 14,0
.call
    dc.w $4eb9
    dc.l 0
    dcb.b 36,0
    move.l 28(a1),d0
    dcb.b 10,0
.out
    dcb.b 2,0
.large
    dcb.b 6,0
    movea.l (a1)+,a0
    movea.l (a1),a1
    dcb.b 12,0
.alert
    dcb.b 18,0
PL_DEALLOC equ .call+2-pl_code
pl_codeend:
