;disk-resource-giveunit: disk.resource 33 and 34 (1.2, 1.3) keeps no owner, so GiveUnit frees the disk for any caller, and the next GetUnit is granted while the holder still drives the floppy.
;V36 and later keep the task a grant went to and ignore GiveUnit from any other; the fix wraps the ROM's GetUnit and GiveUnit to do the same, and trackdisk calls both through the vectors.
DGU_GETUNIT equ -18
DGU_GIVEUNIT equ -24
DGU_FLAGS equ 38
DGU_D_GET equ 0
DGU_D_GIVE equ 4
DGU_D_OWNER equ 8
DGU_ANY equ 1
dgu_pass equ PASS_COLD
dgu_name:
    dc.b "disk.resource GiveUnit",0
dgu_resname:
    dc.b "disk.resource",0
    even
;GetUnit whole, 120 bytes: a grant returns the last unit (never 0, the first being -1), a busy disk queues the unit and returns 0.
dgu_getsig:
    dc.w 0,$78,0,0
    dc.l $6b2cd47b
;GiveUnit whole, 84 bytes: no check of the caller before it deselects the drives, clears DRF_ACTIVE and replies the first waiter.
dgu_givesig:
    dc.w 0,$54,0,0
    dc.l $74c12cae
;a2 = disk.resource; Z set when its two vectors reach those two routines.
dgu_sites:
    movea.l a2,a0
    moveq.l #DGU_GETUNIT,d0
    bsr rf_target
    beq.b .no
    lea.l dgu_getsig(pc),a1
    bsr rf_sig
    bne.b .done
    movea.l a2,a0
    moveq.l #DGU_GIVEUNIT,d0
    bsr rf_target
    beq.b .no
    lea.l dgu_givesig(pc),a1
    bra rf_sig
.no
    moveq.l #1,d0
.done
    rts
dgu_gate:
    lea.l dgu_resname(pc),a1
    bsr rf_findres
    beq.b .absent
    movea.l d0,a2
    move.l #33<<16,d0
    move.l #(34<<16)|$ffff,d1
    bsr rf_window
    bne.b .out
    bsr.b dgu_sites
    bne.b .notfaulty
    moveq.l #FX_INSTALLED,d0
.out
    rts
.absent
    moveq.l #FX_ABSENT,d0
    rts
.notfaulty
    moveq.l #FX_NOTFAULTY,d0
    rts
dgu_install:
    lea.l dgu_resname(pc),a1
    bsr rf_findres
    movea.l d0,a2
    lea.l dgu_tmpl(pc),a0
    move.l #dgu_tmplend-dgu_tmpl,d0
    bsr rf_copy
    beq.b .nomem
    movea.l d0,a3
    movea.l a2,a0
    moveq.l #DGU_GETUNIT,d0
    bsr rf_target
    move.l d0,DGU_D_GET(a3)
    movea.l a2,a0
    moveq.l #DGU_GIVEUNIT,d0
    bsr rf_target
    move.l d0,DGU_D_GIVE(a3)
;A disk held now was granted with no owner kept, so the next GiveUnit, whoever makes it, still frees it.
    btst.b #7,DGU_FLAGS(a2)
    beq.b .free
    moveq.l #DGU_ANY,d0
    move.l d0,DGU_D_OWNER(a3)
.free
    bsr rf_cacheclear
    movea.l a2,a1
    movea.w #DGU_GETUNIT,a0
    lea.l dgu_get-dgu_tmpl(a3),a4
    move.l a4,d0
    jsr _LVOSetFunction(a6)
    movea.l a2,a1
    movea.w #DGU_GIVEUNIT,a0
    lea.l dgu_give-dgu_tmpl(a3),a4
    move.l a4,d0
    jsr _LVOSetFunction(a6)
    moveq.l #FX_INSTALLED,d0
    rts
.nomem
    moveq.l #FX_NOMEM,d0
    rts
;Copied out: the ROM's GetUnit and GiveUnit, then the owner (0 when the disk is free, DGU_ANY when its holder is unknown).
dgu_tmpl:
    dc.l 0,0,0
;a1 = the unit, a6 = disk.resource: the grant and its owner in one Disable, so no GiveUnit sees a holder without one; registers end as the ROM's, a0 = ExecBase.
dgu_get:
    movea.l $4.w,a0
    move.w #$4000,$dff09a
    addq.b #1,294(a0)
    movea.l dgu_tmpl+DGU_D_GET(pc),a0
    jsr (a0)
    movea.l $4.w,a0
    tst.l d0
    beq.b .enable
    move.l a1,-(sp)
    lea.l dgu_tmpl+DGU_D_OWNER(pc),a1
    move.l 276(a0),(a1)
    movea.l (sp)+,a1
.enable
    subq.b #1,294(a0)
    bge.b .done
    move.w #$c000,$dff09a
.done
    rts
;a6 = disk.resource: only the owner reaches the ROM's GiveUnit, clearing the owner first, so its own second call is stray too; a stray call does nothing and returns d0 = 0, as V36's.
dgu_give:
    movea.l $4.w,a0
    move.w #$4000,$dff09a
    addq.b #1,294(a0)
    lea.l dgu_tmpl+DGU_D_OWNER(pc),a1
    move.l (a1),d0
    cmp.l 276(a0),d0
    beq.b .owner
    subq.l #DGU_ANY,d0
    bne.b .stray
.owner
    clr.l (a1)
    subq.b #1,294(a0)
    bge.b .give
    move.w #$c000,$dff09a
.give
    movea.l dgu_tmpl+DGU_D_GIVE(pc),a0
    jmp (a0)
.stray
    subq.b #1,294(a0)
    bge.b .done
    move.w #$c000,$dff09a
.done
    moveq.l #0,d0
    rts
dgu_tmplend:
