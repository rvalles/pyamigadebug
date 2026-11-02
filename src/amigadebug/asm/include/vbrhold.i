;VBR held across a Debug() whose debugger zeroes it, as ROM-Wack's entry does on 1.3 and 2.04, for every tool that calls Debug().
;*** CODE: include it at the end of a tool, never at the top.
    ifnd AttnFlags
AttnFlags equ 296
    endif
    ifnd _LVOSupervisor
_LVOSupervisor equ -30
    endif
    ifnd LIB_VERSION
LIB_VERSION equ 20
    endif
    ifnd AROSEXEC
AROSEXEC equ 50 ;no Commodore exec reaches it, and on a 68k nothing else does either
    endif
VBRHOLDSIZE equ 62*4 ;vectors 2 to 63 of the table at 0, as they stood before Debug()
;Before Debug(): a6 = ExecBase, a0 = VBRHOLDSIZE bytes, filled only when VBR is moved. d0 = VBR, 0 on a 68000; d1/a0/a1 trashed, a5 kept.
vbrhold:
    moveq.l #0,d0
    btst.b #0,AttnFlags+1(a6)
    beq.b .rts
    move.l a5,-(sp)
    lea.l .save(pc),a5
    jsr _LVOSupervisor(a6)
    movea.l (sp)+,a5
.rts
    rts
.save
    machine 68010
    movec vbr,d0
    machine 68000
    tst.l d0
    beq.b .rte
    lea.l 8.w,a1
    moveq.l #62-1,d1
.copy
    move.l (a1)+,(a0)+
    dbra d1,.copy
    ifnd NOAROSVBR
;AROS's SAD leaves VBR where it found it, which sends the host's absolute TRAP #15 and trace borrows to a table nothing uses, so it is zeroed here as ROM-Wack's entry does.
    movea.l 4.w,a1
    cmpi.w #AROSEXEC,LIB_VERSION(a1)
    blo.b .rte
    moveq.l #0,d1
    machine 68010
    movec d1,vbr
    machine 68000
    endif
.rte
    rte
;After Debug(): a6 = ExecBase, d0 and a0 as vbrhold had them. VBR goes back only where the debugger left it at 0: one set anywhere else is the debugger's choice.
;d0/d1/a0/a1 trashed, a5 kept.
vbrrestore:
    tst.l d0
    beq.b .rts
    move.l a5,-(sp)
    lea.l .back(pc),a5
    jsr _LVOSupervisor(a6)
    movea.l (sp)+,a5
.rts
    rts
;Vectors the stay changed at 0 go to the held table, so a hook set there survives; 9 and 47 always, ROM-Wack's trace and TRAP #15, for a breakpoint or step resumed into.
.back
    machine 68010
    movec vbr,d1
    machine 68000
    tst.l d1
    bne.b .rte
    movea.l d0,a1
    addq.l #8,a1
    lea.l 8.w,a5
    moveq.l #62-1,d1
.carry
    cmpm.l (a0)+,(a5)+
    beq.b .same
    move.l -4(a5),(a1)
.same
    addq.l #4,a1
    dbra d1,.carry
    movea.l d0,a1
    move.l $24.w,$24(a1)
    move.l $bc.w,$bc(a1)
    machine 68010
    movec d0,vbr
    machine 68000
.rte
    rte
