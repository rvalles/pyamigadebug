;console.device 36.519 to 37.157: CMD_CLEAR loads the request's unit into a0 but clears the input queue's indices through a2, which BeginIO leaves as the caller's. The queue survives and 4 bytes at the caller's a2+374 are zeroed, an address error on a 68000 when a2 is odd.
;The wrapper hands CMD_CLEAR to the ROM's BeginIO with a2 = io_Unit, so the ROM's own routine clears the unit, and restores a2 after.
    ifnd _LVOFindResident
_LVOFindResident equ -96
    endc
CCL_SITELEN equ 10
CCL_BEGINIO equ -30
CCL_D_OLD equ 0
ccl_pass equ PASS_COLD
ccl_name:
    dc.b "console.device CMD_CLEAR",0
ccl_consname:
    dc.b "console.device",0
    even
;The faulty routine's last CCL_SITELEN bytes: the unit taken from the request, then the clear that goes through a2 instead, and the rts.
ccl_sig:
    dc.w 0,CCL_SITELEN,0,0
    dc.l $d674361f
;d0 = the address BeginIO's vector jumps to, when it lies in the console resident and the faulty routine is in that resident (else 0, Z set); d3 = the device. Uses d2-d3/a2-a3.
ccl_find:
    lea.l ccl_consname(pc),a1
    bsr rf_finddev
    beq.b .none
    move.l a0,d3
    move.w #CCL_BEGINIO,d0
    bsr rf_target
    beq.b .none
    move.l d0,d2
    lea.l ccl_consname(pc),a1
    jsr _LVOFindResident(a6)
    tst.l d0
    beq.b .none
    movea.l d0,a2
    cmp.l a2,d2
    blo.b .none
    cmp.l 6(a2),d2
    bhs.b .none
    movea.l 6(a2),a3
    suba.w #CCL_SITELEN,a3
.scan
    cmpa.l a3,a2
    bhi.b .none
    cmpi.w #$2069,(a2)
    bne.b .next
    movea.l a2,a0
    lea.l ccl_sig(pc),a1
    bsr rf_sig
    beq.b .found
.next
    addq.l #2,a2
    bra.b .scan
.found
    move.l d2,d0
    rts
.none
    moveq.l #0,d0
    rts
ccl_gate:
    lea.l ccl_consname(pc),a1
    bsr rf_finddev
    beq.b .absent
    move.l #(36<<16)|519,d0
    move.l #(37<<16)|157,d1
    bsr rf_window
    bne.b .out
    bsr ccl_find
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
ccl_install:
    bsr ccl_find
    move.l d0,d2
    lea.l ccl_tmpl(pc),a0
    moveq.l #ccl_tmplend-ccl_tmpl,d0
    bsr rf_copy
    beq.b .nomem
    move.l d2,CCL_D_OLD(a0)
    lea.l ccl_wrap-ccl_tmpl(a0),a2
    bsr rf_cacheclear
    movea.l d3,a1
    movea.w #CCL_BEGINIO,a0
    move.l a2,d0
    jsr _LVOSetFunction(a6)
    moveq.l #FX_INSTALLED,d0
    rts
.nomem
    moveq.l #FX_NOMEM,d0
    rts
;What is copied out: the old BeginIO first, so the copy's base is its data.
ccl_tmpl:
    dc.l 0
;a1 = the request, a6 = the device: registers end as the ROM leaves them, a2 is saved and restored around CMD_CLEAR.
ccl_wrap:
    cmpi.w #5,28(a1)
    bne.b .pass
    move.l a2,-(sp)
    movea.l 24(a1),a2
    pea.l .back(pc)
    move.l ccl_tmpl(pc),-(sp)
    rts
.back
    movea.l (sp)+,a2
    rts
.pass
    move.l ccl_tmpl(pc),-(sp)
    rts
ccl_tmplend:
