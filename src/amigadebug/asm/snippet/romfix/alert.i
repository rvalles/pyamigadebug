;alert: exec 33 and 34's Alert rejects an ExecBase with any bit of $00FF0001 set, and 1.2 and 1.3 put ExecBase at $C00276 whenever RAM answers at $C00000.
;Alert then blinks the power LED and resets where a recoverable alert should be drawn and return, and exec's default trap code falls into the same test.
;The fix copies the ROM's code up to that test, testing only bit 0 as 2.x does, then jumps back into the ROM; Alert's vector and every pointer to the ROM's trap code get the copy.
;An exception taken in supervisor mode still reaches the ROM's test: exec's dispatcher branches there directly.
    ifnd _LVODisable
_LVODisable equ -120
    endc
    ifnd _LVOEnable
_LVOEnable equ -126
    endc
    ifnd _LVOAlert
_LVOAlert equ -108
    endc
    ifnd ThisTask
ThisTask equ 276
    endc
    ifnd TaskTrapCode
TaskTrapCode equ 304
    endc
    ifnd TaskExceptCode
TaskExceptCode equ 308
    endc
    ifnd TaskReady
TaskReady equ 406
    endc
    ifnd TaskWait
TaskWait equ 420
    endc
    ifnd TC_EXCEPTCODE
TC_EXCEPTCODE equ 42
    endc
    ifnd TC_TRAPCODE
TC_TRAPCODE equ 50
    endc
;Offsets from the ROM's trap code: Alert's entry, the code after the test's bne, which ends the faulty site, and where that bne goes.
ALT_ENTRY equ $22
ALT_CONT equ ALT_ENTRY+$30
ALT_BLINK equ ALT_ENTRY+$88
alt_pass equ PASS_COLD
alt_name:
    dc.b "exec alert path with ExecBase above 64K",0
    even
;The trap code, then Alert up to the branch after its test, ALT_CONT bytes: the same in every 1.2 and 1.3 image, and in no 2.x or later one.
alt_sig:
    dc.w 0,ALT_CONT,0,0
    dc.l $019fc973
;d0 and a0 = the ROM's trap code when Alert's vector leads to the faulty test behind it, else 0 (Z set).
alt_find:
    movea.l a6,a0
    moveq.l #_LVOAlert,d0
    bsr rf_target
    beq.b .done
    suba.w #ALT_ENTRY,a0
    move.l a0,-(sp)
    lea.l alt_sig(pc),a1
    bsr rf_sig
    movea.l (sp)+,a0
    beq.b .found
    suba.l a0,a0
.found
    move.l a0,d0
.done
    rts
alt_gate:
    movea.l a6,a0
    move.l #33<<16,d0
    move.l #(34<<16)|$ffff,d1
    bsr rf_window
    bne.b .done
    bsr.b alt_find
    beq.b .notfaulty
    moveq.l #FX_INSTALLED,d0
.done
    rts
.notfaulty
    moveq.l #FX_NOTFAULTY,d0
    rts
;AddTask copies the default trap and exception code into each task, and 1.x's dos traps through TaskTrapCode as it then stands, so the ROM's is swapped wherever it is kept.
alt_install:
    bsr.b alt_find
    movea.l a0,a3
    lea.l alt_tmpl(pc),a0
    moveq.l #alt_tmplend-alt_tmpl,d0
    bsr rf_copy
    beq.b .nomem
    movea.l a0,a4
    movea.l a3,a1
    lea.l alt_fill(pc),a2
    bsr rf_fill
    lea.l ALT_CONT(a3),a0
    move.l a0,alt_cont+2-alt_tmpl(a4)
    lea.l ALT_BLINK(a3),a0
    move.l a0,alt_blink+2-alt_tmpl(a4)
    jsr _LVODisable(a6)
    lea.l TaskTrapCode(a6),a0
    bsr.b alt_swap
    lea.l TaskExceptCode(a6),a0
    bsr.b alt_swap
    movea.l ThisTask(a6),a1
    bsr.b alt_task
    lea.l TaskReady(a6),a2
    bsr.b alt_tasks
    lea.l TaskWait(a6),a2
    bsr.b alt_tasks
    jsr _LVOEnable(a6)
    movea.l a6,a1
    movea.w #_LVOAlert,a0
    lea.l alt_alert-alt_tmpl(a4),a2
    move.l a2,d0
    jsr _LVOSetFunction(a6)
    moveq.l #FX_INSTALLED,d0
    rts
.nomem
    moveq.l #FX_NOMEM,d0
    rts
;a0 = where a pointer to code is kept: the ROM's trap code (a3) there becomes the copy's (a4).
alt_swap:
    cmpa.l (a0),a3
    bne.b .done
    move.l a4,(a0)
.done
    rts
;a2 = a list of tasks.
alt_tasks:
    movea.l (a2),a2
.next
    tst.l (a2)
    beq.b .done
    movea.l a2,a1
    bsr.b alt_task
    movea.l (a2),a2
    bra.b .next
.done
    rts
;a1 = a task.
alt_task:
    lea.l TC_TRAPCODE(a1),a0
    bsr.b alt_swap
    lea.l TC_EXCEPTCODE(a1),a0
    bra.b alt_swap
;What is copied: the ROM's trap code and Alert as far as the test, put in by alt_fill, but for both branches to the blink and the mask, then a jmp into the ROM for each way out.
alt_tmpl:
alt_trap:
    dcb.b ALT_ENTRY,0
alt_alert:
    dcb.b 18,0
    beq.b alt_blink
    dcb.b 18,0
    andi.l #1,d1
    bne.b alt_blink
alt_cont:
    dc.w $4ef9
    dc.l 0
alt_blink:
    dc.w $4ef9
    dc.l 0
alt_tmplend:
;What alt_fill takes from the ROM: the trap code and Alert up to the look for an alert already pending, then the record of this one up to the mask.
alt_fill:
    dc.w 0,0,ALT_ENTRY+18,ALT_ENTRY+20,ALT_ENTRY+22,18,0,0,0
