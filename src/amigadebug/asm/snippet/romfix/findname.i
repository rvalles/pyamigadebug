;findname: exec 33 and 34's FindName compares the wanted name with each node's ln_Name without testing it for NULL, so a node with no name is compared with the string at address 0.
;Such a node matches whenever that string equals the name: an empty name while address 0 holds 0, or any name a write through a NULL pointer left there. exec 36.142 (2.0) and later pass it over.
;The fix is FindName with that test, copied out and set in exec's vector, which FindPort, FindTask and FindSemaphore call through.
;OpenLibrary, OpenDevice and OpenResource reach the ROM's body by a bsr and keep the fault, as does FindTask's own compare of ThisTask's name, which no ROM tests, 3.2.2's included.
fnm_pass equ PASS_COLD
fnm_name:
    dc.b "exec FindName over a node with no name",0
    even
;FindName whole, 40 bytes: the same in every 1.2 and 1.3 image.
fnm_sig:
    dc.w 0,$28,0,0
    dc.l $38104689
fnm_gate:
    movea.l a6,a0
    move.l #33<<16,d0
    move.l #(34<<16)|$ffff,d1
    bsr rf_window
    bne.b .done
    movea.l a6,a0
    move.w #_LVOFindName,d0
    bsr rf_target
    beq.b .notfaulty
    lea.l fnm_sig(pc),a1
    bsr rf_sig
    bne.b .notfaulty
    moveq.l #FX_INSTALLED,d0
.done
    rts
.notfaulty
    moveq.l #FX_NOTFAULTY,d0
    rts
fnm_install:
    lea.l fnm_code(pc),a0
    moveq.l #fnm_codeend-fnm_code,d0
    bsr rf_copy
    beq.b .nomem
    movea.l a0,a3
    movea.l a6,a0
    move.w #_LVOFindName,d0
    bsr rf_target
    movea.l a0,a1
    movea.l a3,a0
    lea.l fnm_fill(pc),a2
    bsr rf_fill
    move.l a3,d0
    movea.l a6,a1
    movea.w #_LVOFindName,a0
    jsr _LVOSetFunction(a6)
    moveq.l #FX_INSTALLED,d0
    rts
.nomem
    moveq.l #FX_NOMEM,d0
    rts
;What is copied: the ROM's FindName, put in by fnm_fill, but for the test that passes over a node with no name and the branches it moves; d0 and N/Z the node or 0, d1 and a1 the name, a2 kept, as the ROM's leaves them.
fnm_code:
    dcb.b 8,0
    beq.b .out
.next
    dcb.b 4,0
    beq.b .out
    tst.l LN_NAME(a2)
    beq.b .next
    dcb.b 8,0
    bne.b .next
    dcb.b 8,0
.out
    dcb.b 6,0
fnm_codeend:
;What fnm_fill takes from the ROM, in order: the entry to the first node, the step to the next, the names and a character compared, and from the name's end to the rts.
fnm_fill:
    dc.w 0,0,8,10,10,4,22,16,8,32,26,14,0,0,0
