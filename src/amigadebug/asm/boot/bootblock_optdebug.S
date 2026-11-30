    include "stublayout.i"
COLOR00 equ $dff180
DMACON equ $dff096
CIAAPRA equ $bfe001
SERDATR equ $dff018
INTREQ equ $dff09c
INTF_RBF equ $0800
NOAROSVBR equ 1 ;vbrhold's AROS zeroing does not fit the 1024 bytes, and VBR is still 0 at a bootblock unless a module moved it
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
rt_Init equ 22
rt_EndSkip equ 6
SCANPAST equ $400
SCANWORDS equ ($2000+SCANPAST)/2
io_Command equ $1c
io_Length equ $24
TD_MOTOR equ 9
MEMF_PUBLIC equ 1
;A call stack for the host to run library calls on from an NMI entry, where the interrupted task's
;own stack cannot be borrowed: the 66 bytes below its USP are its just-saved context.
LN_NAME equ 10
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
    movem.l d2-d7/a2-a6,-(sp) ;strap calls us as a subroutine: these are ours to give back, and 0.7 hangs when d3 is not.
    move.l a1,-(sp) ;ioreq backup, as there it should survive calls. After the movem, so dodebug can peek it at (sp).
;No graphics.library and no LoadView: the DMACON clear below is what actually holds the colour, and opening graphics to null the view changes nothing on 2.04 and leaves 3.x black. Measured 2026-08-17, after the absolute lea that had silently skipped this whole block for years was fixed.
    jsr _LVODisable(a6) ;else the vblank handler switches the copper straight back on
    move.w #$0180,DMACON ;a null view still runs gfx's copinit, which rewrites COLOR00 every frame
    btst #6,CIAAPRA
    bne.b .nolmb
    move.w #$0FFF,COLOR00 ;white: left mouse button seen held in time, always boot normally
    bra normalboot
.nolmb
    bset #1,CIAAPRA ;filter off
    btst #14,SERDATR ;RBF
    bne dodebug ;if serial input, debug
    btst #2,POTINP ;DATLY
    beq dodebug ;right mouse always debug
    bsr getvbr
    movea.l d0,a5
    move.l $7c(a5),d3 ;same setnmi.S mechanism: check if already set up by us first.
    beq.b .nmiscan ;vector is zero, treat like ROM default
    btst #0,d3
    bne.b .nmileave ;odd vector: not ours, and not safe to dereference either
    movea.l d3,a1
    cmp.l #$2f3c5341,(a1) ;SAD's own entry sits in the kickstart, so test for it before the kickstart check
    bne.b .notsadvec
    cmp.w #$44bf,4(a1)
    beq.b .alreadyset
.notsadvec
    cmp.l #NMI_MAGIC,NMI_OFF_MAGIC(a1) ;identify our own stub by its bytes, since AllocMem can put it in 32-bit fast RAM
    beq.b .alreadyset
    move.l LN_NAME(a6),d1 ;exec's own name string is inside the running kickstart, wherever that was mapped
    eor.l d3,d1
    andi.l #KICKMASK,d1
    beq.b .nmiscan ;same 512K region as the kickstart: untouched default
.nmileave
    move.w #$0730,COLOR00 ;brown: vector points at something else, leave it alone
    bra normalboot
.alreadyset
    move.w #$0FF0,COLOR00 ;yellow: already set up
    bra normalboot
.nmiscan
    lea.l execname(pc),a1
    jsr _LVOFindResident(a6)
    tst.l d0
    bne.b .nmiscanok
    move.w #$0808,COLOR00 ;dark magenta: exec.library not found (shouldn't happen)
    bra normalboot
.nmiscanok
    movea.l d0,a0
;The scan starts SCANPAST above exec's rt_EndSkip and walks down SCANWORDS words: 3.0's exec keeps SAD behind its resident, its NMI entry $19A above (39.106 and 39.65), where every other kickstart's entry lies below.
    movea.l rt_EndSkip(a0),a0
    lea.l SCANPAST(a0),a0
    move.l #SCANWORDS-1,d2
.nmiscanloop
    subq.l #2,a0
    cmp.l #$2f3cf1e2,(a0)
    bne.b .nmiscannext
    cmp.w #$d3c4,4(a0)
    beq.b .nmifound
.nmiscannext
    dbra d2,.nmiscanloop
    lea.l SCANWORDS*2(a0),a0 ;the scan walked back exactly SCANWORDS words; retry for SAD's own entry
    move.l #SCANWORDS-1,d2
