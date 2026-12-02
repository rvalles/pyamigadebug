;intuition 37.318 gives IDCMP_MOUSEMOVE and IDCMP_MOUSEBUTTONS the input event's ie_EventAddress as IAddress, the pointer's x<<16|y, odd whenever y is; 1.3, 36.x, 37.331 and 3.x give the message's window.
;A 1.3-era program reading a GadgetID through such an IAddress takes an address error on a 68000.
;A PutMsg wrapper spots intuition's IDCMP send by its two return addresses and sets those two classes' IAddress to the message's IDCMPWindow; every other PutMsg goes straight on.
    ifnd _LVOFindResident
_LVOFindResident equ -96
    endc
    ifnd _LVODisable
_LVODisable equ -120
    endc
    ifnd _LVOEnable
_LVOEnable equ -126
    endc
    ifnd _LVOPutMsg
_LVOPutMsg equ -366
    endc
IA_SITE equ $52a0
IA_SITELEN equ 78
IA_SEND equ $5c
IA_STUBLEN equ 20
ia_pass equ PASS_COLD
ia_name:
    dc.b "intuition IAddress of mouse messages",0
ia_intname:
    dc.b "intuition.library",0
    even
;At IA_SITE from the RomTag, IA_SITELEN bytes: the message routine's IAddress store, which gives every class but RAWKEY the caller's IAddress, then its call to the send routine.
;Then the send routine at IA_SEND from there, 16 bytes and 10 around its Forbid stub's address, up to its jsr to the PutMsg stub.
ia_sig:
    dc.w 0,IA_SITELEN,IA_SEND,16,IA_SEND+20,10,0,0
    dc.l $3f863be9
;The PutMsg stub whole, IA_STUBLEN bytes: a6 saved, SysBase from IntuitionBase+1380, then PutMsg.
ia_stubsig:
    dc.w 0,IA_STUBLEN,0,0
    dc.l $7e01e88b
;d0 = the return address in the PutMsg stub and d3 = the one in the send routine, when all three are there (else d0 = 0, Z set). Uses d3/a2.
ia_find:
    lea.l ia_intname(pc),a1
    jsr _LVOFindResident(a6)
    tst.l d0
    beq.b .done
    movea.l d0,a2
    lea.l IA_SITE(a2),a2
    movea.l a2,a0
    lea.l ia_sig(pc),a1
    bsr rf_sig
    bne.b .none
    lea.l IA_SEND(a2),a2
    lea.l 34(a2),a0
    move.l a0,d3
    movea.l 30(a2),a2
    movea.l a2,a0
    lea.l ia_stubsig(pc),a1
    bsr rf_sig
    bne.b .none
    lea.l 16(a2),a0
    move.l a0,d0
    rts
.none
    moveq.l #0,d0
.done
    rts
ia_gate:
    lea.l ia_intname(pc),a1
    bsr rf_findlib
    beq.b .absent
    move.l #(37<<16)|318,d0
    move.l d0,d1
    bsr rf_window
    bne.b .out
    bsr.b ia_find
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
ia_install:
    bsr ia_find
    move.l d0,d2
    lea.l ia_tmpl(pc),a0
    moveq.l #ia_tmplend-ia_tmpl,d0
    bsr rf_copy
    beq.b .nomem
    movea.l a0,a2
    move.l d2,ia_wrap+2-ia_tmpl(a2)
    move.l d3,ia_ours+2-ia_tmpl(a2)
    bsr rf_cacheclear
;Interrupts call PutMsg too, so none may run the wrapper before it has the old vector.
    jsr _LVODisable(a6)
    movea.l a6,a1
    movea.w #_LVOPutMsg,a0
    lea.l ia_wrap-ia_tmpl(a2),a3
    move.l a3,d0
    jsr _LVOSetFunction(a6)
    move.l d0,(a2)
    jsr _LVOEnable(a6)
    moveq.l #FX_INSTALLED,d0
    rts
.nomem
    moveq.l #FX_NOMEM,d0
    rts
;What is copied out: the old PutMsg first, then the wrapper, whose two compares get intuition's return addresses at install.
ia_tmpl:
    dc.l 0
;a0 = a port, a1 = a message: no register changes, so PutMsg's own contract stands.
ia_wrap:
    cmpi.l #-1,(sp)
    beq.b ia_ours
ia_onward:
    move.l ia_tmpl(pc),-(sp)
    rts
;The stub's saved a6 sits between its own return address and the send routine's.
ia_ours:
    cmpi.l #-1,8(sp)
    bne.b ia_onward
    cmpi.l #8,20(a1)
    beq.b .fix
    cmpi.l #16,20(a1)
    bne.b ia_onward
.fix
    move.l 44(a1),28(a1)
    bra.b ia_onward
ia_tmplend:
