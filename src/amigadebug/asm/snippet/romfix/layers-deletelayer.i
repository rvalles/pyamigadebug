;layers 33.31 to 34.1 (1.2 and 1.3): DeleteLayer's routine reads Layer.LayerInfo for the unlock only after the delete has freed the Layer, so a task that reuses those 160 bytes first leaves the Layer_Info locked for good and has the releases land in its own block.
;CreateUpfrontLayer calls the same routine when moving its new layer to the front fails, so both vectors get a replacement made of the ROM's own routines, called in the ROM's order.
;The replacement delete reads LayerInfo once, before anything is freed, and unlocks that; a6 goes through untouched, since the ROM's routines take ExecBase and GfxBase from LayersBase.
    ifnd _LVOCreateUpfrontLayer
_LVOCreateUpfrontLayer equ -36
    endc
    ifnd _LVODeleteLayer
_LVODeleteLayer equ -90
    endc
    ifnd lr_DamageList
lr_DamageList equ 156
    endc
ldl_pass equ PASS_COLD
ldl_name:
    dc.b "layers DeleteLayer unlock",0
ldl_layname:
    dc.b "layers.library",0
    even
;The call displacements between each signature's chunks differ by ROM.
;DeleteLayer's vector code, which hands the layer to the routine.
ldl_dlsig:
    dc.w 0,4,6,4,0,0
    dc.l $b901aa77
;The routine, but for the displacements of its calls to the lock (at 12) and the unlock (at 32); its delete is the code at 46.
ldl_rsig:
    dc.w 0,12,14,18,34,12,0,0
    dc.l $0267cb72
;CreateUpfrontLayer's vector code, which hands the eight arguments to its body.
ldl_cusig:
    dc.w 0,12,14,6,0,0
    dc.l $d02b0002
;Its body in 34.1, led by the offsets of its calls' displacements: CreateBehindLayer's body, UpfrontLayer's, the ClearRegion stub and the routine.
ldl_c34:
    dc.b 44,60,74,82
ldl_c34sig:
    dc.w 0,44,46,14,62,12,76,6,84,14,0,0
    dc.l $af6531da
;The same body in 33.31 and 33.33, compiled differently.
ldl_c33:
    dc.b 44,62,76,84
ldl_c33sig:
    dc.w 0,44,46,16,64,12,78,6,86,14,0,0
    dc.l $9891e114
;d0 = the faulty routine (Z clear) when both vectors still go to the ROM's code around it, else 0 (Z set); a2 = layers, a3 = CreateUpfrontLayer's body, a4 = its variant. Uses d2-d3.
ldl_find:
    lea.l ldl_layname(pc),a1
    bsr rf_findlib
    beq.b .none
    movea.l a0,a2
    move.w #_LVODeleteLayer,d0
    bsr rf_target
    beq.b .none
    move.l d0,d2
    lea.l ldl_dlsig(pc),a1
    bsr rf_sig
    bne.b .none
    movea.l d2,a0
    addq.l #4,a0
    adda.w (a0),a0
    move.l a0,d2
    lea.l ldl_rsig(pc),a1
    bsr rf_sig
    bne.b .none
    movea.l a2,a0
    move.w #_LVOCreateUpfrontLayer,d0
    bsr rf_target
    beq.b .none
    movea.l d0,a3
    lea.l ldl_cusig(pc),a1
    bsr rf_sig
    bne.b .none
    lea.l 12(a3),a3
    adda.w (a3),a3
    lea.l ldl_c34(pc),a4
    bsr.b .body
    beq.b .found
    lea.l ldl_c33(pc),a4
    bsr.b .body
    bne.b .none
.found
    move.l d2,d0
    rts
.none
    moveq.l #0,d0
    rts
;Z set when the body at a3 is variant a4 and its last call goes to the routine in d2.
.body
    movea.l a3,a0
    lea.l 4(a4),a1
    bsr rf_sig
    bne.b .out
    moveq.l #0,d0
    move.b 3(a4),d0
    lea.l 0(a3,d0.w),a0
    adda.w (a0),a0
    cmpa.l d2,a0
.out
    rts
