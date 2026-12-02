;writechunkypixels: graphics 40.24's WriteChunkyPixels returns a2 = a dead stack address and a6 = xstart<<16|ystart whenever GfxBase->ChunkyToPlanarPtr is set.
;Its C2P branch skips the a2 and a6 it saved and pops its xstart/ystart words into a6; the branch without a register keeps everything, and the ECS builds have only an rts there.
;Only the CD32's graphics sets the pointer itself; the A1200 and A4000 builds take one an expansion may install at any time, so the fix goes in whether it is set or not.
;The ROM calls WriteChunkyPixels nowhere, so a wrapper in the vector reaches every caller.
;An image fixed in place fails the gate's bytes and is left alone.
    ifnd _LVOWriteChunkyPixels
_LVOWriteChunkyPixels equ -1056
    endc
wcp_pass equ PASS_COLD
wcp_name:
    dc.b "graphics WriteChunkyPixels a2/a6",0
wcp_gfxname:
    dc.b "graphics.library",0
    even
;The routine's head, 54 bytes: the register test and branch, then the C2P branch to its rts.
wcp_sig:
    dc.w 0,$36,0,0
    dc.l $027f8107
wcp_gate:
    lea.l wcp_gfxname(pc),a1
    bsr rf_findlib
    beq.b .absent
    movea.l d0,a2
    move.l #(40<<16)|24,d0
    move.l d0,d1
    bsr rf_window
    bne.b .done
    movea.l a2,a0
    move.w #_LVOWriteChunkyPixels,d0
    bsr rf_target
    beq.b .notfaulty
    lea.l wcp_sig(pc),a1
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
wcp_install:
    lea.l wcp_gfxname(pc),a1
    bsr rf_findlib
    movea.l d0,a2
    move.w #_LVOWriteChunkyPixels,d0
    bsr rf_target
    movea.l a0,a3
    lea.l wcp_code(pc),a0
    moveq.l #wcp_codeend-wcp_code,d0
    bsr rf_copy
    beq.b .nomem
    move.l a3,WCP_ROM(a0)
    move.l a0,d0
    movea.l a2,a1
    movea.w #_LVOWriteChunkyPixels,a0
    jsr _LVOSetFunction(a6)
    moveq.l #FX_INSTALLED,d0
    rts
.nomem
    moveq.l #FX_NOMEM,d0
    rts
;What is copied: the ROM routine still gets every register as the caller left it, a6 = GfxBase included.
wcp_code:
    movem.l a2/a6,-(sp)
.call
    dc.w $4eb9
    dc.l 0
    movem.l (sp)+,a2/a6
    rts
WCP_ROM equ .call+2-wcp_code
wcp_codeend:
