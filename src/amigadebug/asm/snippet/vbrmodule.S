;A resident that moves the vector table into fast RAM at every boot, as setvbr does, loaded by `softkick loadmodule out/vbrmodule.o --memtype fast`.
;Priority 104, as BlizKick's MoveVBR: after expansion has added the boards' fast RAM, before potgo (100) and anything later that writes a vector through VBR.
;On 1.3 and 2.04 any ROM-Wack entry after it, the debugstrap bootblock's included, puts VBR back at 0; setvbr then finds this table and uses it again.
    include "stublayout.i"
start:
    dc.l BKMODULE_ID
    dc.w 0
romtag:
    dc.w $4afc
    dc.l 0
    dc.l endskip-romtag
    dc.b 1 ;RTF_COLDSTART
    dc.b 1
    dc.b 0
    dc.b 104
    dc.l name-romtag
    dc.l idstring-romtag
    dc.l init-romtag
endskip:
init:
    movem.l d2-d3/a2/a6,-(sp)
    movea.l $4.w,a6
    btst.b #0,AttnFlags+1(a6)
    beq.b .out
    bsr getvbr
    tst.l d0
    bne.b .out
    bsr vbralloc
    move.l a0,d0
    beq.b .out
    addi.l #VBR_TABLE,d0
    bsr vbrmove
.out
    movem.l (sp)+,d2-d3/a2/a6
    moveq.l #0,d0
    rts
name:
    dc.b "setvbr.resident",0
idstring:
    dc.b "setvbr.resident 1.0 (30.12.2026)",13,10,0
    even
    include "vbr.i"
