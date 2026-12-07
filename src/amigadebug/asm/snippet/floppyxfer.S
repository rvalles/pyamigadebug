FX_NOP equ $00
FX_EXIT equ $ff
FX_SETBUFFER equ $01
FX_SETLENGTH equ $02
FX_SETIOREQ equ $03
FX_SETTRACK equ $04
FX_SETUSR equ $05
FX_SETFLAGS equ $06
FX_SETUNIT equ $07
FX_PROTOCOL equ $0f
FX_ALLOCBUF equ $10
FX_FREEBUF equ $11
FX_OPENDEV equ $12
FX_CLOSEDEV equ $13
FX_STEPIN equ $14
FX_STEPOUT equ $15
FX_CLEARCHANGE equ $16
FX_GETDEV equ $17
FX_SETDEV equ $18
FX_SENDBUFFER equ $20
FX_RECVBUFFER equ $21
FX_CALLUSR equ $25
FX_TRACKREAD equ $30
FX_TRACKFORMAT equ $31
FX_TRACKSEEK equ $32
FX_RAWREAD equ $33
FX_RAWWRITE equ $34
FX_MOTOROFF equ $40
FX_DOSPACKET equ $50
FX_DELAY equ $51
CMD_READ equ 2
CMD_CLEAR equ 5
TD_SEEK equ 10
TD_MOTOR equ 9
TD_FORMAT equ 11
TD_RAWREAD equ 16
TD_RAWWRITE equ 17
_LVOAllocMem equ -198
_LVOFreeMem equ -210
_LVOAllocSignal equ -330
_LVOFreeSignal equ -336
_LVOPutMsg equ -366
_LVOGetMsg equ -372
_LVOWaitPort equ -384
_LVOOpenDevice equ -444
_LVOCloseDevice equ -450
;Hand-built rather than CreateMsgPort, which is V36 and up. A DoIO reply port is private, so it is never AddPort()ed.
ThisTask equ 276
ln_Type equ 8
mp_SigBit equ 15
mp_SigTask equ 16
mp_MsgList equ 20
mp_sizeof equ 34
mn_ReplyPort equ 14
mn_Length equ 18
lh_Tail equ 4
lh_TailPred equ 8
lh_Type equ 12
NT_MSGPORT equ 4
NT_MESSAGE equ 5
MEMF_PUBLIC equ 1
MEMF_CHIP equ 2
MEMF_CLEAR equ $10000
IOSTD_SIZE equ $30
;A StandardPacket: the exec Message first, the DosPacket at 20, and ln_Name pointing at the packet, which
;is how a handler finds it.
_LVODeviceProc equ -174
_LVODelay equ -198
ln_Name equ 10
SP_SIZE equ 68
SP_PKT equ 20
dp_Link equ 0
dp_Port equ 4
dp_Type equ 8
dp_Res1 equ 12
dp_Arg1 equ 20
;Which stage of the open failed. Bit 16 keeps a device error clear of these.
FXOPEN_NOPORT equ 1
FXOPEN_NOSIGNAL equ 2
FXOPEN_NOIOREQ equ 3
FXOPEN_DEVERR equ $10000
;What FX_DOSPACKET answers when it is handed a zero dosbase: "NDOS" as a longword, chosen to be obvious in a
;log rather than to be a plausible dp_Res1.
FXDOS_NOBASE equ $4e444f53
io_Device equ $14
io_Command equ $1c
io_Flags equ $1e
io_Error equ $1f
io_Length equ $24
io_Data equ $28
io_Offset equ $2c
_LVODoIO equ -456
_LVOWaitIO equ -474
;The device's own entry, LIBDEF DEV_BEGINIO in exec/io.i, called with a6 = the base at io_Device(a1).
DEV_BEGINIO equ -30
TRACKSIZE equ 5632
;Moves only when a released protocol changes: amigaXfer 1.0.0 to 1.1.2 have no FX_PROTOCOL and answer it '!', $21, and 1 is the first change since.
FXPROTOCOL equ 1
;A wait for the host inside a command is not for good: it counts flips of bit 7 of the beam's line count, two a frame, as memrecv does. GAP is what a byte of a parameter or of a track gets; QUIET is the silence that ends a run once a command was given up.
GAP equ 512
QUIET equ 10
;The direct access cylinder, and the rate trackdisk itself steps at, well clear of the 1ms FlashFloppy takes to latch one.
STEPCOUNT equ 255
STEPLINES equ 48
;params: d0w SERPER, d0hw original SERPER.
floppyxfer:
    movem.l a2-a6/d2-d7,-(sp)
    move.l $4,a6 ;execbase
    moveq #0,d4 ;io_Flags, until FX_SETFLAGS says otherwise
    moveq #0,d2 ;trackdisk unit, until FX_SETUNIT says otherwise
    move.l #$DFF018,a2 ;SERDATR
