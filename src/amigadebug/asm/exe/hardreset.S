_LVOSupervisor equ -30
ColdCapture equ 42
WarmCapture equ 50
ROMEND equ $01000000 ;top of the 24-bit address space, just past Kickstart ROM
ROMSIZEADDR equ ROMEND-$14 ;address of the Kickstart ROM's own size field, always here regardless of installed ROM size
start:
    movea.l $4,a6
    clr.l ColdCapture(a6)
    move.l #-1,WarmCapture(a6)
    lea.l .in_supervisor_mode(pc),a5
    jsr _LVOSupervisor(a6)
    moveq.l #0,d0
    rts
.in_supervisor_mode
    move.l ROMSIZEADDR,d0 ;d0 = installed Kickstart ROM size, varies by hardware, must be read at runtime
    lea.l ROMEND,a0
    sub.l d0,a0 ;a0 = start of Kickstart ROM
    move.l 4(a0),a0 ;a0 = ROM's own initial PC, read directly from ROM so this doesn't depend on the OVL/overlay bit's state
    move.w #$2700,sr
    cnop 0,4 ;reset and jmp must share a longword, both already prefetched before reset fires
    reset
    jmp (a0)