ldl_gate:
    lea.l ldl_layname(pc),a1
    bsr rf_findlib
    beq.b .absent
    move.l #(33<<16)|31,d0
    move.l #(34<<16)|1,d1
    bsr rf_window
    bne.b .out
    bsr ldl_find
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
ldl_install:
    bsr ldl_find
    move.l d0,d2
    lea.l ldl_tmpl(pc),a0
    move.l #ldl_tmplend-ldl_tmpl,d0
    bsr rf_copy
    beq.b .nomem
    movea.l d2,a1
    lea.l 12(a1),a1
    adda.w (a1),a1
    move.l a1,ldl_jlock+2-ldl_tmpl(a0)
    movea.l d2,a1
    lea.l 46(a1),a1
    move.l a1,ldl_jcore+2-ldl_tmpl(a0)
    movea.l d2,a1
    lea.l 32(a1),a1
    adda.w (a1),a1
    move.l a1,ldl_junlock+2-ldl_tmpl(a0)
    moveq.l #0,d0
    move.b (a4),d0
    lea.l 0(a3,d0.w),a1
    adda.w (a1),a1
    move.l a1,ldl_jbehind+2-ldl_tmpl(a0)
    move.b 1(a4),d0
    lea.l 0(a3,d0.w),a1
    adda.w (a1),a1
    move.l a1,ldl_jupfront+2-ldl_tmpl(a0)
    move.b 2(a4),d0
    lea.l 0(a3,d0.w),a1
    adda.w (a1),a1
    move.l a1,ldl_jclear+2-ldl_tmpl(a0)
    movea.l a0,a3
    movea.l a2,a1
    movea.w #_LVODeleteLayer,a0
    lea.l ldl_dlvo-ldl_tmpl(a3),a4
    move.l a4,d0
    jsr _LVOSetFunction(a6)
    movea.l a2,a1
    movea.w #_LVOCreateUpfrontLayer,a0
    lea.l ldl_cuvo-ldl_tmpl(a3),a4
    move.l a4,d0
    jsr _LVOSetFunction(a6)
    moveq.l #FX_INSTALLED,d0
    rts
.nomem
    moveq.l #FX_NOMEM,d0
    rts
;What is copied out: both replacements, whose six calls into the ROM get their targets at install.
ldl_tmpl:
;DeleteLayer, a1 = the Layer: ldl_delete's work and its d0.
ldl_dlvo:
    move.l a1,-(sp)
    bsr.b ldl_delete
    addq.l #4,sp
    rts
;CreateUpfrontLayer: the layer made behind the others, then brought to the front with its damage cleared, or deleted again when that fails; d0 = the Layer or 0.
ldl_cuvo:
    movem.l d0-d4/a2,-(sp)
    movem.l a0-a1,-(sp)
ldl_jbehind equ *
    jsr ($0).l
    lea.l 32(sp),sp
    tst.l d0
    beq.b .done
;The Layer gets a slot of its own, since a C callee may write over its arguments; that slot is also ldl_delete's argument.
    move.l d0,-(sp)
    move.l d0,-(sp)
ldl_jupfront equ *
    jsr ($0).l
    addq.l #4,sp
    tst.l d0
    beq.b .fail
    movea.l (sp),a0
    move.l lr_DamageList(a0),-(sp)
ldl_jclear equ *
    jsr ($0).l
    addq.l #4,sp
    move.l (sp)+,d0
    rts
.fail
    bsr.b ldl_delete
    addq.l #4,sp
    moveq.l #0,d0
.done
    rts
;The routine's work for the Layer at 4(sp), with LayerInfo read before the delete frees the Layer and kept on the stack as the unlock's argument: d0 = 1 when deleted, 0 when the lock failed.
ldl_delete:
    movea.l 4(sp),a0
    move.l 68(a0),-(sp)
    move.l (sp),-(sp)
ldl_jlock equ *
    jsr ($0).l
    addq.l #4,sp
    tst.l d0
    beq.b .out
    move.l 8(sp),-(sp)
ldl_jcore equ *
    jsr ($0).l
    addq.l #4,sp
ldl_junlock equ *
    jsr ($0).l
    moveq.l #1,d0
.out
    addq.l #4,sp
    rts
ldl_tmplend:
