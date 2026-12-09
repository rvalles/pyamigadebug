;kickmark: a "SetPatch-01" port where there is none, marked as ours by an mp_SigTask that is the port's own address inverted, in every kick the MMU maps or protects.
;SetPatch 1.x runs no further when it finds one, and SetPatch 1.38 otherwise writes a word to $F80000 on every run, a bus error where that window is write protected.
;romfix takes a marked port down and plants its own; Commodore's 2.x and 3.x SetPatches and Hyperion's never look for it.
;Never written at run time, as kickguard re-checks a module body at every reset: the port is KICKMARK_PORTSIZE bytes the boot allocates, its name in here.
    include "stublayout.i"
_LVOForbid equ -132
_LVOPermit equ -138
_LVOAllocMem equ -198
_LVOAddPort equ -354
_LVOFindPort equ -390
LN_TYPE equ 8
LN_NAME equ 10
NT_MSGPORT equ 4
PA_IGNORE equ 2
MP_FLAGS equ 14
MP_SIGTASK equ 16
MP_MSGLIST equ 20
MEMF_PUBLIC equ 1
MEMF_CLEAR equ $10000
;Just below romfix's -30, so that romfix's own markers come first.
KICKMARK_PRI equ -31
start:
    dc.l BKMODULE_ID
    dc.w 0
romtag:
    dc.w $4afc
    dc.l 0
    dc.l endskip-romtag
    dc.b 1 ;RTF_COLDSTART
    dc.b 1
    dc.b 0
    dc.b KICKMARK_PRI
    dc.l name-romtag
    dc.l idstring-romtag
    dc.l init-romtag
init:
    move.l a6,-(sp)
    movea.l $4.w,a6
    jsr _LVOForbid(a6)
    lea port01name(pc),a1
    jsr _LVOFindPort(a6)
    tst.l d0
    bne.b .there
    moveq #KICKMARK_PORTSIZE,d0
    move.l #MEMF_PUBLIC|MEMF_CLEAR,d1
    jsr _LVOAllocMem(a6)
    tst.l d0
    beq.b .there
    movea.l d0,a1
    move.b #NT_MSGPORT,LN_TYPE(a1)
    lea port01name(pc),a0
    move.l a0,LN_NAME(a1)
    move.b #PA_IGNORE,MP_FLAGS(a1)
    not.l d0
    move.l d0,MP_SIGTASK(a1)
    lea MP_MSGLIST+4(a1),a0
    move.l a0,MP_MSGLIST(a1)
    lea MP_MSGLIST(a1),a0
    move.l a0,MP_MSGLIST+8(a1)
    jsr _LVOAddPort(a6)
.there
    jsr _LVOPermit(a6)
    movea.l (sp)+,a6
    moveq #0,d0
    rts
name:
    dc.b "softkick.mark",0
idstring:
    dc.b "softkick.mark 1.0",13,10,0
port01name:
    dc.b "SetPatch-01",0
    even
endskip:
