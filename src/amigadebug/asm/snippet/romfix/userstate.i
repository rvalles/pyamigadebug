;userstate: exec 33 and 34's UserState calls Supervisor() from supervisor mode, whose 68010 entry stacks a format word the continuation never pops, so on a 68010 and up the caller returns to $0020xxxx.
;The fix is a UserState that needs no Supervisor(), being in supervisor mode already: it moves the stacks and drops to user mode itself, copied out and set in exec's vector.
    ifnd _LVOUserState
_LVOUserState equ -156
    endc
ust_pass equ PASS_COLD
ust_name:
    dc.b "exec UserState on a 68010 and up",0
    even
;The ROM's UserState whole: the same 26 bytes in every 1.2 and 1.3 image, and position independent, so a relocated kick matches too.
ust_sig:
    dc.w 0,$1a,0,0
    dc.l $e3ed921d
ust_gate:
    movea.l a6,a0
    move.l #33<<16,d0
    move.l #(34<<16)|$ffff,d1
    bsr rf_window
    bne.b .done
    btst.b #0,AttnFlags+1(a6)
    beq.b .absent
    movea.l a6,a0
    move.w #_LVOUserState,d0
    bsr rf_target
    beq.b .notfaulty
    lea.l ust_sig(pc),a1
    bsr rf_sig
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
ust_install:
    lea.l ust_code(pc),a0
    moveq.l #ust_codeend-ust_code,d0
    bsr rf_copy
    beq.b .nomem
    movea.l a6,a1
    movea.w #_LVOUserState,a0
    jsr _LVOSetFunction(a6)
    moveq.l #FX_INSTALLED,d0
    rts
.nomem
    moveq.l #FX_NOMEM,d0
    rts
;The return address stays on the caller's stack, which becomes the user stack, for an rts made in user mode.
ust_code:
    move.l sp,usp
    movea.l d0,sp
    andi.w #$dfff,sr
    rts
ust_codeend:
