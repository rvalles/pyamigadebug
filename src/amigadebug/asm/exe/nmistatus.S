    include "stublayout.i"
;Prints the level-7 (NMI) vector, and if it is one of our stubs, its saved original vector, counters and the call stack allocated beside it, all in hex.
;Recognition is by each stub's own magic, so no AROS detection is needed here: the magic says which stub it is.
_LVOOpenLibrary equ -552
_LVOCloseLibrary equ -414
RETURN_FAIL equ 20
_LVOOutput equ -60
_LVOWrite equ -48
;Stub layout, built by setnmi.S and bootblock_optdebug.S -- keep in step with theirs.
LN_NAME equ 10
start:
    movea.l $4,a6
    bsr getvbr
    movea.l d0,a4
    move.l #KICKMASK,d4
    move.l LN_NAME(a6),d5 ;exec's own name string is inside the running kickstart, wherever that was mapped
    and.l d4,d5
    lea.l dosname(pc),a1
    moveq.l #0,d0
    jsr _LVOOpenLibrary(a6)
    tst.l d0
    beq .fail
    movea.l d0,a5 ;dos.library base
    movea.l a5,a6
    jsr _LVOOutput(a6)
    move.l d0,d7 ;filehandle, kept across calls
    move.l a4,d0
    beq.b .vector
    lea.l vbrmsg(pc),a2
    move.l #vbrmsglen,d3
    bsr writestr
    move.l a4,d0
    bsr printhex
.vector
    move.l $7c(a4),d6 ;current vector value
    lea.l vecmsg(pc),a2
    move.l #vecmsglen,d3
    bsr writestr
    move.l d6,d0
    bsr printhex
    move.l d6,d0
    beq .notset
    btst #0,d6
    bne .notset ;odd vector: not ours, and not safe to dereference either
    movea.l d6,a1 ;SAD's own NMI entry lives in the kickstart, so test for it before the kickstart check
    cmp.l #$2f3c5341,(a1)
    bne.b .notsad
    cmp.w #$44bf,4(a1)
    bne.b .notsad
    lea.l sadmsg(pc),a2
    move.l #sadmsglen,d3
    bsr writestr
    bra .done
.notsad
    cmp.l #AROS_MAGIC,AROS_OFF_MAGIC(a1)
    bne.b .notaros
    movea.l a1,a3
    lea.l arosmsg(pc),a2
    move.l #arosmsglen,d3
    bsr writestr
    lea.l origmsg(pc),a2
    move.l #origmsglen,d3
    bsr writestr
    move.l AROS_OFF_ORIGNMI(a3),d0
    bsr printhex
    lea.l entriesmsg(pc),a2
    move.l #entriesmsglen,d3
    bsr writestr
    move.l AROS_OFF_COUNT(a3),d0
    bsr printhex
    lea.l countmsg(pc),a2
    move.l #countmsglen,d3
    bsr writestr
    move.l AROS_OFF_BOUNCE(a3),d0 ;the arossad stub counts entries and bounces separately, unlike the setnmi one
    bsr printhex
    movea.l $4.w,a0
    btst.b #1,AttnFlags+1(a0) ;its probe runs on a 68020 or later only
    beq.b .arosnogone
    lea.l gonemsg(pc),a2
    move.l #gonemsglen,d3
    bsr writestr
    move.l AROS_OFF_GONE(a3),d0
    bsr printhex
.arosnogone
    lea.l stackmsg(pc),a2
    move.l #stackmsglen,d3
    bsr writestr
    move.l AROS_OFF_STACK(a3),d0
    bsr printhex
    lea.l stacksizemsg(pc),a2
    move.l #stacksizemsglen,d3
    bsr writestr
    move.l AROS_OFF_STACKSIZE(a3),d0
    bsr printhex
    bra .done
.notaros
    cmp.l #NMI_MAGIC,NMI_OFF_MAGIC(a1) ;identify the stub by its own bytes, since it can be allocated anywhere including 32-bit fast RAM
    bne .notstub
    movea.l a1,a3 ;stub address, kept here since a1 is scratch across writestr's Write() call
    lea.l setmsg(pc),a2
    move.l #setmsglen,d3
    bsr writestr
    lea.l targetmsg(pc),a2
    move.l #targetmsglen,d3
    bsr writestr
;The stub's jmp passes the probe on a 68020 or later and the VBR restorer where there is one; the debugger's entry is at the end of that chain.
    move.l NMI_OFF_ENTRY(a3),d0
    lea.l NMI_OFF_PROBE(a3),a0
    cmpa.l d0,a0
    bne.b .noprobe
    move.l NMI_OFF_NEXT(a3),d0
