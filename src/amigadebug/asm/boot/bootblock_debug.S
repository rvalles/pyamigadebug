COLOR00 equ $dff180
DMACON equ $dff096
_LVODebug equ -114
INTREQ equ $dff09c
INTF_RBF equ $0800
_LVODisable equ -120
_LVODoIO equ -456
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
;No graphics.library and no LoadView: the DMACON clear below is what holds the colour, and nulling the view leaves 3.x black. Measured on bootblock_optdebug 2026-08-17, green either way on 2.04 and green only without this block on 3.1.
    jsr _LVODisable(a6) ;else the vblank handler switches the copper straight back on
    move.w #$0180,DMACON ;copper and bitplanes off. This bootblock never returns, so nothing restores it.
    move.l a3,a1
    move.w #TD_MOTOR,io_Command(a1)
    clr.l io_Length(a1)
    jsr _LVODoIO(a6) ;turn boot drive motor off
    move.w #$0AFA,COLOR00 ;green screen before calling debug.
.debugloop
    move.w #INTF_RBF,INTREQ ;anything poked at the machine while it booted is still pending, and RawPutChar's own DEL break-in would take it for a request and re-enter from inside the banner
    jsr _LVODebug(a6)
    move.w #$0FAA,COLOR00 ;red screen when returning from debug
    bra .debugloop
.banner
    dc.b "bootblock_debug", 10
    dc.b "Calls Exec->Debug() in a loop.",10
    dc.b "*** Bundled with amigaXfer.",10
    dc.b "(C) 2026 Roc Valles Domenech",10
    dc.b "https://www.rvalles.net",0
