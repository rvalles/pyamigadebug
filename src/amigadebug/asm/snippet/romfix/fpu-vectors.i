;fpu-vectors: exec 33 and 34 set exception vectors 2 to 47 at cold start and never 48 to 63, so on a 68020 an FPU or MMU exception jumps to whatever those hold, 0 on a cleared machine.
;2.x leads all of them into exec's dispatch: the task's trap code with the vector number on the stack in user mode, exec's crash alert in supervisor mode.
;Each of 48 to 63 that is 0 gets exec's own 68010 handler, found in the bus error vector, which takes the number from the frame and dispatches so.
;Being in the ROM it stays valid through a warm reset, which leaves 48 to 63 as they were, where a stub from rf_alloc would be freed; a vector already holding it counts as fixed.
;Only a 68020 or later takes these vectors, through its coprocessor interface or its own FPU or MMU, so a 68000 or 68010 is left alone.
    ifnd AFB_68020
AFB_68020 equ 1
    endc
FPV_FIRST equ 48
FPV_COUNT equ 16
fpv_pass equ PASS_COLD
fpv_name:
    dc.b "exec FPU and MMU exception vectors",0
    even
;The handler and the trap code path after it, 46 bytes, the same in every 1.2 and 1.3 image, and before them 8 of the dispatch it branches back to, which opens FPV_DISPATCH before it.
FPV_DISPATCH equ $22
fpv_sig:
    dc.w -FPV_DISPATCH,8,0,46,0,0
    dc.l $d6afb732
;a2 = the vector table, a3 = exec's handler, taken from the bus error vector; Z set when that is exec's.
fpv_find:
    move.l a5,-(sp)
    lea.l .vbr(pc),a5
    jsr _LVOSupervisor(a6)
    movea.l (sp)+,a5
    movea.l d0,a2
    movea.l 8(a2),a3
    movea.l a3,a0
    lea.l fpv_sig(pc),a1
    bra rf_sig
.vbr
    machine 68010
    movec vbr,d0
    machine 68000
    rte
fpv_gate:
    movea.l a6,a0
    move.l #33<<16,d0
    move.l #(34<<16)|$ffff,d1
    bsr rf_window
    bne.b .done
    moveq.l #FX_ABSENT,d0
    btst.b #AFB_68020,AttnFlags+1(a6)
    beq.b .done
    bsr.b fpv_find
    bne.b .notfaulty
    lea.l FPV_FIRST*4(a2),a0
    moveq.l #FPV_COUNT-1,d1
.vector
    move.l (a0)+,d0
    beq.b .faulty
    cmpa.l d0,a3
    beq.b .faulty
    dbra d1,.vector
.notfaulty
    moveq.l #FX_NOTFAULTY,d0
.done
    rts
.faulty
    moveq.l #FX_INSTALLED,d0
    rts
fpv_install:
    bsr.b fpv_find
    lea.l FPV_FIRST*4(a2),a0
    moveq.l #FPV_COUNT-1,d1
.vector
    tst.l (a0)+
    bne.b .next
    move.l a3,-4(a0)
.next
    dbra d1,.vector
    moveq.l #FX_INSTALLED,d0
    rts
