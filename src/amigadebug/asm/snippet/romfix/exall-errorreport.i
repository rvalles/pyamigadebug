;exall-errorreport: dos 40.3's ExAll() gives ErrorReport() the lock's address where it takes the handler's port, and a NULL lock gives it 0.
;For ERROR_NO_DISK, ERROR_NOT_A_DOS_DISK and ABORT_BUSY on a lock, ErrorReport() sends ACTION_CURRENT_VOLUME to that address as a port and waits forever.
;ExAllEnd() enters ExAll()'s body by bsr, so both vectors get a copy of the body that keeps the port in a2, calling the ROM's own routines where the ROM calls them.
    ifnd _LVOExAll
_LVOExAll equ -432
    endc
    ifnd _LVOExAllEnd
_LVOExAllEnd equ -990
    endc
    ifnd fl_Task
fl_Task equ 12
    endc
    ifnd eac_MatchString
eac_MatchString equ 8
    endc
    ifnd REPORT_LOCK
REPORT_LOCK equ 2
    endc
    ifnd ACTION_EXAMINE_ALL
ACTION_EXAMINE_ALL equ 1033
    endc
    ifnd ACTION_EXAMINE_ALL_END
ACTION_EXAMINE_ALL_END equ 1035
    endc
    ifnd ERROR_ACTION_NOT_KNOWN
ERROR_ACTION_NOT_KNOWN equ 209
    endc
XER_END equ $90
XER_SLOTS equ 6
xer_pass equ PASS_DOS
xer_name:
    dc.b "ExAll() error requester",0
    even
xer_gate:
    lea.l dosname(pc),a1
    bsr rf_findlib
    beq.b .absent
    movea.l a0,a4
    move.l #(40<<16)|3,d0
    move.l d0,d1
    bsr rf_window
    bne.b .done
    movea.l a4,a0
    bsr.b xer_find
    bne.b .notfaulty
    moveq.l #FX_INSTALLED,d0
.done
    rts
.notfaulty
    moveq.l #FX_NOTFAULTY,d0
    rts
.absent
    moveq.l #FX_ABSENT,d0
    rts
xer_install:
    lea.l dosname(pc),a1
    bsr rf_findlib
    movea.l a0,a4
    bsr.b xer_find
    movea.l a0,a3
    lea.l xer_code(pc),a0
    move.l #xer_end-xer_code,d0
    bsr rf_copy
    beq.b .nomem
    move.l a0,d3
    movea.l a3,a1
    lea.l xer_fill(pc),a2
    bsr rf_fill
    movea.l a0,a2
    lea.l xer_sites(pc),a1
    moveq.l #XER_SLOTS-1,d1
.slot
    movea.l a3,a0
    adda.w (a1)+,a0
    addq.l #2,a0
    adda.w (a0),a0
    move.l a0,(a2)+
    dbra d1,.slot
    movea.l a4,a1
    movea.w #_LVOExAll,a0
    move.l d3,d0
    addi.l #xer_exall-xer_code,d0
    jsr _LVOSetFunction(a6)
    movea.l a4,a1
    movea.w #_LVOExAllEnd,a0
    move.l d3,d0
    addi.l #xer_exallend-xer_code,d0
    jsr _LVOSetFunction(a6)
    moveq.l #FX_INSTALLED,d0
    rts
.nomem
    moveq.l #FX_NOMEM,d0
    rts
;a0 = dos.library: Z set and a0 = ExAll() when both vectors reach the ROM's 40.3 code, ExAllEnd() at its place after ExAll(). Changes d0-d2/a0-a2.
xer_find:
    movea.l a0,a2
    move.w #_LVOExAllEnd,d0
    bsr rf_target
    beq.b .no
    move.l a0,d2
    movea.l a2,a0
    move.w #_LVOExAll,d0
    bsr rf_target
    beq.b .no
    movea.l a0,a2
    move.l a0,d0
    addi.l #XER_END,d0
    cmp.l d2,d0
    bne.b .no
    lea.l xer_sig(pc),a1
    bsr rf_sig
    bne.b .no
    movea.l a2,a0
    rts
.no
    moveq.l #-1,d0
    rts
;Where in ExAll() each slot's routine is named: a bsr.w, or the lea of the pattern that ends an emulated listing
xer_sites:
    dc.w $18,$2c,$34,$52,$6c,$0e
;40.3's ExAll() and ExAllEnd() whole, 168 bytes, whose error path passes the lock's address in d4
xer_sig:
    dc.w 0,$a8,0,0
    dc.l $1fc6bb4b
;Copied out, its slots filled in from the ROM's code: GetFileSysTask(), DoPkt(), IoErr(), the emulation, ErrorReport() and the pattern
    cnop 0,4
xer_code:
xer_getfst:
    dc.l 0
xer_dopkt:
    dc.l 0
xer_ioerr:
    dc.l 0
xer_emul:
    dc.l 0
xer_report:
    dc.l 0
xer_magic:
    dc.l 0
;Each call is pushed and returned to, so every routine is entered with the registers the ROM gives it, a0 and a1 included
XERCALL macro
    pea.l .\@(pc)
    move.l \1(pc),-(sp)
    rts
.\@
    endm
;ExAll(d1 lock, d2 buffer, d3 size, d4 type, d5 control): the ROM's, put in by xer_fill, but for a2 as the handler's port rather than the lock's address, each call pushed, and the branches these move
xer_exall:
    dcb.b 6,0
;d0 = the packet's action
xer_body:
    dcb.b 8,0
    movea.l xer_magic(pc),a4
.retry
    XERCALL xer_getfst
    move.l (sp),d1
    beq.b .port
    lsl.l #2,d1
    movea.l d1,a2
    dcb.b 4,0
.port
    movea.l d0,a2
    move.l d0,d1
    beq.b .out
    dcb.b 4,0
    XERCALL xer_dopkt
    tst.l d0
    bne.b .out
    XERCALL xer_ioerr
    dcb.b 6,0
    bne.b .report
    dcb.b 6,0
    bne.b .ending
    dcb.b 4,0
    beq.b .out
    dcb.b 4,0
    XERCALL xer_emul
    dcb.b 6,0
    bne.b .out
.report
    dcb.b 8,0
    XERCALL xer_ioerr
    move.l d0,d1
    XERCALL xer_report
    dcb.b 4,0
    beq .retry
    dcb.b 2,0
.out
    dcb.b 6,0
.ending
    dcb.b 10,0
    bra .retry
;ExAllEnd(d1-d5 as ExAll()): the ROM's
xer_exallend:
    dcb.b 12,0
    bsr xer_body
    dcb.b 8,0
    cnop 0,4
xer_end:
;What xer_fill takes from the ROM, in order: the action and the saved registers; the lock's handler; the reloaded arguments; both tests of an unknown action; the test of a listing under way; the arguments pushed, and dropped; ErrorReport()'s arguments, and its answer; the exits; ExAllEnd()'s entry, and its exit.
XER_AT equ xer_exall-xer_code
xer_fill:
    dc.w XER_AT,0,14,XER_AT+$24,$20,4,XER_AT+$2e,$28,4,XER_AT+$4a,$38,6,XER_AT+$52,$40,6,XER_AT+$5a,$48,4,XER_AT+$60,$4e,4
    dc.w XER_AT+$6e,$56,6,XER_AT+$76,$5e,8,XER_AT+$94,$70,4,XER_AT+$9c,$76,18,XER_AT+$b2,$90,12,XER_AT+$c2,$a0,8,0,0,0
