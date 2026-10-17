;Prints where the vector table is: VBR, the memory it points into, whether it is setvbr's table, and which vectors differ from the table at 0.
;Those differences are where software that writes absolute vector addresses has landed; it also names a setvbr table left unused, the trace of a ROM-Wack entry on 1.3 and 2.04.
_LVOOpenLibrary equ -552
_LVOCloseLibrary equ -414
RETURN_FAIL equ 20
_LVOTypeOfMem equ -534
_LVOOutput equ -60
_LVOWrite equ -48
start:
    movea.l $4.w,a6
    movea.l a6,a4
    lea.l dosname(pc),a1
    moveq.l #0,d0
    jsr _LVOOpenLibrary(a6)
    tst.l d0
    beq .fail
    movea.l d0,a5
    movea.l d0,a6
    jsr _LVOOutput(a6)
    move.l d0,d7
    movea.l a4,a6
    btst.b #0,AttnFlags+1(a6)
    bne.b .vbr
    lea.l nonemsg(pc),a0
    bsr puts
    bra .done
.vbr
    bsr getvbr
    move.l d0,d6
    bsr vbrfind
    move.l a0,d5
    beq.b .noblock
    addi.l #VBR_TABLE,d5
.noblock
    lea.l vbrmsg(pc),a0
    bsr puts
    move.l d6,d0
    bsr hex8
    tst.l d6
    bne.b .moved
    lea.l zeromsg(pc),a0
    bsr puts
    bra .orphan
.moved
    lea.l inmsg(pc),a0
    cmp.l d5,d6
    bne.b .where
    lea.l oursmsg(pc),a0
.where
    bsr puts
    lea.l slowmsg(pc),a0
    cmpi.l #VBR_SLOW,d6
    blo.b .typed
    cmpi.l #VBR_SLOWEND,d6
    blo.b .said
.typed
    movea.l d6,a1
    movea.l a4,a6
    jsr _LVOTypeOfMem(a6)
    lea.l chipmsg(pc),a0
    btst.l #1,d0 ;MEMF_CHIP
    bne.b .said
    lea.l fastmsg(pc),a0
    btst.l #2,d0 ;MEMF_FAST
    bne.b .said
    lea.l unlistedmsg(pc),a0
.said
    bsr puts
    movea.l d6,a2
    suba.l a3,a3
    moveq.l #0,d4
    moveq.l #0,d3
.vector
    cmpm.l (a2)+,(a3)+
    beq.b .same
    tst.l d4
    bne.b .number
    lea.l diffmsg(pc),a0
    bsr puts
    moveq.l #1,d4
.number
    lea.l spacemsg(pc),a0
    bsr puts
    move.l d3,d0
    bsr dec
.same
    addq.w #1,d3
    cmpi.w #256,d3
    blo.b .vector
    lea.l samemsg(pc),a0
    tst.l d4
    beq.b .ended
    lea.l lfmsg(pc),a0
.ended
    bsr puts
.orphan
    tst.l d5
    beq.b .done
    cmp.l d5,d6
    beq.b .done
    lea.l orphanmsg(pc),a0
    bsr puts
    move.l d5,d0
    bsr hex8
    lea.l unusedmsg(pc),a0
    bsr puts
.done
    movea.l a5,a1
    movea.l a4,a6
    jsr _LVOCloseLibrary(a6)
    moveq.l #0,d0
    rts
.fail
    moveq.l #RETURN_FAIL,d0
    rts
;a0 = a string ended by NUL, written to the output. Every register but a0 is kept.
puts:
    movem.l d0-d3/a1/a6,-(sp)
    move.l a0,d2
.len
    tst.b (a0)+
    bne.b .len
    move.l a0,d3
    sub.l d2,d3
    subq.l #1,d3
    move.l d7,d1
    movea.l a5,a6
    jsr _LVOWrite(a6)
    movem.l (sp)+,d0-d3/a1/a6
    rts
;d0 written as eight hex digits
hex8:
    lea.l numbuf(pc),a0
    moveq.l #7,d1
.digit
    rol.l #4,d0
    move.b d0,d2
    andi.b #$f,d2
    addi.b #'0',d2
    cmpi.b #'9',d2
    bls.b .put
    addq.b #7,d2
.put
    move.b d2,(a0)+
    dbra d1,.digit
    clr.b (a0)
    lea.l numbuf(pc),a0
    bra.b puts
;d0 (below 1000) written in decimal
dec:
    lea.l numbuf+4(pc),a0
    clr.b (a0)
.digit
    divu.w #10,d0
    swap d0
    addi.b #'0',d0
    move.b d0,-(a0)
    clr.w d0
    swap d0
    tst.w d0
    bne.b .digit
    bra.b puts
dosname:
    dc.b "dos.library",0
vbrmsg:
    dc.b "VBR: ",0
nonemsg:
    dc.b "VBR: none, a 68000 takes its vectors at 0",10,0
zeromsg:
    dc.b 10,"  the table at 0, in chip RAM",10,0
oursmsg:
    dc.b 10,"  is setvbr's table, in ",0
inmsg:
    dc.b 10,"  is not setvbr's table, in ",0
chipmsg:
    dc.b "chip RAM",10,0
fastmsg:
    dc.b "fast RAM",10,0
slowmsg:
    dc.b "slow RAM, on the chip bus",10,0
unlistedmsg:
    dc.b "memory exec does not list",10,0
diffmsg:
    dc.b "  differs from the table at 0 in vectors",0
spacemsg:
    dc.b " ",0
lfmsg:
    dc.b 10,0
samemsg:
    dc.b "  matches the table at 0",10,0
orphanmsg:
    dc.b "setvbr's table at ",0
unusedmsg:
    dc.b " is not in use",10,0
numbuf:
    dc.b "00000000",0
    even
    include "vbr.i"