.sadscanloop
    subq.l #2,a0
    cmp.l #$2f3c5341,(a0)
    bne.b .sadscannext
    cmp.w #$44bf,4(a0)
    beq.b .sadfound
.sadscannext
    dbra d2,.sadscanloop
    move.w #$0088,COLOR00 ;teal: neither debugger's NMI entry was found
    bra normalboot
.sadfound
    move.l a0,d0 ;SAD's entry is complete in itself, so nothing is allocated
    moveq.l #$7c,d1
    bsr vecput
    move.w #$000F,COLOR00 ;blue: pointed at SAD's own NMI entry
    bra normalboot
.nmifound
    movea.l a0,a3
    move.l #NMI_STUBSIZE,d0
    move.l #MEMF_PUBLIC,d1
    jsr _LVOAllocMem(a6)
    tst.l d0
    bne.b .nmiinstall
    move.w #$0864,COLOR00 ;muted orange: alloc failed
    bra normalboot
.nmiinstall
    movea.l d0,a1
    lea.l stub(pc),a0
    move.l #NMI_STUBSIZE-1,d2
.nmicopy
    move.b (a0)+,(a1)+
    dbra d2,.nmicopy
    movea.l d0,a1
    move.l d0,d4
    move.l d0,d2
    add.l #NMI_OFF_COUNT,d2
    move.l d2,NMI_OFF_COUNTOP(a1)
    move.l a3,NMI_OFF_ENTRY(a1)
    move.l d3,NMI_OFF_ORIG(a1)
    move.l #CALLSTACKSIZE,d0
    move.l #MEMF_PUBLIC,d1
    jsr _LVOAllocMem(a6)
    movea.l d4,a1
    tst.l d0
    beq.b .nostack ;the stub is worth installing without one; the host refuses to call instead
    move.l d0,NMI_OFF_STACK(a1)
    move.l #CALLSTACKSIZE,NMI_OFF_STACKSIZE(a1)
.nostack
    move.l d4,d0
    moveq.l #$7c,d1
    bsr vecput
    move.w #$00FF,COLOR00 ;cyan: fresh ROM-Wack NMI stub installed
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
    movem.l (sp)+,d2-d7/a2-a6
    rts
expansionname:
    dc.b "expansion.library",0
dosname:
    dc.b "dos.library",0
execname:
    dc.b "exec.library",0
    even
good:
    move.l d0,a0 ;a0 = romtag for dos.library
    move.l rt_Init(a0),a0
    clr.l d0 ;return good
    move.l (sp)+,a1 ;compatibility with early ks. They need a1=ioreq.
    movem.l (sp)+,d2-d7/a2-a6 ;touches neither d0 nor a0, so the results set just above survive.
    rts
dodebug:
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
    move.w #$0F00,COLOR00 ;red screen when returning from debug
    bra normalboot ;Debug() returned on its own (e.g. SAD connection timeout) -- continue booting normally instead of returning garbage to strap.
.banner
    dc.b "bootblock_optdebug", 10
    dc.b "LMB: boot. Serial/RMB: Debug().",10
    dc.b "Else NMI enters the debugger.",10
    dc.b "Filter off unless LMB.",10
    dc.b "(C) 2026 Roc Valles Domenech",0
    even
;The template copied into the allocated stub, identical to setnmi.S's. Three longwords are patched afterwards; the rest is position independent.
;A saved mask of 7 means the edge arrived while the previous NMI was still being handled, since the CPU raises the mask to 7 when it takes one. Neither debugger lowers it all session, so this catches release bounce too.
;btst and an absolute counter rather than a masked compare and PC-relative: the stub must reach the debugger with every register as the interrupted code left it.
stub:
    btst #0,(sp)
    beq.b stubenter
    btst #1,(sp)
    beq.b stubenter
    btst #2,(sp)
    beq.b stubenter
stubcountop:
    addq.l #1,$deadbeef
    rte
stubenter:
    move.l #$1f,-(sp)
stubentryop:
    jmp $deadbeef
stubmagic:
    dc.l NMI_MAGIC
stuborig:
    dc.l 0
stubcount:
    dc.l 0
stubstack:
    dc.l 0
stubstacksize:
    dc.l 0
stubend:
    include "getvbr.i"
    include "vecput.i"
    include "vbrhold.i"
