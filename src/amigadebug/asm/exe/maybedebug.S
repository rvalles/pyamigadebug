;Calls execlib->Debug() only if the longword at address 0 reads $FFFFFFFF.
;Meant for early in s:startup-sequence, so the debugger can decide from the bootblock whether this boot stops in a Process context.
;Address 0 is the reset initial-SSP slot, only fetched under the ROM overlay, so it is free once the OS is up.
;MEASURED: a value here does NOT survive a reset, as exec zeroes this cell early in ColdStart, so arming only works from the bootblock onwards.
;ONE-SHOT: the arming is consumed before Debug() is called, not after, so a re-arm from inside the session survives the resume.
;RETURNS 0 when it did nothing, so an ordinary boot is never disturbed.
;The debug path gives back whatever Debug() left in d0, so startup-sequence can branch on what the session decided.
;BEFORE STOPPING IT FLUSHES THE FILESYSTEM. Debug() stops the machine for good, so nothing runs afterwards to do it, and a file written moments earlier is left half on the platter.
;ACTION_FLUSH is the only route: no dos.library veneer exists in any version, and the packet's reply is the handler saying it has finished.
;A SYS: that validates holds a flush until it is done, minutes on a large partition, and can have nothing waiting to be written: ACTION_DISK_INFO asks first, and such a SYS: is left unflushed.
;Best-effort throughout. Anything that fails falls through to Debug() rather than disturbing a boot, and the result in dp_Res1 is not read.
;VBR is held across Debug() as vbrhold.i describes, its snapshot in a BSS hunk rather than on a boot shell's stack.
_LVODebug equ -114
_LVODeviceProc equ -174
_LVOFindTask equ -294
_LVOPutMsg equ -366
_LVOGetMsg equ -372
_LVOWaitPort equ -384
_LVOCloseLibrary equ -414
_LVOOpenLibrary equ -552
INTENAR equ $dff01c
INTENA equ $dff09a
INTF_SETCLR equ $8000
INTF_RBF equ $0800
STRAPCELL equ 0
STRAPARM equ -1
ln_Name equ 10
pr_MsgPort equ 92
dp_Link equ 0
dp_Port equ 4
dp_Type equ 8
dp_Arg1 equ 20
ACTION_FLUSH equ 27
ACTION_DISK_INFO equ 25
id_DiskState equ 8
ID_VALIDATING equ 81
MSGSIZE equ 20 ;the exec Message the packet is delivered as, with the DosPacket following it
PKTSIZE equ 68 ;that Message plus the 48-byte DosPacket
FRAMESIZE equ PKTSIZE+40 ;and an InfoData, 36 bytes at a longword boundary somewhere in the 40 after it
start:
    cmpi.l #STRAPARM,STRAPCELL
    bne.b .notarmed
    clr.l STRAPCELL
;On the stack, so there is no AllocMem to fail and nothing to give back on any exit path.
    lea.l -FRAMESIZE(sp),sp
    movea.l sp,a2
    movea.l a2,a1
    moveq.l #FRAMESIZE/4-1,d0
.clearpkt
    clr.l (a1)+ ;the handler reads fields we never set, and stack is not zeroed
    dbra d0,.clearpkt
    movea.l $4,a6
    lea.l dosname(pc),a1
    moveq.l #0,d0
    jsr _LVOOpenLibrary(a6)
    tst.l d0
    beq.b .noflush
    movea.l d0,a3
    movea.l a3,a6
    lea.l sysname(pc),a0
    move.l a0,d1
    jsr _LVODeviceProc(a6)
    tst.l d0
    beq.b .closedos
    move.l d0,d2
    movea.l $4,a6
    suba.l a1,a1
    jsr _LVOFindTask(a6) ;a packet is replied to the sender's own port, and a Process already has one
    movea.l d0,a4
    lea.l pr_MsgPort(a4),a4
    lea.l PKTSIZE+3(a2),a0
    move.l a0,d3
    lsr.l #2,d3 ;the InfoData's BPTR, its address rounded up to a longword
    move.l d3,MSGSIZE+dp_Arg1(a2)
    moveq.l #ACTION_DISK_INFO,d1
    bsr.b sendpacket
    lsl.l #2,d3
    movea.l d3,a0
    moveq.l #ID_VALIDATING,d0
    cmp.l id_DiskState(a0),d0
    beq.b .closedos
    clr.l MSGSIZE+dp_Arg1(a2)
    moveq.l #ACTION_FLUSH,d1
    bsr.b sendpacket
.closedos
    movea.l $4,a6
    movea.l a3,a1
    jsr _LVOCloseLibrary(a6)
.noflush
    lea.l FRAMESIZE(sp),sp
    movea.l $4,a6
    move.l d0,-(sp)
    lea.l vbrsnap,a0
    bsr vbrhold
    move.l (sp),d1
    move.l d0,(sp)
;Debug() gets the d0 it had before the hold, as the result a session leaves untouched.
    move.l d1,d0
    move.w INTENAR,-(sp) ;receive interrupt off for the stop, back on only if it was: AROS's SAD polls the port from this task, and setrbf's handler would take its bytes
    move.w #INTF_RBF,INTENA
    jsr _LVODebug(a6)
    move.w (sp)+,d1
    andi.w #INTF_RBF,d1
    beq.b .rbfoff
    move.w #INTF_SETCLR|INTF_RBF,INTENA
.rbfoff
    move.l (sp)+,d1
    move.l d0,-(sp)
    move.l d1,d0
    movea.l $4.w,a6
    lea.l vbrsnap,a0
    bsr vbrrestore
    move.l (sp)+,d0
    rts
.notarmed
    moveq.l #0,d0
    rts
sendpacket:
;d1 the action, a2 the zeroed message and packet, d2 the handler's port, a4 ours. A reply leaves the handler's port in dp_Port, so it is set again each time.
    lea.l MSGSIZE(a2),a1
    move.l a1,ln_Name(a2) ;how a handler finds the packet from the message it was sent
    move.l a2,dp_Link(a1)
    move.l a4,dp_Port(a1)
    move.l d1,dp_Type(a1)
    movea.l d2,a0
    movea.l a2,a1
    jsr _LVOPutMsg(a6)
.waitreply
    movea.l a4,a0
    jsr _LVOWaitPort(a6)
    movea.l a4,a0
    jsr _LVOGetMsg(a6)
    tst.l d0
    beq.b .waitreply ;woken with nothing queued
    cmpa.l d0,a2
    bne.b .waitreply ;somebody else's message on our own port would be a bug elsewhere, but taking it as our reply would be worse
    rts
dosname:
    dc.b "dos.library",0
sysname:
    dc.b "SYS:",0
    even
    include "vbrhold.i"
    section snap,bss
vbrsnap:
    ds.b VBRHOLDSIZE
