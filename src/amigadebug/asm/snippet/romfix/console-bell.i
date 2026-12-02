;console.device (36.x, 37.x) calls DisplayBeep for a bell with the layer locks of its CMD_WRITE held, and DisplayBeep takes intuition's lock 4: a task holding lock 4 (LockIBase, LockPubScreenList) while it waits for those layers deadlocks both.
;A DisplayBeep replacement spots that one call by its return address and hands the screen to a task of our own, which beeps holding no layers, as V39's console does after its unlock; every other caller goes straight to the old DisplayBeep.
    ifnd _LVOFindResident
_LVOFindResident equ -96
    endc
    ifnd _LVOAddTask
_LVOAddTask equ -282
    endc
    ifnd _LVOWait
_LVOWait equ -318
    endc
    ifnd _LVOSignal
_LVOSignal equ -324
    endc
    ifnd _LVOAllocSignal
_LVOAllocSignal equ -330
    endc
    ifnd _LVOLockIBase
_LVOLockIBase equ -414
    endc
    ifnd _LVOUnlockIBase
_LVOUnlockIBase equ -420
    endc
    ifnd _LVODisplayBeep
_LVODisplayBeep equ -96
    endc
CB_SITELEN equ 22
CB_RETOFF equ 18
CB_STACK equ 2048
CB_TCB equ 92
CB_RING equ 4
CB_D_SITE equ 0
CB_D_OLD equ 4
CB_D_INTUI equ 8
CB_D_TASK equ 12
CB_D_MASK equ 16
CB_D_RING equ 20
CB_D_SIZE equ CB_D_RING+4*CB_RING
CB_TCBOFF equ (cb_tmplend-cb_tmpl+3)&-4
cb_pass equ PASS_COLD
cb_name:
    dc.b "console.device bell under layer locks",0
cb_consname:
    dc.b "console.device",0
cb_intname:
    dc.b "intuition.library",0
    even
;The bell handler's call up to the branch back into the character loop, CB_SITELEN bytes: in every 36.x and 37.x console, in no later one.
cb_sig:
    dc.w 0,CB_SITELEN,0,0
    dc.l $8a18036b
;d0 = the address after that DisplayBeep call, or 0 (Z set). Uses a2-a3.
cb_find:
    lea.l cb_consname(pc),a1
    jsr _LVOFindResident(a6)
    tst.l d0
    beq.b .done
    movea.l d0,a2
    movea.l 6(a2),a3
    suba.w #CB_SITELEN,a3
.scan
    cmpa.l a3,a2
    bhi.b .none
    cmpi.w #$206a,(a2)
    bne.b .next
    movea.l a2,a0
    lea.l cb_sig(pc),a1
    bsr rf_sig
    beq.b .found
.next
    addq.l #2,a2
    bra.b .scan
.found
    lea.l CB_RETOFF(a2),a0
    move.l a0,d0
    rts
.none
    moveq.l #0,d0
.done
    rts
cb_gate:
    lea.l cb_consname(pc),a1
    bsr rf_finddev
    beq.b .absent
    move.l #36<<16,d0
    move.l #37<<16|$ffff,d1
    bsr rf_window
    bne.b .out
    lea.l cb_intname(pc),a1
    bsr rf_findlib
    beq.b .absent
    bsr cb_find
    beq.b .notfaulty
    moveq.l #FX_INSTALLED,d0
.out
    rts
.absent
    moveq.l #FX_ABSENT,d0
    rts
.notfaulty
    moveq.l #FX_NOTFAULTY,d0
    rts
cb_install:
    bsr cb_find
    move.l d0,d2
    lea.l cb_intname(pc),a1
    bsr rf_findlib
    move.l d0,d3
    move.l #CB_TCBOFF+CB_TCB+CB_STACK,d0
    bsr rf_alloc
    beq.b .nomem
    movea.l a0,a4
    lea.l cb_tmpl(pc),a0
    movea.l a4,a1
    move.l #cb_tmplend-cb_tmpl,d0
    jsr _LVOCopyMem(a6)
    move.l d2,CB_D_SITE(a4)
    move.l d3,CB_D_INTUI(a4)
    lea.l CB_TCBOFF(a4),a1
    move.b #1,8(a1)
    lea.l cb_taskname-cb_tmpl(a4),a0
    move.l a0,10(a1)
    lea.l CB_TCB(a1),a0
    move.l a0,58(a1)
    lea.l CB_STACK(a0),a0
    move.l a0,62(a1)
    move.l a0,54(a1)
    lea.l 74(a1),a0
    lea.l 4(a0),a2
    move.l a2,(a0)
    clr.l 4(a0)
    move.l a0,8(a0)
    move.l a1,CB_D_TASK(a4)
;The task can run before the pass's own cache clear, so its copied code is cleared first.
    bsr rf_cacheclear
    lea.l cb_task-cb_tmpl(a4),a2
    suba.l a3,a3
    jsr _LVOAddTask(a6)
    movea.l d3,a1
    movea.w #_LVODisplayBeep,a0
    lea.l cb_wrap-cb_tmpl(a4),a2
    move.l a2,d0
    jsr _LVOSetFunction(a6)
    move.l d0,CB_D_OLD(a4)
    moveq.l #FX_INSTALLED,d0
    rts
.nomem
    moveq.l #FX_NOMEM,d0
    rts
;What is copied out: the data first, so the copy's base is its data; the task's TCB and stack follow it.
cb_tmpl:
    dcb.b CB_D_SIZE,0
;a0 = the screen. Keeps every register, as the console expects of a call it makes with its own a6.
cb_wrap:
    move.l a1,-(sp)
    movea.l cb_tmpl+CB_D_SITE(pc),a1
    cmpa.l 4(sp),a1
    movea.l (sp)+,a1
    bne.b .pass
    movem.l d0-d2/a0-a2/a6,-(sp)
    move.l a0,d2
    lea.l cb_tmpl(pc),a2
    movea.l 4.w,a6
    jsr _LVOForbid(a6)
    lea.l CB_D_RING(a2),a0
    suba.l a1,a1
    moveq.l #CB_RING-1,d0
.slot
    move.l (a0)+,d1
    bne.b .used
    move.l a1,d1
    bne.b .next
    lea.l -4(a0),a1
    bra.b .next
.used
    cmp.l d2,d1
    beq.b .skip
.next
    dbra d0,.slot
    move.l a1,d1
    beq.b .skip
    move.l d2,(a1)
    jsr _LVOPermit(a6)
    move.l CB_D_MASK(a2),d0
    beq.b .ret
    movea.l CB_D_TASK(a2),a1
    jsr _LVOSignal(a6)
    bra.b .ret
.skip
    jsr _LVOPermit(a6)
.ret
    movem.l (sp)+,d0-d2/a0-a2/a6
    rts
.pass
    move.l cb_tmpl+CB_D_OLD(pc),-(sp)
    rts
cb_task:
    movea.l 4.w,a6
    lea.l cb_tmpl(pc),a4
    moveq.l #-1,d0
    jsr _LVOAllocSignal(a6)
    moveq.l #1,d1
    lsl.l d0,d1
    move.l d1,CB_D_MASK(a4)
.drain
    jsr _LVOForbid(a6)
    lea.l CB_D_RING(a4),a0
    moveq.l #CB_RING-1,d2
.look
    move.l (a0),d3
    bne.b .take
    addq.l #4,a0
    dbra d2,.look
    jsr _LVOPermit(a6)
    move.l CB_D_MASK(a4),d0
    jsr _LVOWait(a6)
    bra.b .drain
.take
    clr.l (a0)
    jsr _LVOPermit(a6)
    bsr.b cb_beep
    bra.b .drain
;d3 = a screen: beeps if it is still in intuition's list, which can change once the console has let go of its layers.
cb_beep:
    movea.l CB_D_INTUI(a4),a6
    moveq.l #0,d0
    jsr _LVOLockIBase(a6)
    move.l d0,d4
    movea.l 60(a6),a0
.walk
    move.l a0,d0
    beq.b .gone
    cmpa.l d3,a0
    beq.b .found
    movea.l (a0),a0
    bra.b .walk
.gone
    moveq.l #0,d3
.found
    movea.l d4,a0
    jsr _LVOUnlockIBase(a6)
    tst.l d3
    beq.b .out
    movea.l d3,a0
    jsr _LVODisplayBeep(a6)
.out
    movea.l 4.w,a6
    rts
cb_taskname:
    dc.b "romfix console bell",0
    even
cb_tmplend:
