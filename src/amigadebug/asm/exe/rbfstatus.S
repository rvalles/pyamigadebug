;Reports who owns Paula's serial port, as misc.resource records it: the raw MR_SERIALPORT slot and, when it is claimed, the owner's name.
;The Amiga-side counterpart of `amigadebug serial status`, in the manner of nmistatus, for when there is no debugger session to ask from.
;A refused AllocMiscResource hands back a pointer to the owner's name, and that same pointer is what sits in the slot, so printing it is how a refusal explains itself.
;THE SLOT OFFSET COMES FROM A ROM DISASSEMBLY, NOT AN INCLUDE FILE, which is why the raw pointer is printed beside the name rather than only the name: a wrong offset has to look wrong here.
;Corroborated on 37.132 by the resource's own node: lib_NegSize 12 is exactly two 6-byte LVOs, and lib_PosSize 50 leaves 16 bytes past the 34-byte library header, which is the four longword slots.
_LVOWrite equ -48
_LVOOutput equ -60
_LVOCloseLibrary equ -414
_LVOOpenResource equ -498
_LVOOpenLibrary equ -552
MISCSLOTS equ $22 ;four longword owner-name pointers, MR_SERIALPORT first
AROSMISCSLOTS equ $3C ;AROS's MiscBase is a Node and a SignalSemaphore before them (rom/misc/misc_intern.h)
AROSEXEC equ 50 ;no Commodore exec reaches it, and on a 68k nothing else does either
LIB_VERSION equ 20
NAMEMAX equ 64 ;the scan is bounded because the pointer comes from an offset we did not get from an include file
start:
    movea.l $4,a6
    lea.l dosname(pc),a1
    moveq.l #0,d0
    jsr _LVOOpenLibrary(a6)
    tst.l d0
    beq .nodos
    movea.l d0,a5
    movea.l a5,a6
    jsr _LVOOutput(a6)
    move.l d0,d7 ;filehandle, kept across calls
    movea.l $4,a6
    lea.l miscname(pc),a1
    jsr _LVOOpenResource(a6)
    tst.l d0
    beq .nores
    movea.l d0,a3
    moveq.l #MISCSLOTS,d0
    cmpi.w #AROSEXEC,LIB_VERSION(a6)
    blo.b .slots
    moveq.l #AROSMISCSLOTS,d0
.slots
    move.l (a3,d0.w),d6
    lea.l portmsg(pc),a2
    move.l #portmsglen,d3
    bsr writestr
    move.l d6,d0
    bsr printhex
    tst.l d6
    beq.b .free
    lea.l ownmsg(pc),a2
    move.l #ownmsglen,d3
    bsr writestr
    movea.l d6,a0
    moveq.l #0,d3
.namelen
    tst.b (a0)+
    beq.b .namedone
    addq.l #1,d3
    cmpi.l #NAMEMAX,d3
    blt.b .namelen
.namedone
    movea.l d6,a2
    bsr writestr
    lea.l nlmsg(pc),a2
    moveq.l #1,d3
    bsr writestr
    bra.b .done
.free
    lea.l freemsg(pc),a2
    move.l #freemsglen,d3
    bsr writestr
.done
    movea.l $4,a6
    movea.l a5,a1
    jsr _LVOCloseLibrary(a6)
    moveq.l #0,d0
    rts
.nores
    lea.l noresmsg(pc),a2
    move.l #noresmsglen,d3
    bsr writestr
    movea.l $4,a6
    movea.l a5,a1
    jsr _LVOCloseLibrary(a6)
    moveq.l #20,d0
    rts
.nodos
    moveq.l #20,d0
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
    move.b #10,(a1)
    lea.l hexbuf(pc),a2
    move.l #9,d3
    bra writestr
dosname:
    dc.b "dos.library",0
miscname:
    dc.b "misc.resource",0
    even
portmsg:
    dc.b "MR_SERIALPORT: "
portmsglen equ *-portmsg
ownmsg:
    dc.b "  owner: "
ownmsglen equ *-ownmsg
freemsg:
    dc.b "  free",10
freemsglen equ *-freemsg
noresmsg:
    dc.b "misc.resource not available",10
noresmsglen equ *-noresmsg
nlmsg:
    dc.b 10
    even
hexbuf:
    dcb.b 9,0
