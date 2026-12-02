;graphics 37.35 and 37.41: FindDisplayInfo of an ID with no record unpacks that monitor's records from the ROM's own data (monitors 1 to 4: NTSC, PAL, multiscan, A2024), present or not.
;For A2024 and multiscan, FindDisplayInfo then hands out handles, GetDisplayInfoData answers with Mspc 0, and NextDisplayInfo lists the modes, where the autodocs and 40.63 give 0, 0 and no entry.
;NTSC and PAL keep the ROM's answers whether or not their monitor is loaded: 40.63 unpacks them the same way.
;OpenMonitor already answers 0 and ModeNotAvailable sets DI_AVAIL_NOMONITOR for those, so only the other three get wrappers.
;A2024 or multiscan is absent when its monitor record's MonitorInfo names no MonitorSpec, the test the ROM clears DI_AVAIL_NOMONITOR by.
;The unpack stays: Workbench 2.04's AddMonitor needs it before adding its MonitorSpec, then walks the modes naming the spec in each.
;So while some MonitorSpec on GfxBase->MonitorList is named by no record, an install is under way and every answer is the ROM's.
    ifnd _LVOFindDisplayInfo
_LVOFindDisplayInfo equ -726
    endc
    ifnd _LVONextDisplayInfo
_LVONextDisplayInfo equ -732
    endc
    ifnd _LVOGetDisplayInfoData
_LVOGetDisplayInfoData equ -756
    endc
MDB_MONITORLIST equ 384
MDB_DATABASE equ 406
MDB_DTAG_MNTR equ $80002000
mdb_pass equ PASS_COLD
mdb_name:
    dc.b "graphics display database for absent monitors",0
mdb_gfxname:
    dc.b "graphics.library",0
    even
;Each signature leaves out the absolute operands, which differ between builds of one version.
;The stub of FindDisplayInfo and NextDisplayInfo, and GetDisplayInfoData's.
mdb_stubsig:
    dc.w 0,4,8,4,0,0
    dc.l $c7b43222
mdb_gdidsig:
    dc.w 0,12,16,6,0,0
    dc.l $3f6c1695
;Each form of FindDisplayInfo: its body's signature, where in the body the lookup's and the unpack's addresses are, and the unpack's compare against its bound of 4.
mdb_forms:
    dc.w mdb_body35-mdb_forms,$2a,$b2,$b081
    dc.w mdb_body41-mdb_forms,$2e,$ee,$b084
    dc.w 0
;37.35's body up to its retry, 204 bytes: the database at GfxBase+406, its monitor list at +8, and the unpack of any monitor without a record.
mdb_body35:
    dc.w 0,$a,$e,$1c,$2e,8,$3a,$32,$70,$14,$88,$12,$9e,$14,$b6,4,$be,6,$c8,4,0,0
    dc.l $26cf77e5
;37.41's, 262 bytes, restructured: it also looks the mode record up, but still unpacks any monitor without a record.
mdb_body41:
    dc.w 0,$e,$12,$1c,$32,$1e,$54,$c,$64,$42,$aa,$14,$c2,$14,$da,$14,$f2,2,$f8,6,$102,4,0,0
    dc.l $e111dcd9
;The record lookup both call, 70 bytes: next at +0, the key word at +18.
mdb_looksig:
    dc.w 0,$16,$1a,$20,$3e,8,0,0
    dc.l $4145f45a
;a2 = graphics: Z set when the three vectors are the ROM's and FindDisplayInfo is one of the faulty forms. Uses a3/a4.
mdb_chk:
    movea.l a2,a0
    move.w #_LVOFindDisplayInfo,d0
    bsr rf_target
    beq.b .bad
    movea.l a0,a3
    lea.l mdb_stubsig(pc),a1
    bsr rf_sig
    bne.b .bad
    movea.l 4(a3),a3
    lea.l mdb_forms(pc),a4
.form
    move.w (a4),d0
    beq.b .bad
    lea.l mdb_forms(pc),a1
    adda.w d0,a1
    movea.l a3,a0
    bsr rf_sig
    beq.b .body
    addq.l #8,a4
    bra.b .form
.body
    move.w 2(a4),d0
    movea.l 0(a3,d0.w),a0
    lea.l mdb_looksig(pc),a1
    bsr rf_sig
    bne.b .bad
    move.w 4(a4),d0
    movea.l 0(a3,d0.w),a0
    cmpi.w #$7004,$1c(a0)
    bne.b .bad
    move.w 6(a4),d0
    cmp.w $1e(a0),d0
    bne.b .bad
    cmpi.w #$6c04,$20(a0)
    bne.b .bad
    movea.l a2,a0
    move.w #_LVONextDisplayInfo,d0
    bsr rf_target
    beq.b .bad
    lea.l mdb_stubsig(pc),a1
    bsr rf_sig
    bne.b .bad
    movea.l a2,a0
    move.w #_LVOGetDisplayInfoData,d0
    bsr rf_target
    beq.b .bad
    lea.l mdb_gdidsig(pc),a1
    bra rf_sig
.bad
    moveq.l #1,d0
    rts
mdb_gate:
    lea.l mdb_gfxname(pc),a1
    bsr rf_findlib
    beq.b .absent
    movea.l d0,a2
    move.l #(37<<16)|35,d0
    move.l #(37<<16)|41,d1
    bsr rf_window
    bne.b .done
    bsr.b mdb_chk
    bne.b .notfaulty
    moveq.l #FX_INSTALLED,d0
.done
    rts
.absent
    moveq.l #FX_ABSENT,d0
    rts
.notfaulty
    moveq.l #FX_NOTFAULTY,d0
    rts
mdb_install:
    lea.l mdb_gfxname(pc),a1
    bsr rf_findlib
    movea.l d0,a2
    lea.l mdb_tmpl(pc),a0
    move.l #mdb_tmplend-mdb_tmpl,d0
    bsr rf_copy
    beq.b .nomem
    movea.l a0,a3
    lea.l mdb_vectors(pc),a4
    moveq.l #2,d2
.vector
    move.w (a4)+,d3
    movea.l a2,a0
    move.w d3,d0
    bsr rf_target
    move.w (a4)+,d1
    move.l d0,0(a3,d1.w)
    move.w (a4)+,d1
    lea.l 0(a3,d1.w),a0
    move.l a0,d0
    movea.l a2,a1
    movea.w d3,a0
    jsr _LVOSetFunction(a6)
    dbra d2,.vector
    moveq.l #FX_INSTALLED,d0
    rts
.nomem
    moveq.l #FX_NOMEM,d0
    rts
;Each vector: its LVO, where the copy keeps the old one, and where its wrapper is in the copy.
mdb_vectors:
    dc.w _LVOFindDisplayInfo,mdb_oldfind-mdb_tmpl,mdb_find-mdb_tmpl
    dc.w _LVONextDisplayInfo,mdb_oldnext-mdb_tmpl,mdb_next-mdb_tmpl
    dc.w _LVOGetDisplayInfoData,mdb_oldgdid-mdb_tmpl,mdb_gdid-mdb_tmpl
;What is copied out: the old vectors, then the wrappers, which reach them pc-relative.
mdb_tmpl:
mdb_oldfind:
    dc.l 0
mdb_oldnext:
    dc.l 0
mdb_oldgdid:
    dc.l 0
;d0 = ID, a6 = GfxBase, as the ROM routine needs: its answer, or 0 for an absent monitor's mode. Only d0 differs from what the ROM leaves.
mdb_find:
    move.l d0,-(sp)
    pea.l .back(pc)
    move.l mdb_oldfind(pc),-(sp)
    rts
.back
    tst.l d0
    beq.b .out
    movem.l d0-d1/a0-a1,-(sp)
    move.l 16(sp),d0
    bsr.b mdb_absentid
    movem.l (sp)+,d0-d1/a0-a1
    beq.b .out
    moveq.l #0,d0
.out
    addq.l #4,sp
    tst.l d0
    rts
;d0 = the last ID: the next one the ROM gives whose monitor is not absent, or INVALID_ID.
mdb_next:
    pea.l .back(pc)
    move.l mdb_oldnext(pc),-(sp)
    rts
.back
    cmpi.l #-1,d0
    beq.b .out
    movem.l d0-d1/a0-a1,-(sp)
    bsr.b mdb_absentid
    movem.l (sp)+,d0-d1/a0-a1
    bne.b mdb_next
.out
    tst.l d0
    rts
;a0 = handle or 0, a1 = buffer, d0 = size, d1 = tag, d2 = ID: 0 with the buffer untouched for an absent monitor's mode, else straight to the ROM.
mdb_gdid:
    movem.l d0-d1/a0-a1,-(sp)
    move.l a0,d0
    beq.b .id
;The handle's monitor record, which the ROM also takes the MonitorInfo chunk from.
    movea.l 12(a0),a0
    bsr.b mdb_absentrec
    bra.b .test
.id
    move.l d2,d0
    bsr.b mdb_absentid
.test
    movem.l (sp)+,d0-d1/a0-a1
    bne.b .absent
    move.l mdb_oldgdid(pc),-(sp)
    rts
.absent
    moveq.l #0,d0
    rts
;d0 = an ID, or a0 = a monitor record; a6 = GfxBase. d0 = 1 (Z clear) when it is multiscan or A2024 and absent, else 0 (Z set). Changes d1/a0/a1.
mdb_absentid:
    swap d0
    suba.l a0,a0
    bra.b mdb_absent
mdb_absentrec:
    move.w 18(a0),d0
mdb_absent:
    move.w d0,d1
    subq.w #3,d1
    cmpi.w #1,d1
    bhi.b .other
    movem.l a2/a6,-(sp)
    movea.l a6,a2
    movea.l 4.w,a6
;Under Forbid, as the ROM's own lookups and its unpack run.
    jsr _LVOForbid(a6)
    move.l a0,d1
    bne.b .have
    movea.l MDB_DATABASE(a2),a0
    movea.l 8(a0),a0
.find
    move.l a0,d1
    beq.b .have
    cmp.w 18(a0),d0
    beq.b .have
    movea.l (a0),a0
    bra.b .find
.have
    bsr.b mdb_bound
    jsr _LVOPermit(a6)
    movem.l (sp)+,a2/a6
    tst.l d0
    rts
.other
    moveq.l #0,d0
    rts
;a0 = a monitor record or 0, a2 = GfxBase: d0 = 0 when it names a MonitorSpec or some MonitorSpec is named by no record, else 1. Changes d1/a0/a1.
mdb_bound:
    move.l a0,d0
    beq.b .unnamed
    bsr.b mdb_mspc
    bne.b .present
.unnamed
    movea.l MDB_MONITORLIST(a2),a1
.spec
    tst.l (a1)
    beq.b .absent
    movea.l MDB_DATABASE(a2),a0
    movea.l 8(a0),a0
.record
    move.l a0,d0
    beq.b .present
    move.l a0,-(sp)
    bsr.b mdb_mspc
    movea.l (sp)+,a0
    cmpa.l d0,a1
    beq.b .named
    movea.l (a0),a0
    bra.b .record
.named
    movea.l (a1),a1
    bra.b .spec
.absent
    moveq.l #1,d0
    rts
.present
    moveq.l #0,d0
    rts
;a0 = a monitor record: d0 = the MonitorSpec its MonitorInfo chunk names, or 0 (Z set). Walks the record's chunks as the ROM does, a tag list from +20. Changes d1/a0.
mdb_mspc:
    lea.l 20(a0),a0
.tag
    move.l (a0),d1
    cmpi.l #MDB_DTAG_MNTR,d1
    beq.b .found
    tst.l d1
    bmi.b .skip
    beq.b .none
    subq.l #1,d1
    beq.b .skip
    subq.l #1,d1
    beq.b .more
    subq.l #1,d1
    bne.b .skip
    move.l 4(a0),d1
    addq.l #1,d1
    lsl.l #3,d1
    adda.l d1,a0
    bra.b .tag
.more
    movea.l 4(a0),a0
    move.l a0,d1
    bne.b .tag
.none
    moveq.l #0,d0
    rts
.skip
    addq.l #8,a0
    bra.b .tag
.found
    move.l 16(a0),d0
    rts
mdb_tmplend:
