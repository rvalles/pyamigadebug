COLOR00 equ $dff180
DMACON equ $dff096
CIAAPRA equ $bfe001
SERDATR equ $dff018
INTREQ equ $dff09c
INTF_RBF equ $0800
POTINP equ $dff016
_LVOFindResident equ -96
_LVODebug equ -114
_LVODisable equ -120
_LVOEnable equ -126
VPOSR equ $dff004
_LVOAllocMem equ -198
_LVOFreeMem equ -210
_LVOOldOpenLibrary equ -408
_LVOCloseLibrary equ -414
_LVODoIO equ -456
rt_Version equ 11
rt_Init equ 22
eb_Flags equ 34
EBB_SILENTSTART equ 6
io_Command equ $1c
io_Length equ $24
TD_MOTOR equ 9
header:
    dc.b "DOS"
    dc.b 0 ;fs flags
    dc.l 0 ;checksum
    dc.l 880 ;root block
;bootblock env
;a1 trackdisk ioreq
;a6 execbase
;clobbering non-scratch regs is verified to be bad.
start:
    movem.l d2-d7/a2-a6,-(sp) ;strap calls us as a subroutine: these are ours to give back, and 0.7 hangs when d3 is not.
    move.l a1,-(sp) ;ioreq backup, as there it should survive calls. After the movem, so dodebug can peek it at (sp).
;dos.library 47, 3.2's in ROM or loaded over an older one, needs the silent start a 2.0+ Install's block asks for: without it the first startup-sequence command reads its arguments from the keyboard. Before any Debug(), so the host reads there what the boot will have.
    lea.l dosname(pc),a1
    jsr _LVOFindResident(a6)
    tst.l d0
    beq.b .notaffected
    movea.l d0,a0
    cmpi.b #47,rt_Version(a0)
    bne.b .notaffected
    lea.l expansionname(pc),a1
    jsr _LVOOldOpenLibrary(a6)
    tst.l d0
    beq.b .notaffected
    movea.l d0,a1
    bset #EBB_SILENTSTART,eb_Flags(a1)
    jsr _LVOCloseLibrary(a6)
.notaffected
    btst #6,CIAAPRA
    beq.b .lmb
    bset #1,CIAAPRA ;filter off
    btst #14,SERDATR ;RBF
    bne.b dodebug ;if serial input, debug
    btst #2,POTINP ;DATLY
    beq.b dodebug ;right mouse always debug
    bra boot
.lmb
    bsr blank
    move.w #$0FFF,COLOR00 ;white: left mouse button seen held in time, always boot normally
    bra.b normalboot
dodebug:
    bsr blank
    move.l (sp),a1 ;peek ioreq (needed for i/o), leave it on the stack for later
    move.w #TD_MOTOR,io_Command(a1)
    clr.l io_Length(a1)
    jsr _LVODoIO(a6) ;turn boot drive motor off
    move.w #$00F0,COLOR00 ;green screen before calling debug
;VBR is held across Debug() as vbrhold.i describes, for a module that moved it before the bootblock; the snapshot is allocated, the boot task's stack being the host's calls' too.
    move.l #VBRHOLDSIZE,d0
    moveq #0,d1
    jsr _LVOAllocMem(a6)
    move.l d0,d5
    moveq #0,d6
    tst.l d5
    beq.b .nohold
    movea.l d5,a0
    bsr vbrhold
    move.l d0,d6
.nohold
    move.w #INTF_RBF,INTREQ ;the byte that asked for this entry is still pending, and RawPutChar's own DEL break-in would take it for a second request and re-enter from inside the banner
    jsr _LVODebug(a6)
    move.l d6,d0
    movea.l d5,a0
    bsr vbrrestore
    move.l d5,d0
    beq.b .nosnap
    movea.l d5,a1
    move.l #VBRHOLDSIZE,d0
    jsr _LVOFreeMem(a6)
.nosnap
    move.w #$0F00,COLOR00 ;red screen when returning from debug, then on to boot normally rather than return garbage to strap (Debug() returns on its own, e.g. at SAD's connection timeout)
normalboot:
    moveq #6,d0 ;hold it for six frames, else whatever repaints COLOR00 wipes it before it is seen
.holdframe
    move.l VPOSR,d1
    and.l #$1ff00,d1
    beq.b .holdframe ;still in the vblank we may already be sitting in
.holdwait
    move.l VPOSR,d1
    and.l #$1ff00,d1
    bne.b .holdwait
    subq.l #1,d0
    bne.b .holdframe
    move.w #$8180,DMACON ;copper and bitplanes back on, so the boot's own display works from here
    jsr _LVOEnable(a6)
boot:
    lea.l dosname(pc),a1
    jsr _LVOFindResident(a6)
    tst.l d0
    bne.b good ;if d0 != 0 that's good
    move.w #$0F0F,COLOR00 ;color for this odd situation
    sub.l #1,d0 ;return bad
    move.l (sp)+,a1 ;restore ioreq, stack must balance before returning to strap
    movem.l (sp)+,d2-d7/a2-a6
    rts
good:
    move.l d0,a0 ;a0 = romtag for dos.library
    move.l rt_Init(a0),a0
    clr.l d0 ;return good
    move.l (sp)+,a1 ;compatibility with early ks. They need a1=ioreq.
    movem.l (sp)+,d2-d7/a2-a6 ;touches neither d0 nor a0, so the results set just above survive.
    rts
;No graphics.library and no LoadView: the DMACON clear is what actually holds the colour, and opening graphics to null the view changes nothing on 2.04 and leaves 3.x black. Measured 2026-08-17, after the absolute lea that had silently skipped this whole block for years was fixed.
blank:
    jsr _LVODisable(a6) ;else the vblank handler switches the copper straight back on
    move.w #$0180,DMACON ;a null view still runs gfx's copinit, which rewrites COLOR00 every frame
    rts
expansionname:
    dc.b "expansion.library",0
dosname:
    dc.b "dos.library",0
.banner
    dc.b "bootblock_optdebug", 10
    dc.b "LMB: boot. Serial/RMB: Debug().",10
    dc.b "Filter off unless LMB.",10
    dc.b "(C) 2026 Roc Valles Domenech",0
    even
    include "vbrhold.i"