.noprobe
    lea.l NMI_OFF_ARM(a3),a0
    cmpa.l d0,a0
    bne.b .direct
    move.l NMI_OFF_REALENTRY(a3),d0
.direct
    bsr printhex
    lea.l origmsg(pc),a2
    move.l #origmsglen,d3
    bsr writestr
    move.l NMI_OFF_ORIG(a3),d0
    bsr printhex
    lea.l countmsg(pc),a2
    move.l #countmsglen,d3
    bsr writestr
    move.l NMI_OFF_COUNT(a3),d0
    bsr printhex
    lea.l NMI_OFF_PROBE(a3),a0
    cmpa.l NMI_OFF_ENTRY(a3),a0
    bne.b .nogone
    lea.l gonemsg(pc),a2
    move.l #gonemsglen,d3
    bsr writestr
    move.l NMI_OFF_GONE(a3),d0
    bsr printhex
.nogone
    lea.l stackmsg(pc),a2
    move.l #stackmsglen,d3
    bsr writestr
    move.l NMI_OFF_STACK(a3),d0
    bsr printhex
    lea.l stacksizemsg(pc),a2
    move.l #stacksizemsglen,d3
    bsr writestr
    move.l NMI_OFF_STACKSIZE(a3),d0
    bsr printhex
    bra .done
.notstub
    move.l d6,d0
    and.l d4,d0
    cmp.l d5,d0
    bne .notset
    lea.l rommsg(pc),a2
    move.l #rommsglen,d3
    cmpi.w #$4e73,(a1)
    bne.b .handler
    lea.l rtemsg(pc),a2
    move.l #rtemsglen,d3
.handler
    bsr writestr
    bra .done
.notset
    lea.l notsetmsg(pc),a2
    move.l #notsetmsglen,d3
    bsr writestr
.done
    movea.l $7c.w,a3
    cmpa.l d6,a3
    beq.b .close
    lea.l zeromsg(pc),a2
    move.l #zeromsglen,d3
    bsr writestr
    move.l a3,d0
    bsr printhex
.close
    movea.l a5,a1
    movea.l $4,a6
    jsr _LVOCloseLibrary(a6)
    moveq.l #0,d0
    rts
.fail
    moveq.l #RETURN_FAIL,d0
    rts
;a2 buffer, d3 length
writestr:
    move.l d7,d1
    move.l a2,d2
    movea.l a5,a6
    jsr _LVOWrite(a6)
    rts
;d0 value, prints 8 hex digits + newline
printhex:
    lea.l hexbuf(pc),a1
    moveq.l #7,d2
.loop
    rol.l #4,d0
    move.b d0,d1
    andi.b #$F,d1
    addi.b #48,d1
    cmpi.b #57,d1
    bls.b .belowa
    addi.b #7,d1
.belowa
    move.b d1,(a1)+
    dbra d2,.loop
    lea.l hexbuf(pc),a2
    move.l #9,d3
    bra writestr
dosname:
    dc.b "dos.library",0
    even
vbrmsg:
    dc.b "VBR: "
vbrmsglen equ *-vbrmsg
vecmsg:
    dc.b "NMI vector: "
vecmsglen equ *-vecmsg
zeromsg:
    dc.b "  table at 0: "
zeromsglen equ *-zeromsg
setmsg:
    dc.b "  is a setnmi stub",10
setmsglen equ *-setmsg
sadmsg:
    dc.b "  is SAD's own NMI entry in ROM",10
sadmsglen equ *-sadmsg
arosmsg:
    dc.b "  is the arossad stub",10
arosmsglen equ *-arosmsg
entriesmsg:
    dc.b "  entries:     "
entriesmsglen equ *-entriesmsg
notsetmsg:
    dc.b "  is not a setnmi or arossad stub",10
notsetmsglen equ *-notsetmsg
rommsg:
    dc.b "  points into the running kickstart (default handler)",10
rommsglen equ *-rommsg
rtemsg:
    dc.b "  is a bare RTE in the running kickstart, so NMI does nothing",10
    dc.b "  (3.x's default, or SetPatch's NMI patch on 2.0x)",10
rtemsglen equ *-rtemsg
targetmsg:
    dc.b "  stub target: "
targetmsglen equ *-targetmsg
origmsg:
    dc.b "  saved orig:  "
origmsglen equ *-origmsg
countmsg:
    dc.b "  bounces:     "
countmsglen equ *-countmsg
gonemsg:
    dc.b "  dropped:     "
gonemsglen equ *-gonemsg
stackmsg:
    dc.b "  call stack:  "
stackmsglen equ *-stackmsg
stacksizemsg:
    dc.b "  stack size:  "
stacksizemsglen equ *-stacksizemsg
    even
hexbuf:
    ds.b 8
    dc.b 10
    even
    include "getvbr.i"
