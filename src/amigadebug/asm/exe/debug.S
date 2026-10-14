_LVODebug equ -114
INTENAR equ $dff01c
INTENA equ $dff09a
INTF_SETCLR equ $8000
INTF_RBF equ $0800
;Debug() with Paula's receive interrupt off, back on only if it was: AROS's SAD polls the port from this task with interrupts on, and setrbf's handler would take its bytes
start:
    movea.l $4,a6
    move.w INTENAR,-(sp)
    move.w #INTF_RBF,INTENA
    jsr _LVODebug(a6)
    move.w (sp)+,d1
    andi.w #INTF_RBF,d1
    beq.b .done
    move.w #INTF_SETCLR|INTF_RBF,INTENA
.done
    rts
