;exall-replacement: dos 37 to 39's ExAll() emulation, used for a handler without ACTION_EXAMINE_ALL, drops an entry at every split of a listing.
;An entry that does not fit stays in the FIB left in eac_LastKey, and the next call begins with ExNext(), past it; dos 40 begins with the held entry.
;The fix replaces ExAll() whole: the packet first on every call, then for a handler without it a listing of its own whose continued call begins with the held entry.
;ErrorReport() also gets the handler's port, not the lock's address the ROM passes, which ERROR_NO_DISK sends a packet to and then waits on forever.
    ifnd _LVOExamine
_LVOExamine equ -102
    endc
    ifnd _LVOExNext
_LVOExNext equ -108
    endc
    ifnd _LVOIoErr
_LVOIoErr equ -132
    endc
    ifnd _LVOAllocDosObject
_LVOAllocDosObject equ -228
    endc
    ifnd _LVOFreeDosObject
_LVOFreeDosObject equ -234
    endc
    ifnd _LVODoPkt
_LVODoPkt equ -240
    endc
    ifnd _LVOExAll
_LVOExAll equ -432
    endc
    ifnd _LVOSetIoErr
_LVOSetIoErr equ -462
    endc
    ifnd _LVOErrorReport
_LVOErrorReport equ -480
    endc
    ifnd _LVOMatchPatternNoCase
_LVOMatchPatternNoCase equ -972
    endc
    ifnd ThisTask
ThisTask equ 276
    endc
    ifnd pr_FileSystemTask
pr_FileSystemTask equ 168
    endc
    ifnd fl_Task
fl_Task equ 12
    endc
    ifnd fib_DirEntryType
fib_DirEntryType equ 4
    endc
    ifnd fib_FileName
fib_FileName equ 8
    endc
    ifnd fib_Protection
fib_Protection equ 116
    endc
    ifnd fib_Size
fib_Size equ 124
    endc
    ifnd fib_DateStamp
fib_DateStamp equ 132
    endc
    ifnd fib_Comment
fib_Comment equ 144
    endc
    ifnd fib_OwnerUID
fib_OwnerUID equ 224
    endc
    ifnd fib_OwnerGID
fib_OwnerGID equ 226
    endc
    ifnd eac_Entries
eac_Entries equ 0
    endc
    ifnd eac_LastKey
eac_LastKey equ 4
    endc
    ifnd eac_MatchString
eac_MatchString equ 8
    endc
    ifnd eac_MatchFunc
eac_MatchFunc equ 12
    endc
    ifnd ed_Next
ed_Next equ 0
    endc
    ifnd ed_Name
ed_Name equ 4
    endc
    ifnd ed_Type
ed_Type equ 8
    endc
    ifnd ed_Size
ed_Size equ 12
    endc
    ifnd ed_Prot
ed_Prot equ 16
    endc
    ifnd ed_Days
ed_Days equ 20
    endc
    ifnd ed_Mins
ed_Mins equ 24
    endc
    ifnd ed_Ticks
ed_Ticks equ 28
    endc
    ifnd ed_Comment
ed_Comment equ 32
    endc
    ifnd ed_OwnerUID
ed_OwnerUID equ 36
    endc
    ifnd ed_OwnerGID
ed_OwnerGID equ 38
    endc
    ifnd ed_Strings
ed_Strings equ 40
    endc
    ifnd h_Entry
h_Entry equ 8
    endc
    ifnd ED_TYPE
ED_TYPE equ 2
    endc
    ifnd ED_SIZE
ED_SIZE equ 3
    endc
    ifnd ED_PROTECTION
ED_PROTECTION equ 4
    endc
    ifnd ED_DATE
ED_DATE equ 5
    endc
    ifnd ED_COMMENT
ED_COMMENT equ 6
    endc
    ifnd ED_OWNER
ED_OWNER equ 7
    endc
    ifnd DOS_FIB
DOS_FIB equ 2
    endc
    ifnd REPORT_LOCK
REPORT_LOCK equ 2
    endc
    ifnd ACTION_EXAMINE_ALL
ACTION_EXAMINE_ALL equ 1033
    endc
    ifnd ERROR_BAD_NUMBER
ERROR_BAD_NUMBER equ 115
    endc
    ifnd ERROR_ACTION_NOT_KNOWN
ERROR_ACTION_NOT_KNOWN equ 209
    endc
    ifnd ERROR_OBJECT_WRONG_TYPE
ERROR_OBJECT_WRONG_TYPE equ 212
    endc
;Where the two forms of ROM ExAll() call the emulation, and where in it a continued call is sent to ExNext()
EXA_CALL37 equ $38
EXA_CALL39 equ $4e
EXA_SITE equ $64
exa_pass equ PASS_DOS
exa_name:
    dc.b "ExAll() emulation",0
    even
exa_gate:
    lea.l dosname(pc),a1
    bsr rf_findlib
    beq.b .absent
    movea.l a0,a4
    move.l #37<<16,d0
    move.l #(39<<16)|$ffff,d1
    bsr rf_window
    bne.b .done
    movea.l a4,a0
    bsr.b exa_find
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
exa_install:
    lea.l dosname(pc),a1
    bsr rf_findlib
    movea.l a0,a4
    bsr.b exa_find
    move.l d0,d4
    lea.l exa_code(pc),a0
    move.l #exa_end-exa_code,d0
    bsr rf_copy
    beq.b .nomem
    move.l a4,exa_dosbase-exa_code(a0)
    move.l d4,exa_maxtype-exa_code(a0)
    lea.l exa_exall-exa_code(a0),a0
    move.l a0,d0
    movea.l a4,a1
    movea.w #_LVOExAll,a0
    jsr _LVOSetFunction(a6)
    moveq.l #FX_INSTALLED,d0
    rts
.nomem
    moveq.l #FX_NOMEM,d0
    rts
;a0 = dos.library: Z set when its ExAll() is the ROM's and calls the faulty emulation, with d0 = the highest type it takes. Changes d0-d3/a0-a3.
exa_find:
    move.w #_LVOExAll,d0
    bsr rf_target
    beq.b .no
    movea.l a0,a2
    moveq.l #ED_COMMENT,d2
    moveq.l #EXA_CALL37,d3
    lea.l exa_sig37(pc),a1
    bsr rf_sig
    beq.b .form
    movea.l a2,a0
    moveq.l #ED_OWNER,d2
    moveq.l #EXA_CALL39,d3
    lea.l exa_sig39(pc),a1
    bsr rf_sig
    bne.b .no
.form
    lea.l 0(a2,d3.w),a3
    movea.l a3,a0
    lea.l exa_callsig(pc),a1
    bsr rf_sig
    bne.b .no
    lea.l 6(a3),a0
    adda.w (a0),a0
    movea.l a0,a3
    lea.l exa_emulsig(pc),a1
    bsr rf_sig
    bne.b .no
    move.l d2,d0
    cmp.l d0,d0
    rts
.no
    moveq.l #-1,d0
    rts
;ExAll()'s first 10 bytes in 37, and in 39, where it opens by loading the packet's action.
exa_sig37:
    dc.w 0,10,0,0
    dc.l $d6a26c00
exa_sig39:
    dc.w 0,10,0,0
    dc.l $80fb1357
;The 6 bytes where it hands its arguments to the emulation and calls it.
exa_callsig:
    dc.w 0,6,0,0
    dc.l $bca12f42
;The emulation's first 32 bytes, up to where a continued call is told from a first one; then at EXA_SITE the 8 that drop the held entry before ExNext()
exa_emulsig:
    dc.w 0,32,EXA_SITE,8,0,0
    dc.l $d556c9be
;Copied out with its first two longwords filled in, so it needs no a6 on entry, as the ROM's ExAll() needs none
    cnop 0,4
exa_code:
exa_dosbase:
    dc.l 0
exa_maxtype:
    dc.l 0
;The caller's registers as exa_exall keeps them on its stack: lock, buffer, size, type and control, then d6-d7/a2-a6.
EXA_LOCK equ 0
EXA_BUFFER equ 4
EXA_A6 equ 44
;ExAll(): every register but d0/a0/a1 comes back as it went in, and the flags follow d0.
exa_exall:
    movem.l d1-d7/a2-a6,-(sp)
    movea.l sp,a5
    movea.l exa_dosbase(pc),a6
.again
    move.l EXA_LOCK(a5),d0
    beq.b .nolock
    lsl.l #2,d0
    movea.l d0,a0
    move.l fl_Task(a0),d0
    bra.b .port
.nolock
    movea.l $4.w,a0
    movea.l ThisTask(a0),a0
    move.l pr_FileSystemTask(a0),d0
.port
    beq.b .done
    movea.l d0,a4
    move.l d0,d1
    move.l #ACTION_EXAMINE_ALL,d2
    movem.l EXA_LOCK(a5),d3-d7
    jsr _LVODoPkt(a6)
    tst.l d0
    bne.b .done
    jsr _LVOIoErr(a6)
    cmpi.l #ERROR_ACTION_NOT_KNOWN,d0
    bne.b .report
    bsr.b exa_list
    bne.b .done
    jsr _LVOIoErr(a6)
;The handler's port as the device, so that a requester for a missing disk asks that handler about it.
.report
    move.l d0,d1
    moveq.l #REPORT_LOCK,d2
    move.l EXA_LOCK(a5),d3
    move.l a4,d4
    jsr _LVOErrorReport(a6)
    tst.l d0
    beq.b .again
    moveq.l #0,d0
.done
    movem.l (sp)+,d1-d7/a2-a6
    tst.l d0
    rts
;The listing by Examine() and ExNext(), a5 = exa_exall's frame, a6 = DOSBase; d0 = -1 when an entry waits for the next call, else 0 with IoErr() set; flags from d0.
;Between calls eac_LastKey holds its FileInfoBlock, which holds the entry that did not fit: only a call that returns -1 leaves it there.
exa_list:
    movem.l EXA_BUFFER(a5),d4-d7
    suba.l a3,a3
    movea.l d7,a0
    clr.l eac_Entries(a0)
    move.l eac_LastKey(a0),d0
    movea.l d0,a2
    bne.b .entry
    moveq.l #DOS_FIB,d1
    moveq.l #0,d2
    jsr _LVOAllocDosObject(a6)
    tst.l d0
    beq.b .out
    movea.l d0,a2
    movea.l d7,a0
    move.l d0,eac_LastKey(a0)
    move.l EXA_LOCK(a5),d1
    move.l a2,d2
    jsr _LVOExamine(a6)
    tst.l d0
    beq.b .failed
    move.l #ERROR_OBJECT_WRONG_TYPE,d0
    tst.l fib_DirEntryType(a2)
    bmi.b .fail
    moveq.l #ERROR_BAD_NUMBER,d0
    tst.l d6
    ble.b .fail
    cmp.l exa_maxtype(pc),d6
    bgt.b .fail
.next
    move.l EXA_LOCK(a5),d1
    move.l a2,d2
    jsr _LVOExNext(a6)
    tst.l d0
    beq.b .failed
.entry
    lea.l exa_fixed(pc),a0
    moveq.l #0,d3
    move.b -1(a0,d6.w),d3
    movea.l d4,a1
    adda.l d3,a1
    lea.l fib_FileName(a2),a0
    bsr.b exa_size
    add.l d0,d3
    cmpi.w #ED_COMMENT,d6
    blt.b .sized
    lea.l fib_Comment(a2),a0
    bsr.b exa_size
    add.l d0,d3
.sized
    cmp.l d5,d3
    bgt.b .full
    movea.l d4,a0
    clr.l ed_Next(a0)
    cmpi.w #ED_TYPE,d6
    blt.b .name
    move.l fib_DirEntryType(a2),ed_Type(a0)
    cmpi.w #ED_SIZE,d6
    blt.b .name
    move.l fib_Size(a2),ed_Size(a0)
    cmpi.w #ED_PROTECTION,d6
    blt.b .name
    move.l fib_Protection(a2),ed_Prot(a0)
    cmpi.w #ED_DATE,d6
    blt.b .name
    move.l fib_DateStamp(a2),ed_Days(a0)
    move.l fib_DateStamp+4(a2),ed_Mins(a0)
    move.l fib_DateStamp+8(a2),ed_Ticks(a0)
    cmpi.w #ED_COMMENT,d6
    blt.b .name
    cmpi.w #ED_OWNER,d6
    blt.b .comment
    move.w fib_OwnerUID(a2),ed_OwnerUID(a0)
    move.w fib_OwnerGID(a2),ed_OwnerGID(a0)
.comment
    move.l a1,ed_Comment(a0)
    lea.l fib_Comment(a2),a0
    bsr.b exa_copy
    movea.l d4,a0
.name
    move.l a1,ed_Name(a0)
    lea.l fib_FileName(a2),a0
    bsr.b exa_copy
    addq.l #1,d3
    andi.w #-2,d3
    movea.l d7,a0
    move.l eac_MatchString(a0),d1
    beq.b .hook
    movea.l d4,a0
    move.l ed_Name(a0),d2
    jsr _LVOMatchPatternNoCase(a6)
    tst.l d0
    beq.b .next
;Hooks written against dos's own listing may also expect d0 = type, a3 = h_Entry and the a6 ExAll() was called with.
.hook
    movea.l d7,a0
    move.l eac_MatchFunc(a0),d0
    beq.b .take
    movem.l a2-a3,-(sp)
;The type's longword is a copy for this call alone, as a hook may write to it.
    move.l d6,-(sp)
    movea.l sp,a2
    movea.l d0,a0
    movea.l d4,a1
    movea.l h_Entry(a0),a3
    move.l d6,d0
    movea.l EXA_A6(a5),a6
    jsr (a3)
    movea.l exa_dosbase(pc),a6
    addq.l #4,sp
    movem.l (sp)+,a2-a3
    tst.l d0
    beq.b .next
.take
    movea.l d7,a0
    addq.l #1,eac_Entries(a0)
    move.l a3,d0
    beq.b .first
    move.l d4,ed_Next(a3)
.first
    movea.l d4,a3
    add.l d3,d4
    sub.l d3,d5
    bra.b .next
.full
    moveq.l #-1,d0
    rts
.failed
    jsr _LVOIoErr(a6)
.fail
    move.l d0,d3
    moveq.l #DOS_FIB,d1
    move.l a2,d2
    jsr _LVOFreeDosObject(a6)
    movea.l d7,a0
    clr.l eac_LastKey(a0)
    move.l d3,d1
    jsr _LVOSetIoErr(a6)
    moveq.l #0,d0
.out
    rts
;a0 = a string: d0 = its length with the NUL. Changes d0/a0 only.
exa_size:
    moveq.l #0,d0
.count
    addq.l #1,d0
    tst.b (a0)+
    bne.b .count
    rts
;a0 = a string, copied with its NUL to a1, which is left past it.
exa_copy:
    move.b (a0)+,(a1)+
    bne.b exa_copy
    rts
;An entry's fixed part by type from ED_NAME up: it ends where the next type's first field would begin.
exa_fixed:
    dc.b ed_Type,ed_Size,ed_Prot,ed_Days,ed_Comment,ed_OwnerUID,ed_Strings
    even
exa_end:
