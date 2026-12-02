;graphics 37.35: SetRGB4 and LoadRGB4 update the copper lists under GfxBase->ActiViewCprSemaphore, and called from an interrupt, ObtainSemaphore on a held semaphore calls Wait() on whichever task was interrupted.
;A vertical-blank server doing colour cycling while a task holds that semaphore (itself calling SetRGB4, LoadRGB4 or ScrollVPort) ends in a guru, 8000 0003, 8000 0004 or 8000 000B.
;Both vectors get a wrapper: a caller on a task stack goes straight to the ROM routine, so task level is unchanged.
;A caller on exec's supervisor stack (an interrupt, a software interrupt) goes straight through too when the semaphore is free and nothing is queued, since ObtainSemaphore then cannot wait.
;Otherwise the call is copied into a ring and a task of ours, which may wait, makes it with the ROM routine; LoadRGB4 keeps at most 32 colours, as the ROM does, and with eight pending, a new one replaces the oldest.
;A call nested into the owner's own ObtainSemaphore or ReleaseSemaphore wedges the semaphore for good (measured), so anything but a free semaphore is deferred, never nested.
;The ring is applied in order, and an interrupt call finding it non-empty joins it, so interrupt calls are never reordered among themselves.
    ifnd _LVOAddTask
_LVOAddTask equ -282
    endc
    ifnd _LVODisable
_LVODisable equ -120
    endc
    ifnd _LVOEnable
_LVOEnable equ -126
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
    ifnd _LVOSetRGB4
_LVOSetRGB4 equ -288
    endc
    ifnd _LVOLoadRGB4
_LVOLoadRGB4 equ -192
    endc
    ifnd SysStkUpper
SysStkUpper equ 54
    endc
    ifnd SysStkLower
SysStkLower equ 58
    endc
    ifnd SS_QUEUECOUNT
SS_QUEUECOUNT equ 44
    endc
    ifnd gb_ActiViewCprSemaphore
gb_ActiViewCprSemaphore equ 412
    endc
SL_OLDSET equ 0
SL_OLDLOAD equ 4
SL_GFX equ 8
SL_TASK equ 12
SL_MASK equ 16
SL_HEAD equ 20
SL_TAIL equ 22
SL_COUNT equ 24
SL_RING equ 28
SL_REC equ 72
SL_N equ 8
SL_D_SIZE equ SL_RING+SL_REC*SL_N
SL_TCB equ 92
SL_STACK equ 4096
SL_TCBOFF equ (sl_tmplend-sl_tmpl+3)&-4
sl_pass equ PASS_COLD
sl_name:
    dc.b "graphics SetRGB4/LoadRGB4 from interrupts",0
sl_gfxname:
    dc.b "graphics.library",0
    even
;Each vector's stub, which hands the arguments to a body, by its first 8 bytes, and behind it the first 8 of the body.
sl_setstub:
    dc.w 0,8,0,0
    dc.l $66ca00c2
sl_setbody:
    dc.w 0,8,0,0
    dc.l $cdd27351
sl_loadstub:
    dc.w 0,8,0,0
    dc.l $949bfd72
sl_loadbody:
    dc.w 0,8,0,0
    dc.l $5e0a4e2b
;a2 = graphics, d0 = an LVO, a3 = the stub's signature with the body's behind it; Z set when both are there. Uses a4.
sl_chk:
    movea.l a2,a0
    bsr rf_target
    beq.b .bad
    movea.l d0,a4
    movea.l a4,a0
    movea.l a3,a1
    bsr rf_sig
    bne.b .bad
    movea.l 8(a4),a0
    lea.l sl_setbody-sl_setstub(a3),a1
    bra rf_sig
.bad
    moveq.l #1,d0
    rts
sl_gate:
    lea.l sl_gfxname(pc),a1
    bsr rf_findlib
    beq.b .absent
    movea.l d0,a2
;Up to the last revision before 37.41, 2.05's, which has a cure of its own; no ROM we have lies between, and the signatures decide there.
    move.l #(37<<16)|35,d0
    move.l #(37<<16)|40,d1
    bsr rf_window
    bne.b .done
    lea.l sl_setstub(pc),a3
    move.w #_LVOSetRGB4,d0
    bsr.b sl_chk
    bne.b .notfaulty
    lea.l sl_loadstub(pc),a3
    move.w #_LVOLoadRGB4,d0
    bsr.b sl_chk
    bne.b .notfaulty
    moveq.l #FX_INSTALLED,d0
.done
    rts
.absent
    moveq.l #FX_ABSENT,d0
    rts
.notfaulty
    moveq.l #FX_NOTFAULTY,d0
    rts
sl_install:
    lea.l sl_gfxname(pc),a1
    bsr rf_findlib
    move.l d0,d3
    move.l #SL_TCBOFF+SL_TCB+SL_STACK,d0
    bsr rf_alloc
    beq.w .nomem
    movea.l a0,a4
    lea.l sl_tmpl(pc),a0
    movea.l a4,a1
    move.l #sl_tmplend-sl_tmpl,d0
    jsr _LVOCopyMem(a6)
    move.l d3,SL_GFX(a4)
    movea.l d3,a0
    move.w #_LVOSetRGB4,d0
    bsr rf_target
    move.l d0,SL_OLDSET(a4)
    movea.l d3,a0
    move.w #_LVOLoadRGB4,d0
    bsr rf_target
    move.l d0,SL_OLDLOAD(a4)
    lea.l SL_TCBOFF(a4),a1
    move.b #1,8(a1)
    move.b #5,9(a1)
    lea.l sl_taskname-sl_tmpl(a4),a0
    move.l a0,10(a1)
    lea.l SL_TCB(a1),a0
    move.l a0,58(a1)
    lea.l SL_STACK(a0),a0
    move.l a0,62(a1)
    move.l a0,54(a1)
    lea.l 74(a1),a0
    lea.l 4(a0),a2
    move.l a2,(a0)
    clr.l 4(a0)
    move.l a0,8(a0)
    move.l a1,SL_TASK(a4)
;The task can run before the pass's own cache clear, so its copied code is cleared first.
    bsr rf_cacheclear
    movea.l SL_TASK(a4),a1
    lea.l sl_task-sl_tmpl(a4),a2
    suba.l a3,a3
    jsr _LVOAddTask(a6)
    movea.l d3,a1
    movea.w #_LVOSetRGB4,a0
    lea.l sl_set-sl_tmpl(a4),a2
    move.l a2,d0
    jsr _LVOSetFunction(a6)
    movea.l d3,a1
    movea.w #_LVOLoadRGB4,a0
    lea.l sl_load-sl_tmpl(a4),a2
    move.l a2,d0
    jsr _LVOSetFunction(a6)
    moveq.l #FX_INSTALLED,d0
    rts
.nomem
    moveq.l #FX_NOMEM,d0
    rts
;What is copied out: the data first, so the copy's base is its data; the task's TCB and stack follow it.
sl_tmpl:
    dcb.b SL_D_SIZE,0
;Z set when a call may go straight to the ROM routine: nothing queued and the semaphore free. a6 = graphics.
sl_busy:
    move.l a0,-(sp)
    lea.l sl_tmpl(pc),a0
    tst.w SL_COUNT(a0)
    bne.b .done
    movea.l gb_ActiViewCprSemaphore(a6),a0
    cmpi.w #-1,SS_QUEUECOUNT(a0)
.done
    movea.l (sp)+,a0
    rts
;a2 = the data, interrupts masked: a3 = the next free record, counted in; a full ring gives up its oldest.
sl_slot:
    cmpi.w #SL_N,SL_COUNT(a2)
    blo.b .room
    addi.w #SL_REC,SL_TAIL(a2)
    cmpi.w #SL_REC*SL_N,SL_TAIL(a2)
    blo.b .dropped
    clr.w SL_TAIL(a2)
.dropped
    subq.w #1,SL_COUNT(a2)
.room
    lea.l SL_RING(a2),a3
    adda.w SL_HEAD(a2),a3
    addi.w #SL_REC,SL_HEAD(a2)
    cmpi.w #SL_REC*SL_N,SL_HEAD(a2)
    blo.b .keep
    clr.w SL_HEAD(a2)
.keep
    addq.w #1,SL_COUNT(a2)
    rts
;a2 = the data: wakes the task. Keeps a6.
sl_wake:
    move.l a6,-(sp)
    movea.l 4.w,a6
    move.l SL_MASK(a2),d0
    beq.b .none
    movea.l SL_TASK(a2),a1
    jsr _LVOSignal(a6)
.none
    movea.l (sp)+,a6
    rts
