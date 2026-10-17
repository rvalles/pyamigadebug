_LVODebug equ -114
INTENAR equ $dff01c
INTENA equ $dff09a
INTF_SETCLR equ $8000
INTF_RBF equ $0800
AROSEXEC equ 50 ;no Commodore exec reaches it, and on a 68k nothing else does either
LIB_VERSION equ 20
;Debug() with Paula's receive interrupt off, back on only if it was: AROS's SAD polls the port from this task with interrupts on, and setrbf's handler would take its bytes
;The command holds VBR across it as vbrhold.i describes; the snippet build is every call's way back into the debugger, and leaves VBR alone.
start:
    movea.l $4,a6
    ifd command
    move.l d0,-(sp)
    lea.l vbrsnap,a0
    bsr vbrhold
    move.l (sp),d1
    move.l d0,(sp)
;Debug() gets the d0 the command started with, as the rc a session leaves untouched.
    move.l d1,d0
    endif
    move.w INTENAR,-(sp)
    move.w #INTF_RBF,INTENA
    jsr _LVODebug(a6)
    move.w (sp)+,d1
    andi.w #INTF_RBF,d1
    beq.b .done
    move.w #INTF_SETCLR|INTF_RBF,INTENA
.done
    ifd command
    move.l (sp)+,d1
    move.l d0,-(sp)
    move.l d1,d0
    movea.l $4.w,a6
    lea.l vbrsnap,a0
    bsr vbrrestore
    move.l (sp)+,d0
;The command's rc is d0 as the debugger left it: a session can set it under Commodore's, but AROS's leaves junk from its own C, which stops a script
    movea.l $4.w,a0
    cmpi.w #AROSEXEC,LIB_VERSION(a0)
    blo.b .keep
    moveq #0,d0
.keep
    endif
    rts
    ifd command
    include "vbrhold.i"
    section snap,bss
vbrsnap:
    ds.b VBRHOLDSIZE
    endif
