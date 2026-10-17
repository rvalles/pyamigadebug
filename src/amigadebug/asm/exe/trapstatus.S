    include "stublayout.i"
;Prints each fault vector settrap manages, what it currently holds, and whether that is one of settrap's stubs, SAD's crash entry, or the kickstart's own default.
;Classification order matches nmistatus.S and matters: TRAP_MAGIC first, then the kickstart-region test, never an address range. AllocMem hands out 32-bit fast RAM and a soft-kicked kickstart runs from RAM, so where a handler sits says nothing about who owns it.
;"default (in kickstart)" is deliberately vaguer than the host's traps subcommand, which distinguishes exec's generic ladder from a vector in use. The region test cannot: Supervisor() and the debugger's own trace vector live in the kickstart too.
_LVOOpenLibrary equ -552
_LVOCloseLibrary equ -414
RETURN_FAIL equ 20
_LVOOutput equ -60
_LVOWrite equ -48
LN_NAME equ 10
start:
    movea.l $4,a6
    bsr getvbr
    lea.l vbrbase(pc),a0
    move.l d0,(a0)
    move.l LN_NAME(a6),d6 ;exec's own name string is inside the running kickstart, wherever that was mapped
    andi.l #KICKMASK,d6
    lea.l dosname(pc),a1
    moveq.l #0,d0
    jsr _LVOOpenLibrary(a6)
    tst.l d0
    beq .fail
    movea.l d0,a5
    movea.l a5,a6
    jsr _LVOOutput(a6)
    move.l d0,d7
    move.l vbrbase(pc),d0
    beq.b .table
    lea.l vbrmsg(pc),a2
    move.l #vbrmsglen,d3
    bsr writestr
    move.l vbrbase(pc),d0
    bsr printlong
    lea.l newline(pc),a2
    move.l #1,d3
    bsr writestr
.table
    lea.l vectors(pc),a4
    moveq.l #VECCOUNT-1,d5
.loop
    ;The vector number is re-read from the table rather than kept in a register: d3 is Write()'s length argument, which printloop overwrites, and every other register here is already spoken for.
    move.l (a4)+,d0
    bsr printbyte
    move.l -4(a4),d0
    lsl.l #2,d0
    movea.l d0,a3
    adda.l vbrbase(pc),a3
    move.l (a3),d4
    move.l d4,d0
    bsr printlong
    tst.l d4
    beq.b .unset
    btst #0,d4
    bne.b .region ;odd: not a stub of ours, and not safe to dereference either
    movea.l d4,a1
    cmp.l #TRAP_MAGIC,TRAP_OFF_MAGIC(a1)
    beq.b .ours
    cmp.l #AROS_MAGIC,AROS_OFF_MAGIC(a1)
    beq.b .aros
    cmp.l #$2f3c5341,(a1)
    bne.b .region
    cmp.w #$4421,4(a1)
    beq.b .sad
.region
    move.l d4,d0
    andi.l #KICKMASK,d0
    cmp.l d6,d0
    bne.b .other
    lea.l defmsg(pc),a2
    move.l #defmsglen,d3
    bsr writestr
    bra.b .next
.aros
    lea.l arosmsg(pc),a2 ;the arossad stub borrows vector 47 only while a call is in flight, so seeing it here is normal mid-call and stale otherwise
    move.l #arosmsglen,d3
    bsr writestr
    bra.b .next
.unset
    lea.l unsetmsg(pc),a2
    move.l #unsetmsglen,d3
    bsr writestr
    bra.b .next
.sad
    lea.l sadmsg(pc),a2
    move.l #sadmsglen,d3
    bsr writestr
    bra.b .next
.other
    lea.l othermsg(pc),a2
    move.l #othermsglen,d3
    bsr writestr
    bra.b .next
.ours
    lea.l oursmsg(pc),a2
    move.l #oursmsglen,d3
    bsr writestr
    movea.l d4,a1
    move.l TRAP_OFF_ORIG(a1),d0
    bsr printlong
    lea.l newline(pc),a2
    move.l #1,d3
    bsr writestr
.next
    dbra d5,.loop
    movea.l $4,a6
    movea.l a5,a1
    jsr _LVOCloseLibrary(a6)
    moveq.l #0,d0
    rts
.fail
    moveq.l #RETURN_FAIL,d0
    rts
writestr:
    move.l d7,d1
    move.l a2,d2
    movea.l a5,a6
    jsr _LVOWrite(a6)
    rts
;d0 low byte, prints 2 hex digits and a space
printbyte:
    lea.l hexbuf(pc),a1
    ;bits 0-7 up to 24-31, since the loop below prints from the top and a 68000 rol takes at most 8.
    ror.l #8,d0
    moveq.l #1,d2
    bra.b printloop
;d0 value, prints 8 hex digits and a space
printlong:
    lea.l hexbuf(pc),a1
    moveq.l #7,d2
printloop:
    rol.l #4,d0
    move.b d0,d1
    andi.b #$F,d1
    addi.b #48,d1
    cmpi.b #57,d1
    bls.b .belowa
    addi.b #7,d1
.belowa
    move.b d1,(a1)+
    dbra d2,printloop
    move.b #32,(a1)+
    lea.l hexbuf(pc),a2
    move.l a1,d3
    sub.l a2,d3
    bra writestr
dosname:
    dc.b "dos.library",0
    even
vbrmsg:
    dc.b "VBR: "
vbrmsglen equ *-vbrmsg
defmsg:
    dc.b "default (in kickstart)",10
defmsglen equ *-defmsg
unsetmsg:
    dc.b "unset",10
unsetmsglen equ *-unsetmsg
sadmsg:
    dc.b "SAD's crash entry in ROM",10
sadmsglen equ *-sadmsg
arosmsg:
    dc.b "arossad stub",10
arosmsglen equ *-arosmsg
othermsg:
    dc.b "something else",10
othermsglen equ *-othermsg
oursmsg:
    dc.b "settrap stub, was "
oursmsglen equ *-oursmsg
newline:
    dc.b 10
    even
vectors:
    dc.l 2,3,4,5,6,7,10,11,14,15,24
VECCOUNT equ 11
hexbuf:
    ds.b 10
vbrbase:
    dc.l 0
    include "getvbr.i"