.busyserial ;wait for transfer idle before changing SERPER
    btst #12,(a2) ;SERDATR TSRE, as we change serper
    beq .busyserial
    move.w d0,26(a2) ;SERPER
    swap d0
    move.w d0,-(sp)
    lea.l mainsp(pc),a0
    move.l sp,(a0)
    bsr recvbyte
    bra mainloop
sendbyte: ;d0 char to send, a2 SERDATR
    btst #13,(a2) ;SERDATR TBE
    beq sendbyte
    move.w #$0100,d1
    move.b d0,d1
    move.w d1,24(a2) ;SERDAT
    rts
sendlong: ;d0 long to send, a2 SERDATR
    move.l d2,-(sp)
    move.w #3,d2
.sendlongloop
    rol.l #8,d0
    bsr sendbyte
    dbra d2,.sendlongloop
    move.l (sp)+,d2
    rts
recvbyte:  ;a2 SERDATR, returns read char at d0b
    move.w (a2),d0 ;SERDATR RBF
    btst #14,d0 ;SERDATR RBF
    beq recvbyte
    move.w #$0800,132(a2) ;INTREQ RBF clear
    rts
recvlong: ;a2 SERDATR, returns read long at d0, a0 and a1 not kept
;Each byte is asked for by name, H h L l from the highest down, and built on the stack so that giving the command up has no register to put back.
    subq.l #4,sp
    move.l sp,a1
    lea.l .asks(pc),a0
.next
    move.b (a0)+,d0
    beq.b .whole
    bsr sendbyte
    move.w #GAP,d0
    bsr waitbyte
    beq giveup
    move.w (a2),d0 ;SERDATR
    move.w #$0800,132(a2) ;INTREQ RBF clear
    move.b d0,(a1)+
    bra.b .next
.whole
    move.l (sp)+,d0
    rts
.asks
    dc.b "HhLl",0
    even
;d0 = flips to wait for a character; back with Z set where none came.
waitbyte:
    btst #14,(a2) ;SERDATR RBF
    bne.b .waited
    tst.b -18(a2) ;VHPOSR V7
    bpl.b waitbyte
    subq.w #1,d0
    beq.b .waited
.hi
    btst #14,(a2) ;SERDATR RBF
    bne.b .waited
    tst.b -18(a2) ;VHPOSR V7
    bmi.b .hi
    subq.w #1,d0
    bne.b waitbyte
.waited
    rts
;The host went quiet inside a command: none of it is done, the stack is the main loop's again, and the host is told with a T.
;What comes next is taken for a command only once a character has come by itself, a run of up to four with QUIET flips of silence behind it; a longer run is a host still writing a track, and is taken and dropped.
giveup:
    move.l mainsp(pc),sp
    moveq #$54,d0 ;'T'
    bsr sendbyte
    moveq #0,d1
.run
    move.w #$0800,132(a2) ;INTREQ RBF clear
    moveq #QUIET,d0
    bsr waitbyte
    beq.b .still
    cmp.w #5,d1
    beq.b .run
    addq.w #1,d1
    bra.b .run
.still
    subq.w #1,d1
    cmp.w #4,d1
    blo.b mainloop
    moveq #0,d1
    bra.b .run
mainsp:
    dc.l 0
;a6 execbase
;a5 usr(), user subroutine addr
;a4 ioreq addr
;a3 buffer addr
;a2 SERDATR
;d6 buffer size
;d5 track
;d4 io_Flags, raw ops only
;d2 trackdisk unit
;d3 reply port, zero when none
mainloop:
    move.b #$3f,d0 ;'?'
    bsr sendbyte
    bsr recvbyte
    cmp.b #FX_NOP,d0 ;nop
    beq mainloop
    cmp.b #FX_EXIT,d0
    beq cmdexit
    cmp.b #FX_SETBUFFER,d0
    beq cmdsetbuffer
    cmp.b #FX_SETLENGTH,d0
    beq cmdsetlength
    cmp.b #FX_SETIOREQ,d0
    beq cmdsetioreq
    cmp.b #FX_SETTRACK,d0
    beq cmdsettrack
    cmp.b #FX_SETUSR,d0
    beq cmdsetusr
    cmp.b #FX_SETFLAGS,d0
    beq cmdsetflags
    cmp.b #FX_SETUNIT,d0
    beq cmdsetunit
    cmp.b #FX_PROTOCOL,d0
    beq cmdprotocol
    cmp.b #FX_ALLOCBUF,d0
    beq cmdallocbuf
    cmp.b #FX_FREEBUF,d0
    beq cmdfreebuf
    cmp.b #FX_OPENDEV,d0
    beq cmdopendev
    cmp.b #FX_CLOSEDEV,d0
    beq cmdclosedev
    cmp.b #FX_GETDEV,d0
    beq cmdgetdev
    cmp.b #FX_SETDEV,d0
    beq cmdsetdev
    cmp.b #FX_STEPIN,d0
    beq cmdstepin
    cmp.b #FX_STEPOUT,d0
    beq cmdstepout
    cmp.b #FX_CLEARCHANGE,d0
    beq cmdclearchange
    cmp.b #FX_DOSPACKET,d0
    beq cmddospacket
    cmp.b #FX_DELAY,d0
    beq cmddelay
    cmp.b #FX_CALLUSR,d0
    beq cmdcallusr
    cmp.b #FX_SENDBUFFER,d0
    beq cmdsendbuffer
    cmp.b #FX_RECVBUFFER,d0
    beq cmdrecvbuffer
    cmp.b #FX_TRACKREAD,d0
    beq cmdtrackread
    cmp.b #FX_TRACKFORMAT,d0
    beq cmdtrackformat
    cmp.b #FX_TRACKSEEK,d0
    beq cmdtrackseek
    cmp.b #FX_RAWREAD,d0
    beq cmdrawread
    cmp.b #FX_RAWWRITE,d0
    beq cmdrawwrite
    cmp.b #FX_MOTOROFF,d0
    beq cmdmotoroff
    move.b #$21,d0 ;'!'
    bsr sendbyte
    bra mainloop
cmdexit:
    moveq #$41,d0 ;'A', so that the host changes its own rate knowing this one is about to
    bsr sendbyte
.busy
    btst #12,(a2) ;SERDATR TSRE, as we will change serper.
    beq .busy
    move.w (sp)+,d0
    move.w d0,26(a2) ;SERPER restore
.waitforserialend
    btst #14,(a2) ;SERDATR RBF
    beq .waitforserialend
    move.w #$0800,132(a2) ;INTREQ RBF clear
    movem.l (sp)+,a2-a6/d2-d7
    rts
cmdsetbuffer:
    bsr recvlong
    move.l d0,a3
    bra mainloop
cmdsetlength:
    bsr recvlong
    move.l d0,d6
    bra mainloop
cmdsetioreq:
    bsr recvlong
    move.l d0,a4
    bra mainloop
cmdsettrack:
    bsr recvlong
    move.l d0,d5
    bra mainloop
cmdsetusr:
    bsr recvlong
    move.l d0,a5
    bra mainloop
cmdsetflags:
    bsr recvlong
    move.l d0,d4
    bra mainloop
cmdsetunit:
    bsr recvlong
    move.l d0,d2
    bra mainloop
cmdprotocol:
    moveq #FXPROTOCOL,d0
    bsr sendbyte
    bra mainloop
cmdallocbuf:
    bsr recvlong
    move.l d0,d7 ;the size, parked across the second recvlong
    bsr recvlong
    move.l d0,d1 ;the caller's MEMF flags, since only a raw read needs chip
    move.l d7,d0
    jsr _LVOAllocMem(a6)
    move.l d0,a3
    bsr sendlong ;the address, or zero
    bra mainloop
cmdfreebuf:
    bsr recvlong ;the size, which the host knows and d6 does not keep
    move.l a3,a1
    jsr _LVOFreeMem(a6)
    sub.l a3,a3
    bra mainloop
cmdopendev:
;A failure gives back everything it took, so FX_CLOSEDEV only ever follows a success and needs no guards.
    moveq #mp_sizeof,d0
    move.l #MEMF_CLEAR|MEMF_PUBLIC,d1
    jsr _LVOAllocMem(a6)
    move.l d0,d3
    beq.b .noport
    moveq #-1,d0
    jsr _LVOAllocSignal(a6)
    cmp.b #-1,d0
    beq.b .nosignal
    move.l d3,a1
    move.b #NT_MSGPORT,ln_Type(a1)
    move.b d0,mp_SigBit(a1)
    move.l ThisTask(a6),mp_SigTask(a1) ;mp_Flags wants PA_SIGNAL, which is zero and MEMF_CLEAR already left there
    lea.l mp_MsgList(a1),a0
    move.b #NT_MESSAGE,lh_Type(a0)
    move.l a0,d0
    addq.l #lh_Tail,d0
    move.l d0,(a0)
    move.l a0,lh_TailPred(a0)
    moveq #IOSTD_SIZE,d0
    move.l #MEMF_CLEAR|MEMF_PUBLIC,d1
    jsr _LVOAllocMem(a6)
    tst.l d0
    beq.b .noioreq
    move.l d0,a4
    move.b #NT_MESSAGE,ln_Type(a4)
    move.w #IOSTD_SIZE,mn_Length(a4)
    move.l d3,mn_ReplyPort(a4)
    lea.l trackdiskname(pc),a0
    move.l d2,d0
    move.l a4,a1
    moveq #0,d1
    jsr _LVOOpenDevice(a6)
    and.l #$ff,d0 ;IOERR_OPENFAIL would otherwise sign extend over the stage codes
    bne.b .noopen
    bsr sendlong
    bra mainloop
.noopen
    move.l d0,d7
    move.l a4,a1
    moveq #IOSTD_SIZE,d0
    jsr _LVOFreeMem(a6)
    or.l #FXOPEN_DEVERR,d7
    bra.b .freesignal
.noioreq
    moveq #FXOPEN_NOIOREQ,d7
.freesignal
    move.l d3,a1
    moveq #0,d0
    move.b mp_SigBit(a1),d0
    jsr _LVOFreeSignal(a6)
    bra.b .freeport
.nosignal
    moveq #FXOPEN_NOSIGNAL,d7
.freeport
    move.l d3,a1
    moveq #mp_sizeof,d0
    jsr _LVOFreeMem(a6)
    sub.l a4,a4
    moveq #0,d3
    move.l d7,d0
    bsr sendlong
    bra mainloop
.noport
    moveq #FXOPEN_NOPORT,d0
    bsr sendlong
    bra mainloop
cmdgetdev:
;The ioreq and its port together, because cmdclosedev frees the port from d3: parking one without the other would later give back the wrong memory.
    move.l a4,d0
    bsr sendlong
    move.l d3,d0
    bsr sendlong
    bra mainloop
cmdsetdev:
    bsr recvlong
    move.l d0,d7 ;parked, so that a second long that never comes leaves the pair as it was
    bsr recvlong
    move.l d7,a4
    move.l d0,d3
    bra mainloop
cmddelay:
;dos.library's Delay(dosbase, ticks), answering a byte once it returns: at a park the machine runs only inside a call that waits, and a handler given its disk back needs it to run.
    bsr recvlong
    move.l d0,-(sp)
    bsr recvlong
    move.l d0,d1
    move.l (sp)+,d0
    beq.b .nodos
    move.l a6,-(sp)
    move.l d0,a6
    jsr _LVODelay(a6)
    move.l (sp)+,a6
.nodos
    moveq #0,d0
    bsr sendbyte
    bra mainloop
cmddospacket:
;One DOS packet sent and waited for from in here, which is what makes an inhibit cost a single serial round
;trip instead of the twenty-one library calls the host needed to hand-build the same packet over the 9600
;command channel -- MEASURED at 40s per inhibit on 1.3, against 1.8s for everything else this snippet saved.
;Takes dosbase, a device name the host has already placed, the action and its argument; answers dp_Res1.
;Every register the transfer state lives in is saved, since this runs between other commands: a2 is SERDATR
;and a6 ExecBase, so those two stay put and everything else goes on the stack.
;The four longs come first and wait on the stack, so that a command given up for one that never comes has changed no register.
    bsr recvlong
    move.l d0,-(sp)
    bsr recvlong
    move.l d0,-(sp)
    bsr recvlong
    move.l d0,-(sp)
    bsr recvlong
    move.l (sp)+,d1
    move.l (sp)+,a0
    move.l (sp)+,a1
    movem.l d2-d7/a3-a5,-(sp)
    move.l a1,d4
    move.l a0,d5
    move.l d1,d6
;Parked rather than kept in a register, because d7 is the ANSWER from here on and has to read zero if any
;of the allocations below fail: an inhibit's own argument is DOSTRUE, so leaving it there reports success.
    move.l d0,-(sp)
    moveq #0,d7
    moveq #0,d3
    moveq #0,d2
;Without this a zero dosbase makes the DeviceProc below jsr -174(0), which on a 68000 is $FFFF52, inside the
;kickstart ROM -- MEASURED in fs-uae: the machine lands in the ROM's alert renderer and needs a reset.
    tst.l d4
    bne.b .havedos
    move.l #FXDOS_NOBASE,d7
    bra .done
.havedos
    moveq #mp_sizeof,d0
    move.l #MEMF_CLEAR|MEMF_PUBLIC,d1
    jsr _LVOAllocMem(a6)
    move.l d0,d3
    beq .done
    moveq #-1,d0
    jsr _LVOAllocSignal(a6)
    cmp.b #-1,d0
    beq .freeport
    move.l d3,a1
    move.b #NT_MSGPORT,ln_Type(a1)
    move.b d0,mp_SigBit(a1)
    move.l ThisTask(a6),mp_SigTask(a1)
    lea.l mp_MsgList(a1),a0
    move.b #NT_MESSAGE,lh_Type(a0)
    move.l a0,d0
    addq.l #lh_Tail,d0
    move.l d0,(a0)
    move.l a0,lh_TailPred(a0)
    moveq #SP_SIZE,d0
    move.l #MEMF_CLEAR|MEMF_PUBLIC,d1
    jsr _LVOAllocMem(a6)
    move.l d0,d2
    beq.b .freesignal
    move.l d2,a0
    lea.l SP_PKT(a0),a1
    move.l a1,ln_Name(a0)
    move.l a0,dp_Link(a1)
    move.l d3,dp_Port(a1)
    move.l d6,dp_Type(a1)
    move.l (sp),dp_Arg1(a1)
;DeviceProc wants dos.library in a6, so ExecBase is parked for the one call rather than reloaded from $4.
    move.l a6,a5
    move.l d4,a6
    move.l d5,d1
    jsr _LVODeviceProc(a6)
    move.l a5,a6
    move.l d0,d5
    tst.l d5
    beq.b .freepacket
    move.l d5,a0
    move.l d2,a1
    jsr _LVOPutMsg(a6)
    move.l d3,a0
    jsr _LVOWaitPort(a6)
    move.l d3,a0
    jsr _LVOGetMsg(a6)
    move.l d2,a0
    move.l SP_PKT+dp_Res1(a0),d7
.freepacket
    move.l d2,a1
    moveq #SP_SIZE,d0
    jsr _LVOFreeMem(a6)
.freesignal
    move.l d3,a1
    moveq #0,d0
    move.b mp_SigBit(a1),d0
    jsr _LVOFreeSignal(a6)
.freeport
    move.l d3,a1
    moveq #mp_sizeof,d0
    jsr _LVOFreeMem(a6)
