COLOR00 equ $dff180
DMACON equ $dff096
CIAAPRA equ $bfe001
SERDATR equ $dff018
POTINP equ $dff016
_LVOFindResident equ -96
_LVODebug equ -114
_LVODisable equ -120
_LVOEnable equ -126
VPOSR equ $dff004
_LVOAllocMem = -198
_LVOOldOpenLibrary equ -408
_LVOCloseLibrary equ -414
_LVODoIO equ -456
_LVOAddIntServer equ -168
_LVOLoadView equ -222
_LVOWaitTOF equ -270
rt_Init equ 22
io_Command equ $1c
io_Length equ $24
TD_MOTOR equ 9
MEMF_PUBLIC equ 1
NT_INTERRUPT equ 2
ln_Type equ 8
ln_Pri equ 9
ln_Name equ 10
is_Data equ 14
is_Code equ 18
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
    move.w #$0FD8,COLOR00 ;color to orange. It should never be seen.
    move.l a1,-(sp) ;ioreq backup, as there it should survive calls.
    lea.l graphicsname,a1
    jsr _LVOOldOpenLibrary(a6)
    tst.l d0
    beq.b .nographicslib
    movea.l d0,a6
    movea.l #0,a1
    jsr _LVOLoadView(a6) ;as kick wb floppy prompt leaves a view set.
    jsr _LVOWaitTOF(a6) ;twice: LoadView only queues it, and gfx double-buffers copper lists, so
    jsr _LVOWaitTOF(a6) ;the old list would keep repainting COLOR00 over ours for two more frames.
    movea.l a6,a1
    movea.l $4,a6
    jsr _LVOCloseLibrary(a6)
.nographicslib
    jsr _LVODisable(a6) ;else the vblank handler switches the copper straight back on
    move.w #$0180,DMACON ;a null view still runs gfx's copinit, which rewrites COLOR00 every frame
    btst #6,CIAAPRA
    beq normalboot ;left mouse button always boot normally
    bset #1,CIAAPRA ;filter off
    btst #14,SERDATR ;RBF
    bne dodebug ;if serial input, debug
    btst #2,POTINP ;DATLY
    beq dodebug ;right mouse always debug
    move.l #22, d0
    move.l #MEMF_PUBLIC, d1
    jsr _LVOAllocMem(a6) ;get ram for Interrupt structure.
    movea.l d0, a1
    move.b #NT_INTERRUPT, ln_Type(a1)
    move.b #0, ln_Pri(a1)
    move.l #0, ln_Name(a1)
    move.l #0, is_Data(a1)
    lea.l _LVODebug(a6), a0
    move.l a0, is_Code(a1)
    move.l #15, d0 ;Level7 (NMI)
    jsr _LVOAddIntServer(a6)
normalboot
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
.nohold
    move.w #$8180,DMACON ;copper and bitplanes back on, so the boot's own display works from here
    jsr _LVOEnable(a6)
    lea.l expansionname(pc),a1
    jsr _LVOOldOpenLibrary(a6)
    tst.l d0
    beq.b .noexpansionlib
    movea.l d0,a1
    jsr _LVOCloseLibrary(a6)
.noexpansionlib
    lea.l dosname(pc),a1
    jsr _LVOFindResident(a6)
    tst.l d0
    bne good ;if d0 != 0 that's good
    move.w #$0F0F,COLOR00 ;color for this odd situation
    sub.l #1,d0 ;return bad
    move.l (sp)+,a1 ;restore ioreq, stack must balance before returning to strap
    rts
expansionname:
    dc.b "expansion.library",0
dosname:
    dc.b "dos.library",0
graphicsname:
    dc.b "graphics.library",0
    even
good:
    move.l d0,a0 ;a0 = romtag for dos.library
    move.l rt_Init(a0),a0
    clr.l d0 ;return good
    move.l (sp)+,a1 ;compatibility with early ks. They need a1=ioreq.
    move.w #$024D,COLOR00 ;set color to show this custom bootblock is booting
    rts
dodebug:
    move.l (sp),a1 ;peek ioreq (needed for i/o), leave it on the stack for later
    move.w #TD_MOTOR,io_Command(a1)
    clr.l io_Length(a1)
    jsr _LVODoIO(a6) ;turn boot drive motor off
    move.w #$00F0,COLOR00 ;green screen before calling debug
    jsr _LVODebug(a6)
    move.w #$0F00,COLOR00 ;red screen when returning from debug
    bra normalboot ;Debug() returned on its own (e.g. SAD connection timeout) -- continue booting normally instead of returning garbage to strap.
.banner
    dc.b "bootblock_optdebug", 10
    dc.b "Exec->Debug() on serial input or right mouse button held.",10
    dc.b "Hold left mouse button to always boot normally.",10
    dc.b "Disables audio filter and installs debug() as NMI server unless LMB held.",10
    dc.b "*** Bundled with amigaXfer.",10
    dc.b "(C) 2026 Roc Valles Domenech",10
    dc.b "https://www.rvalles.net",0
