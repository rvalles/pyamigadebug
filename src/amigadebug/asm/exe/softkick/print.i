;Output: every line goes through RawDoFmt into g_line and out with one Write, so a line is never split between two writes.
;a0 = a RawDoFmt format, a1 = its arguments, longwords throughout. Keeps every register but d0-d1/a0-a1.
print:
    movem.l d2-d3/a2-a3/a6,-(sp)
    lea.l putch(pc),a2
    lea.l g_line(a5),a3
    movea.l $4.w,a6
    jsr _LVORawDoFmt(a6)
    lea.l g_line(a5),a0
    move.l a0,d2
.length
    tst.b (a0)+
    bne.b .length
    move.l a0,d3
    sub.l d2,d3
    subq.l #1,d3
    tst.w g_hold(a5)
    beq.b .write
    move.l g_held(a5),d0
    add.l d3,d0
    cmpi.l #HOLDSIZE,d0
    bhi.b .full
    lea.l g_holdbuf(a5),a0
    adda.l g_held(a5),a0
    move.l d0,g_held(a5)
    movea.l d2,a1
    move.l d3,d0
    bra.b .copyin
.copy
    move.b (a1)+,(a0)+
.copyin
    dbra d0,.copy
    bra.b .done
.full
    bsr.b release
.write
    move.l g_out(a5),d1
    beq.b .done
    tst.l d3
    beq.b .done
    movea.l g_dos(a5),a6
    jsr _LVOWrite(a6)
.done
    movem.l (sp)+,d2-d3/a2-a3/a6
    rts
;Writes what QUIET held back, and from here on prints as it goes.
release:
    movem.l d0-d3/a0-a1/a6,-(sp)
    tst.w g_hold(a5)
    beq.b .done
    clr.w g_hold(a5)
    move.l g_held(a5),d3
    beq.b .done
    move.l g_out(a5),d1
    beq.b .done
    lea.l g_holdbuf(a5),a0
    move.l a0,d2
    movea.l g_dos(a5),a6
    jsr _LVOWrite(a6)
.done
    movem.l (sp)+,d0-d3/a0-a1/a6
    rts
;RawDoFmt's PutChProc, which also stores the closing NUL.
putch:
    move.b d0,(a3)+
    rts
;a0 = a format that takes no arguments.
puts:
    suba.l a1,a1
    bra.b print
;a0 = a refusal whose arguments are in g_args.
refuseargs:
    lea.l g_args(a5),a1
    bra.b refuse
;a0 = a refusal that takes no arguments.
refuse0:
    suba.l a1,a1
;Prints a0's format with a1's arguments and gives up: every refusal comes here, and fail undoes what the run reserved.
refuse:
    bsr.b print
;Gives up from any depth: back to the stack the verb started on, ERROR, and exit frees what was reserved.
giveup:
    movea.l g_failsp(a5),sp
    st.b g_failed(a5)
    moveq.l #RETURN_ERROR,d0
    bra exit
;d0 = a CHECK_ method; a0 = its name.
checkname:
    lea.l fletchername(pc),a0
    tst.w d0
    beq.b .named
    lea.l crcname(pc),a0
.named
    rts
;d0 = an index, a0 = a table of words, each the offset of a NUL-ended string from the word itself (the strings follow the table), ended by -1; a0 = the string, or a stand-in when the table has no such entry.
pickname:
    move.l d0,d1
    bmi.b .unknown
.walk
    tst.w (a0)
    bmi.b .unknown
    tst.l d1
    beq.b .found
    addq.l #2,a0
    subq.l #1,d1
    bra.b .walk
.found
    adda.w (a0),a0
    rts
.unknown
    lea.l unknownname(pc),a0
    rts
fletchername:
    dc.b "Fletcher-64W",0
crcname:
    dc.b "CRC-32",0
unknownname:
    dc.b "an unknown state",0
    even