.done
    move.l d7,d0
    addq.l #4,sp
    movem.l (sp)+,d2-d7/a3-a5
    bsr sendlong
    bra mainloop
cmdclosedev:
    move.l a4,a1
    jsr _LVOCloseDevice(a6)
    move.l a4,a1
    moveq #IOSTD_SIZE,d0
    jsr _LVOFreeMem(a6)
    move.l d3,a1
    moveq #0,d0
    move.b mp_SigBit(a1),d0
    jsr _LVOFreeSignal(a6)
    move.l d3,a1
    moveq #mp_sizeof,d0
    jsr _LVOFreeMem(a6)
    sub.l a4,a4
    moveq #0,d3
    moveq #0,d0
    bsr sendbyte
    bra mainloop
trackdiskname:
    dc.b "trackdisk.device",0
    even
cmdstepin:
    moveq #1,d0
    bra.b dostep
cmdstepout:
    moveq #0,d0
dostep:
;floppystep wants unit in d0, direction in d2, step rate in d3, and the last two are our unit and our reply port.
    movem.l d2/d3,-(sp)
    exg d0,d2
    move.l #STEPCOUNT,d1
    moveq #STEPLINES,d3
    bsr floppystep
    movem.l (sp)+,d2/d3
    moveq #0,d0
    bsr sendbyte ;acks that the command was recognised: stepping cannot fail, but a stale object would silently not step
    bra mainloop
cmdclearchange:
    move.l d3,-(sp) ;the step rate goes in d3, over the reply port
    move.l d2,d0
    moveq #STEPLINES,d3
    bsr clearchange
    move.l (sp)+,d3
    moveq #0,d0
    bsr sendbyte
    bra mainloop
cmdcallusr: ;meant for crc32() and such
    movem.l a2-a6/d2-d6,-(sp)
    move.l a3,a0 ;buffer address at a0
    move.l d6,d0 ;buffer size at d0
    jsr (a5)
    movem.l (sp)+,a2-a6/d2-d6
    bsr sendlong
    bra mainloop
cmdsendbuffer:
    move.l a3,a0 ;buffer addr
    move.l d6,d0 ;buffer size
    cmp.l #0,d0
    beq .done
    move.w #$01FF,d1
    sub.l #1,d0
    bra .loop
.oloop
    swap d0
.loop
    btst #13,(a2) ;SERDATR TBE
    beq .loop
    move.b (a0)+,d1
    move.w d1,24(a2) ;SERDAT
    dbra d0,.loop
    swap d0
    dbra d0,.oloop
.done
    bra mainloop
cmdrecvbuffer:
    move.l a3,a0 ;buffer addr
    move.l d6,d0 ;buffer size
    move.w #$0800,132(a2) ;INTREQ RBF clear
    move.w #$0153,d1 ;'S'
.waitforserialready
    btst #13,(a2) ;SERDATR TBE
    beq .waitforserialready
    move.w d1,24(a2) ;SERDAT
    cmp.l #0,d0
    beq .done
;memrecv's loop, register for register but for a2: two copies, one for each state of the beam's bit 7, a character looked for once more between a flip and its count, and 80 cycles of a 68000 at most from a character's arrival to its clear.
    movem.l d2/d3,-(sp)
    move.w #GAP,d3
    move.w d3,d2
.lo
    move.w (a2),d1 ;SERDATR
    add.w d1,d1 ;RBF
    bmi.b .took
    tst.b -18(a2) ;VHPOSR V7
    bpl.b .lo
    move.w (a2),d1 ;SERDATR
    add.w d1,d1 ;RBF
    bmi.b .took
    dbra d2,.hi
    bra.b .late
.hi
    move.w (a2),d1 ;SERDATR
    add.w d1,d1 ;RBF
    bmi.b .took
    tst.b -18(a2) ;VHPOSR V7
    bmi.b .hi
    move.w (a2),d1 ;SERDATR
    add.w d1,d1 ;RBF
    bmi.b .took
    dbra d2,.lo
.late
    movem.l (sp)+,d2/d3
    bra giveup
.took
    move.w #$0800,132(a2) ;INTREQ RBF clear
    lsr.w #1,d1
    move.b d1,(a0)+
    move.w d3,d2
    sub.l #1,d0
    bne .lo
    movem.l (sp)+,d2/d3
.done
    bra mainloop
trackclear:
;Reached with bsr and never jsr: vasm assembles "jsr label" as an absolute short reference to the label's offset in the object, which is nothing like where the snippet is uploaded, so the call lands in the vector table.
    move.w #CMD_CLEAR,io_Command(a1)
    move.b #0,io_Flags(a1)
    jsr _LVODoIO(a6)
    rts
cmdtrackread:
    move.l a4,a1 ;ioreq
    bsr trackclear
    move.l a4,a1 ;a1 is scratch across a library call by the ABI, though 37.175's DoIO happens to preserve it
    move.w #CMD_READ,io_Command(a1)
    move.b #0,io_Flags(a1)
    move.l a3,io_Data(a1)
    move.l d6,io_Length(a1)
    move.l d5,d0
    mulu.w #TRACKSIZE,d0
    move.l d0,io_Offset(a1)
    bra doio
cmdtrackformat:
    move.l a4,a1 ;ioreq
    bsr trackclear
    move.l a4,a1 ;a1 is scratch across a library call by the ABI, though 37.175's DoIO happens to preserve it
    move.w #TD_FORMAT,io_Command(a1)
    move.b #0,io_Flags(a1)
    move.l a3,io_Data(a1)
    move.l d6,io_Length(a1)
    move.l d5,d0
    mulu.w #TRACKSIZE,d0
    move.l d0,io_Offset(a1)
    bra doio
cmdtrackseek:
    move.l a4,a1 ;ioreq
    move.w #TD_SEEK,io_Command(a1)
    move.b #0,io_Flags(a1)
    move.l d5,d0
    mulu.w #TRACKSIZE,d0
    move.l d0,io_Offset(a1)
    bra doio
cmdrawread:
    move.l a4,a1 ;ioreq
    bsr trackclear
    move.l a4,a1 ;a1 is scratch across a library call by the ABI, though 37.175's DoIO happens to preserve it
    move.w #TD_RAWREAD,io_Command(a1)
    move.b d4,io_Flags(a1)
    move.l a3,io_Data(a1)
    move.l d6,io_Length(a1)
;A raw offset is the track number and not a byte offset, so d5 goes in as it is: the direct access clamp is trackdisk believing it is on track 0 while the head sits on cylinder 255, and a computed offset would seek for real.
    move.l d5,io_Offset(a1)
    bra rawdoio
cmdrawwrite:
    move.l a4,a1 ;ioreq
    bsr trackclear
    move.l a4,a1 ;a1 is scratch across a library call by the ABI, though 37.175's DoIO happens to preserve it
    move.w #TD_RAWWRITE,io_Command(a1)
    move.b d4,io_Flags(a1)
    move.l a3,io_Data(a1)
    move.l d6,io_Length(a1)
    move.l d5,io_Offset(a1)
    bra rawdoio
cmdmotoroff:
    move.l a4,a1 ;ioreq
    move.w #TD_MOTOR,io_Command(a1)
    move.l #0,io_Length(a1)
    move.l d5,io_Offset(a1)
doio:
    jsr _LVODoIO(a6)
    bsr sendbyte ;ioerr
    bra mainloop
;DoIO writes IOF_QUICK over io_Flags before entering the device -- "always set to IOF_QUICK", exec.library/DoIO -- so the raw commands, and only they, go in through the device's own vector instead and are waited for separately.
;MEASURED 2026-09-14: through DoIO an index-synced read scatters like an unsynced one; through here it lands within 8 bits every time.
rawdoio:
    move.l a6,-(sp) ;exec, while a6 names the device for its own call
    move.l io_Device(a1),a6
    jsr DEV_BEGINIO(a6)
    move.l (sp)+,a6
    move.l a4,a1 ;a1 is scratch across a library call by the ABI
    jsr _LVOWaitIO(a6)
    bsr sendbyte ;ioerr
    bra mainloop
;The stepping and the change-clearing, shared with floppystep.o rather than copied. Last, because the entry above has to stay at offset 0.
    include "floppystep.i"
