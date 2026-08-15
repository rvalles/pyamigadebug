COLOR00 equ $dff180
DMACON equ $dff096
_LVODebug equ -114
_LVODisable equ -120
_LVODoIO equ -456
_LVOOldOpenLibrary equ -408
_LVOCloseLibrary equ -414
_LVOLoadView equ -222
_LVOWaitTOF equ -270
io_Command equ $1c
io_Length equ $24
TD_MOTOR equ 9
header:
    dc.b "DOS"
    dc.b 0 ;fs flags
    dc.l 0 ;checksum
    dc.l 880 ;root block
;bootblock env
;a1 trackdisk ioreq
;a6 execbase
;clobbering non-scratch regs is verified to be bad.
start:
    move.l a1,a3
    lea.l .graphicsname,a1
    jsr _LVOOldOpenLibrary(a6)
    tst.l d0
    beq.b .nographicslib
    movea.l d0,a6
    movea.l #0,a1
    jsr _LVOLoadView(a6) ;as kick wb floppy prompt leaves a view set.
    jsr _LVOWaitTOF(a6) ;twice: LoadView only queues it, and gfx double-buffers copper lists, so
    jsr _LVOWaitTOF(a6) ;the old list would keep repainting COLOR00 over ours for two more frames.
    movea.l a6,a1
    movea.l $4,a6
    jsr _LVOCloseLibrary(a6)
.nographicslib
    jsr _LVODisable(a6) ;else the vblank handler switches the copper straight back on
    move.w #$0180,DMACON ;copper and bitplanes off. This bootblock never returns, so nothing restores it.
    move.l a3,a1
    move.w #TD_MOTOR,io_Command(a1)
    clr.l io_Length(a1)
    jsr _LVODoIO(a6) ;turn boot drive motor off
    move.w #$0AFA,COLOR00 ;green screen before calling debug.
.debugloop
    jsr _LVODebug(a6)
    move.w #$0FAA,COLOR00 ;red screen when returning from debug
    bra .debugloop
.graphicsname
    dc.b "graphics.library",0
.banner
    dc.b "bootblock_debug", 10
    dc.b "Calls Exec->Debug() in a loop.",10
    dc.b "*** Bundled with amigaXfer.",10
    dc.b "(C) 2026 Roc Valles Domenech",10
    dc.b "https://www.rvalles.net",0