;a0 = vp, d0 = pen, d1-d3 = red, green, blue; a6 = GfxBase, as for a library call. Keeps everything the ROM routine keeps.
sl_set:
    move.l a0,-(sp)
    movea.l 4.w,a0
    cmpa.l SysStkLower(a0),sp
    blo.b .task
    cmpa.l SysStkUpper(a0),sp
    blo.b .system
.task
    movea.l (sp)+,a0
    bra.b sl_setgo
.system
    movea.l (sp)+,a0
    bsr.b sl_busy
    beq.b sl_setgo
    movem.l a2-a3,-(sp)
    lea.l sl_tmpl(pc),a2
    move.w sr,-(sp)
    ori.w #$0700,sr
    bsr.b sl_slot
    move.l a0,(a3)+
    clr.w (a3)+
    move.w d0,(a3)+
    move.w d1,(a3)+
    move.w d2,(a3)+
    move.w d3,(a3)+
    move.w (sp)+,sr
    bsr.b sl_wake
    movem.l (sp)+,a2-a3
    moveq.l #0,d0
    rts
sl_setgo:
    move.l sl_tmpl+SL_OLDSET(pc),-(sp)
    rts
;a0 = vp, a1 = colours, d0 = count; a6 = GfxBase.
sl_load:
    move.l a0,-(sp)
    movea.l 4.w,a0
    cmpa.l SysStkLower(a0),sp
    blo.b .task
    cmpa.l SysStkUpper(a0),sp
    blo.b .system
.task
    movea.l (sp)+,a0
    bra.b sl_loadgo
.system
    movea.l (sp)+,a0
    bsr.b sl_busy
    beq.b sl_loadgo
    movem.l d2/a2-a3,-(sp)
    lea.l sl_tmpl(pc),a2
    move.w sr,-(sp)
    ori.w #$0700,sr
    bsr.b sl_slot
    move.l a0,(a3)+
    move.w #1,(a3)+
    move.w d0,d2
    bgt.b .pos
    moveq.l #0,d2
.pos
    cmpi.w #32,d2
    ble.b .clip
    moveq.l #32,d2
.clip
    move.w d2,(a3)+
    bra.b .next
.copy
    move.w (a1)+,(a3)+
.next
    dbra d2,.copy
    move.w (sp)+,sr
    bsr.b sl_wake
    movem.l (sp)+,d2/a2-a3
    moveq.l #0,d0
    rts
sl_loadgo:
    move.l sl_tmpl+SL_OLDLOAD(pc),-(sp)
    rts
sl_task:
    movea.l 4.w,a6
    lea.l sl_tmpl(pc),a4
    moveq.l #-1,d0
    jsr _LVOAllocSignal(a6)
    moveq.l #1,d1
    lsl.l d0,d1
    move.l d1,SL_MASK(a4)
.drain
    jsr _LVODisable(a6)
    tst.w SL_COUNT(a4)
    beq.b .wait
    move.w SL_TAIL(a4),d2
    lea.l SL_RING(a4),a0
    adda.w d2,a0
    lea.l -SL_REC(sp),sp
    movea.l sp,a1
    moveq.l #SL_REC/4-1,d0
.copy
    move.l (a0)+,(a1)+
    dbra d0,.copy
    addi.w #SL_REC,d2
    cmpi.w #SL_REC*SL_N,d2
    blo.b .tail
    moveq.l #0,d2
.tail
    move.w d2,SL_TAIL(a4)
    subq.w #1,SL_COUNT(a4)
    jsr _LVOEnable(a6)
    movea.l SL_GFX(a4),a6
    movea.l (sp),a0
    moveq.l #0,d0
    move.w 6(sp),d0
    tst.w 4(sp)
    bne.b .load
    move.w 8(sp),d1
    move.w 10(sp),d2
    move.w 12(sp),d3
    movea.l SL_OLDSET(a4),a5
    bra.b .call
.load
    lea.l 8(sp),a1
    movea.l SL_OLDLOAD(a4),a5
.call
    jsr (a5)
    lea.l SL_REC(sp),sp
    movea.l 4.w,a6
    bra.b .drain
.wait
    jsr _LVOEnable(a6)
    move.l SL_MASK(a4),d0
    jsr _LVOWait(a6)
    bra.b .drain
sl_taskname:
    dc.b "romfix SetRGB4",0
    even
sl_tmplend:
