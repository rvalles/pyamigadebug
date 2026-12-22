COLOR00 equ $dff180
DMACON equ $dff096
CIAAPRA equ $bfe001
INTREQ equ $dff09c
INTF_RBF equ $0800
VPOSR equ $dff004
_LVOFindResident equ -96
_LVODebug equ -114
_LVODisable equ -120
_LVOEnable equ -126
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
;Where the host leaves its answer while we sit in Debug(). Address 0 is the reset initial-SSP slot, which the CPU only ever fetches under the ROM overlay, so it is free once the OS is up -- the same reason SysBase can live at 4.
;Exec's alert path is the one other user: it leaves 'HELP' here for the next boot, which has taken it back before any bootblock runs.
STRAPCELL equ 0
;'PARK' in d7 at our Debug() tells the host, by registers it already holds, where this may be the park; the load and the call, read back where the entry returns, settle it.
STRAPPARK equ $5041524B
STRAPBOOT equ -1
STRAPQUIET equ -3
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
    move.w #$0FD8,COLOR00 ;orange. It should never be seen.
    movem.l d2-d7/a2-a6,-(sp) ;strap calls us as a subroutine: these are ours to give back, and 0.7 hangs when d3 is not.
    move.l a1,-(sp) ;ioreq backup, after the movem so the motor stop below can peek it at (sp).
    moveq #0,d4 ;no strap target asked for yet. Saved above, so it survives Debug().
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
;VBR is held across each Debug() as vbrhold.i describes, for a module that moved it before the bootblock; the snapshot is allocated, the boot task's stack being the host's calls' too.
    move.l #VBRHOLDSIZE,d0
    moveq #0,d1
    jsr _LVOAllocMem(a6)
    move.l d0,d5
;No graphics.library and no LoadView: the DMACON clear below is what actually holds the colour, and opening graphics to null the view leaves 3.x black.
    jsr _LVODisable(a6) ;else the vblank handler switches the copper straight back on
    move.w #$0180,DMACON ;a null view still runs gfx's copinit, which rewrites COLOR00 every frame
    bset #1,CIAAPRA ;filter off, and unconditionally: this disk is for a machine being debugged, so the dimmed power LED is the cue that the bootblock ran at all
    btst #6,CIAAPRA
    bne.b .nolmb
    move.w #$0DDF,COLOR00 ;blue-white: left mouse button held, skip the debugger entirely
    bra normalboot
.nolmb
    move.l (sp),a1 ;peek ioreq, leave it on the stack for later
    move.w #TD_MOTOR,io_Command(a1)
    clr.l io_Length(a1)
    jsr _LVODoIO(a6) ;turn boot drive motor off, once: re-entry below does not spin it again
dodebug:
    move.w #$07FC,COLOR00 ;blue-green: the first entry. Re-entries come in below and keep their own colour.
.enter
    clr.l STRAPCELL ;every entry starts from a known value, so a stale one cannot be read as an answer
    move.w #INTF_RBF,INTREQ ;a byte still pending is taken by RawPutChar's own DEL break-in for a fresh request, re-entering from inside the banner
    moveq #0,d6
    move.l d5,d0
    beq.b .nohold
    movea.l d5,a0
    bsr vbrhold
    move.l d0,d6
.nohold
    move.l #STRAPPARK,d7 ;nothing between this and the call: the host matches the two as they lie
    jsr _LVODebug(a6)
    move.l d6,d0
    movea.l d5,a0
    bsr vbrrestore
    move.l STRAPCELL,d3
    beq.b .again
    cmp.l #STRAPBOOT,d3
    beq.b .boot
    cmp.l #STRAPQUIET,d3
    beq.b .quietboot
    move.l d3,d4 ;anything else is where the strap should jump instead of into dos.library
    move.w #$0FAF,COLOR00 ;pastel magenta: handing the strap the host's own address
    bra normalboot
.quietboot
    clr.l STRAPCELL ;maybedebug arms on STRAPBOOT alone and nothing later clears the cell, while a running system reads 0 here through every NULL pointer
.boot
    move.w #$0FFA,COLOR00 ;pastel yellow: carry on into an ordinary boot
    bra normalboot
.again
    move.w #$0FAA,COLOR00 ;pastel red: came back with nothing asked for, so go round again
    bra.b .enter ;below the entry colour, so this one stays up for as long as the re-entry lasts
normalboot:
    move.l d5,d0
    beq.b .nosnap
    movea.l d5,a1
    move.l #VBRHOLDSIZE,d0
    jsr _LVOFreeMem(a6)
.nosnap
    bsr holdcolour ;else whatever repaints COLOR00 wipes it before it is seen
    tst.l d4
    bne.b .quiet ;a handover leaves the copper off: the colour stays up, and the payload gets the quiesced machine emuTOS and Linux both start by making for themselves
    move.w #$8180,DMACON ;copper and bitplanes back on, so the boot's own display works from here
.quiet
    jsr _LVOEnable(a6)
    tst.l d4
    bne.b .hostjump
    lea.l dosname(pc),a1
    jsr _LVOFindResident(a6)
    tst.l d0
    beq.b .nodos
    movea.l d0,a0 ;a0 = romtag for dos.library
    move.l rt_Init(a0),a0
    bra.b .exitgood
.hostjump
    movea.l d4,a0 ;the strap jumps here instead, with autoconfig done and dos never started
.exitgood
    clr.l d0 ;return good
    move.l (sp)+,a1 ;compatibility with early ks. They need a1=ioreq.
    movem.l (sp)+,d2-d7/a2-a6 ;touches neither d0 nor a0, so the results set just above survive.
    rts
.nodos
    move.w #$0F0F,COLOR00 ;dos.library not found, which should not happen
    moveq #-1,d0 ;return bad
    move.l (sp)+,a1 ;stack must balance before returning to strap
    movem.l (sp)+,d2-d7/a2-a6
    rts
    include "vbrhold.i"
holdcolour:
    moveq #6,d0 ;six frames, enough to see without being a delay that matters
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
    rts
expansionname:
    dc.b "expansion.library",0
dosname:
    dc.b "dos.library",0
    even
banner:
    dc.b "bootblock_debugstrap", 10
    dc.b "LMB: normal boot, debugger never called.",10
    dc.b "Else: Debug() now, then reads the longword at 0.",10
    dc.b "  0: call Debug() again.",10
    dc.b "  $FFFFFFFF: carry on into a normal boot, leaving it for maybedebug.",10
    dc.b "  $FFFFFFFD: carry on, clearing it so maybedebug does not stop.",10
    dc.b "  anything else: strap jumps there instead of into dos.library.",10
    dc.b "Always disables the audio filter, dimming the power LED.",10
    dc.b "*** Bundled with amigaXfer.",10
    dc.b "(C) 2026 Roc Valles Domenech",10
    dc.b "https://www.rvalles.net",0
    even
