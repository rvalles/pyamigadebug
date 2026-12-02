;cia-priority: cia.resource 36.5 to 37.11 puts ciaa's PORTS server and ciab's EXTER server at priority -100, and exec's dispatch ends a chain at the first server returning Z clear.
;So any server ahead of them that claims an interrupt keeps the CIA's own from timer.device, the keyboard and every other ICR handler, and the CIA holds its line until its ICR is read.
;The fix moves each server below 0 to +120, where V39 puts the same server code, re-sorting it on its live chain under Disable.
    ifnd _LVOFindResident
_LVOFindResident equ -96
    endc
    ifnd _LVODisable
_LVODisable equ -120
    endc
    ifnd _LVOEnable
_LVOEnable equ -126
    endc
    ifnd _LVORemove
_LVORemove equ -252
    endc
    ifnd IntVects
IntVects equ 84
    endc
CP_PRI equ 120
CP_SITELEN equ 12
cp_pass equ PASS_COLD
cp_name:
    dc.b "CIA interrupt server priority",0
cp_resname:
    dc.b "cia.resource",0
cp_ciaaname:
    dc.b "ciaa.resource",0
cp_ciabname:
    dc.b "ciab.resource",0
    even
;The init's setup of each server's node, CP_SITELEN bytes: NT_INTERRUPT, then priority -100.
cp_sig:
    dc.w 0,CP_SITELEN,0,0
    dc.l $ddc7db7d
cp_gate:
    lea.l cp_resname(pc),a1
    jsr _LVOFindResident(a6)
    tst.l d0
    beq.b .absent
    movea.l d0,a2
    movea.l 18(a2),a0
    bsr.b cp_version
    cmpi.l #36<<16|5,d0
    blo.b .other
    cmpi.l #37<<16|11,d0
    bhi.b .other
    bsr.b cp_site_in
    bne.b .notfaulty
    moveq.l #3,d1
    lea.l cp_ciaaname(pc),a1
    bsr.b cp_node
    beq.b .ciab
    tst.b LN_PRI(a0)
    bmi.b .faulty
.ciab
    moveq.l #13,d1
    lea.l cp_ciabname(pc),a1
    bsr.b cp_node
    beq.b .notfaulty
    tst.b LN_PRI(a0)
    bmi.b .faulty
.notfaulty
    moveq.l #FX_NOTFAULTY,d0
    rts
.faulty
    moveq.l #FX_INSTALLED,d0
    rts
.other
    moveq.l #FX_OTHERROM,d0
    rts
.absent
    moveq.l #FX_ABSENT,d0
    rts
;a0 = an id string such as "cia 37.11 (18.4.91)"; d0 = its version<<16|revision, 0 when it has none.
cp_version:
    move.b (a0)+,d0
    beq.b .none
    subi.b #'0',d0
    cmpi.b #9,d0
    bhi.b cp_version
    subq.l #1,a0
    bsr.b .number
    cmpi.b #'.'-'0',d0
    bne.b .none
    swap d1
    move.l d1,-(sp)
    bsr.b .number
    add.l (sp)+,d1
    move.l d1,d0
    rts
.none
    moveq.l #0,d0
    rts
;a0 = digits; d1 = their value, a0 past the character after them, d0 = that character less '0'.
.number
    moveq.l #0,d1
.digit
    moveq.l #0,d0
    move.b (a0)+,d0
    subi.b #'0',d0
    cmpi.b #9,d0
    bhi.b .end
    mulu.w #10,d1
    add.w d0,d1
    bra.b .digit
.end
    rts
;a2 = cia.resource's tag; Z set when the faulty setup lies between the tag and its end.
cp_site_in:
    movea.l a2,a3
    movea.l 6(a2),a4
    suba.w #CP_SITELEN,a4
.scan
    cmpa.l a4,a3
    bhi.b .none
    cmpi.w #$137c,(a3)
    bne.b .next
    movea.l a3,a0
    lea.l cp_sig(pc),a1
    bsr rf_sig
    beq.b .done
.next
    addq.l #2,a3
    bra.b .scan
.none
    moveq.l #1,d0
.done
    rts
;a1 = a CIA resource's name, d1 = its chain's intNum; a0 and d0 = its server on that chain, found by is_Data, or 0 (Z set); a1 = the chain.
cp_node:
    move.l d1,-(sp)
    bsr rf_findres
    move.l (sp)+,d1
    tst.l d0
    beq.b .done
    mulu.w #12,d1
    movea.l IntVects(a6,d1.w),a1
    movea.l a1,a0
.walk
    movea.l (a0),a0
    tst.l (a0)
    beq.b .none
    cmp.l 14(a0),d0
    bne.b .walk
    move.l a0,d0
.done
    rts
.none
    moveq.l #0,d0
    rts
;Called at task level, so no dispatch is part way along either chain, and Disable holds off new ones; an event meanwhile stays latched in the CIA's ICR and INTREQ.
cp_install:
    jsr _LVODisable(a6)
    moveq.l #3,d1
    lea.l cp_ciaaname(pc),a1
    bsr.b cp_move
    moveq.l #13,d1
    lea.l cp_ciabname(pc),a1
    bsr.b cp_move
    jsr _LVOEnable(a6)
    moveq.l #FX_INSTALLED,d0
    rts
;a1 = a CIA resource's name, d1 = its chain's intNum: its server, if below 0, goes to CP_PRI, ahead of every other on the chain.
cp_move:
    bsr.b cp_node
    beq.b .done
    tst.b LN_PRI(a0)
    bpl.b .done
    movea.l a0,a2
    movea.l a1,a3
    movea.l a2,a1
    jsr _LVORemove(a6)
    move.b #CP_PRI,LN_PRI(a2)
    movea.l a3,a0
    movea.l a2,a1
    jsr _LVOEnqueue(a6)
.done
    rts
