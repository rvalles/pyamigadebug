;aga-modes: graphics 39 and 40, and 3.1.4's 45 and 3.2's 47, boot an AA machine as ECS, so bootable games meet the old chips, and leave turning AA on to the startup-sequence.
;Until SetChipRev turns it on, ChipRevBits0 has no AA bits, the display database marks every AA mode not available, and no mode has more than 6 planes.
;agm runs once dos.library is up: a bootblock that takes the machine over never gets there, and bootmenu (pri -50) has applied the early startup menu's chip choice.
;It runs again from C:romfix with romfix already in, so a resident built with NOAGA can still be overruled from the startup-sequence.
;SETCHIPREV_BEST asks for GfxBase->WantChips, which bootmenu lowers to 3 (Enhanced) or 1 (Original) when the menu chose one, on 3.0 to 3.2.2; that boot keeps its choice.
;The menu's choice, which lasts one boot, wins over NOAGA. Best Available leaves no trace by the dos pass: 3.1's bootmenu calls nothing for it, and both unlink and free the menu's resident once applied.
;agb therefore reads the menu's resident at the cold pass, before bootmenu: Best Available turns AA on there, as 3.0's bootmenu itself does.
;Only bootmenu 39's and 40's block is known, so agb leaves a later menu's choice to WantChips.
;An open screen keeps its ECS copper lists until Intuition next remakes it; RemakeDisplay rebuilds them now, as a screen opened under AA is built.
    ifnd _LVOFindResident
_LVOFindResident equ -96
    endc
    ifnd _LVOSetChipRev
_LVOSetChipRev equ -888
    endc
    ifnd _LVORemakeDisplay
_LVORemakeDisplay equ -384
    endc
AGM_CHIPREV equ 236
AGM_WANTCHIPS equ 453
AGM_FIRSTSCREEN equ 60
;The menu's chip set, 2 for Best Available: a long at +94 of its block, which starts 8 before the RomTag.
AGM_MENUCHIPS equ 94-8
AGM_MENUBEST equ 2
;AA_ALICE and AA_LISA; AA_MLISA (bit 4) is set by graphics' init when Denise is a Lisa.
AGM_AA equ $0c
AGM_LISA equ 4
AGM_RTVERSION equ 11
agm_pass equ PASS_DOS|PASS_AGAIN|PASS_DOS41
agb_pass equ PASS_COLD|PASS_COLD41
agm_name:
    dc.b "graphics AA chip set",0
agb_name:
    dc.b "graphics AA chip set, as the early startup menu chose",0
agm_gfxname:
    dc.b "graphics.library",0
agm_intname:
    dc.b "intuition.library",0
agm_menuname:
    dc.b "Amiga Early Startup Control",0
agm_bootmenu:
    dc.b "bootmenu",0
    even
;a0 = graphics when d0 = FX_INSTALLED (Z set): AA is on this machine and not on yet; FX_ON when it is on already.
agm_aa:
    lea.l agm_gfxname(pc),a1
    bsr rf_findlib
    beq.b .absent
    move.l #39<<16,d0
    move.l #(47<<16)|$ffff,d1
    bsr rf_window
    bne.b .done
    btst.b #AGM_LISA,AGM_CHIPREV(a0)
    beq.b .absent
    moveq.l #AGM_AA,d1
    and.b AGM_CHIPREV(a0),d1
    cmpi.b #AGM_AA,d1
    beq.b .on
    moveq.l #FX_INSTALLED,d0
.done
    rts
.absent
    moveq.l #FX_ABSENT,d0
    rts
.on
    moveq.l #FX_ON,d0
    rts
agm_gate:
    bsr.b agm_aa
    bne.b .done
    moveq.l #AGM_AA,d1
    and.b AGM_WANTCHIPS(a0),d1
    cmpi.b #AGM_AA,d1
    bne.b .absent
    bsr rf_options
    btst.l #RFB_NOAGA,d0
    bne.b .absent
    moveq.l #FX_INSTALLED,d0
.done
    rts
.absent
    moveq.l #FX_ABSENT,d0
    rts
agb_gate:
    bsr.b agm_aa
    beq.b .off
;AA on already leaves the menu's choice nothing to do, and agm says so.
    moveq.l #FX_ON,d1
    cmp.l d1,d0
    beq.b .absent
    rts
.off
    lea.l agm_bootmenu(pc),a1
    jsr _LVOFindResident(a6)
    tst.l d0
    beq.b .absent
    movea.l d0,a0
    move.b AGM_RTVERSION(a0),d1
    subi.b #39,d1
    cmpi.b #1,d1
    bls.b .known
    moveq.l #FX_OTHERROM,d0
    rts
.known
    lea.l agm_menuname(pc),a1
    jsr _LVOFindResident(a6)
    tst.l d0
    beq.b .absent
    movea.l d0,a0
    moveq.l #AGM_MENUBEST,d1
    cmp.l AGM_MENUCHIPS(a0),d1
    bne.b .absent
    moveq.l #FX_INSTALLED,d0
.done
    rts
.absent
    moveq.l #FX_ABSENT,d0
    rts
agb_install:
agm_install:
    lea.l agm_gfxname(pc),a1
    bsr rf_findlib
    move.l a6,-(sp)
    movea.l a0,a6
    moveq.l #-1,d0
    jsr _LVOSetChipRev(a6)
    movea.l (sp),a6
    lea.l agm_intname(pc),a1
    bsr rf_findlib
    beq.b .done
    tst.l AGM_FIRSTSCREEN(a0)
    beq.b .done
    movea.l a0,a6
    jsr _LVORemakeDisplay(a6)
.done
    movea.l (sp)+,a6
    moveq.l #FX_INSTALLED,d0
    rts
