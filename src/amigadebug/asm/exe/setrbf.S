    include "stublayout.i"
;Installs a serial-triggered debugger entry and EXITS, in the manner of setnmi and settrap: the command sets something up and gets out of the way, leaving the shell free.
;What it leaves behind: a Paula RBF interrupt handler and a sleeping high-priority Process. On the magic byte the handler signals the Process, which calls Debug() and goes back to sleep, so AmigaOS runs normally either side of a debugger entry -- no NMI, no reset, no extra hardware.
;The entry is from a Process, so dos.library works there, as it does not from exec's idle loop or a device's task.
;The host can point RBF_OFF_ENTRY at code of its own, the call proxy, called in Debug()'s place with RBF_OFF_ENTRYDATA in a1; it keeps d2-d7/a2-a6, and a non-zero d0 back asks for Debug() after it.
;VBR is held in RBF_OFF_VBR across Debug() and put back after it where the debugger left it at 0, as a ROM-Wack entry does on 1.3 and 2.04; vbrhold's snapshot sits just past the payload, in the block but not in the file.
;EVERYTHING THAT OUTLIVES THIS COMMAND LIVES IN ONE AllocMem'd BLOCK: handler code, Process code, the Interrupt struct, its data, and BOTH strings. Nothing may point into this command's segment, which dos frees on exit.
;The owner name matters as much as the code: AllocMiscResource keeps the POINTER, so a name left in our hunk would dangle.
;The block doubles as the Process's seglist. A segment is a longword size at BPTR-4, a next-segment BPTR at BPTR, and code after it, so base+0 is the size, base+4 the null link, and base+8 the code CreateProc starts at.
;The copied payload is position independent -- pc-relative throughout, with only absolute custom-chip registers -- so it runs correctly from wherever AllocMem puts it.
;THE PROCESS INITIALISES ITSELF: it finds its task, allocates its signal, fills in the Interrupt struct and only then installs the vector, so no byte can arrive before there is a signal to raise.
;WHY IT RE-ARMS RBF AFTER EVERY Debug(): ROM-Wack disables RBF on entry and its restore cannot undo that, INTENAR reading bit 15 as 0 so the saved word is a second CLEAR. Without this the first entry would be the last.
;A failure answers ERROR, which stops a script at the default FailAt, with the reason in Result2 for Why: object not found (no misc.resource), object in use (the port already owned), no free store (no memory, or CreateProc refused), invalid resident library (no dos.library).
_LVODebug equ -114
_LVOSetIntVector equ -162
_LVOAllocMem equ -198
_LVOFreeMem equ -210
_LVOFindTask equ -294
_LVOWait equ -318
_LVOSignal equ -324
_LVOAllocSignal equ -330
_LVOCloseLibrary equ -414
_LVOOpenResource equ -498
_LVOOpenLibrary equ -552
_LVOAllocMiscResource equ -6 ;misc.resource, not exec: d0 = unit, a1 = our name (a0 under AROS)
_LVOFreeMiscResource equ -12
_LVOCreateProc equ -138 ;dos.library: d1 name, d2 priority, d3 seglist BPTR, d4 stack
MR_SERIALPORT equ 0 ;Paula's registers. MR_SERIALBITS is the CIA side and we never touch it.
MEMF_PUBLIC equ 1
MEMF_CLEAR equ $10000
INTB_RBF equ 11
INTENA equ $dff09a
INTREQ equ $dff09c
SERDATR equ $dff018
SERPER equ $dff032
ROMSERPER equ 372 ;9600, as ROM-Wack's and Commodore SAD's entries program it
AROSSERPER equ 30 ;115200, as AROS's DebugInit programs it once at boot and its SAD never again
LIB_VERSION equ 20
AROSEXEC equ 50
INTF_RBF equ $0800
INTF_SETRBF equ $8800
MAGIC equ $ED
NT_INTERRUPT equ 2
PROCPRI equ 5 ;above normal, so the entry is prompt rather than queued behind whatever was running
PROCSTACK equ 4096
SEGOFF equ 8 ;size longword, then the null next-segment link, then the code
ThisTask equ 276
pr_Result2 equ 148
RETURN_ERROR equ 10
ERROR_NO_FREE_STORE equ 103
ERROR_INVALID_RESIDENT_LIBRARY equ 122
ERROR_OBJECT_IN_USE equ 202
ERROR_OBJECT_NOT_FOUND equ 205
start:
    movea.l $4.w,a6
    move.l #BLOCKSIZE,d0
    move.l #MEMF_PUBLIC|MEMF_CLEAR,d1
    jsr _LVOAllocMem(a6)
    tst.l d0
    beq .nomem
    movea.l d0,a3
    move.l #BLOCKSIZE,(a3) ;the size a segment carries ahead of itself
    lea.l SEGOFF(a3),a1
    lea.l payload(pc),a0
    move.w #PAYLOADLEN-1,d0
.copy
    move.b (a0)+,(a1)+
    dbra d0,.copy
    lea.l SEGOFF+DATAOFF(a3),a0
    move.l a3,RBF_OFF_BLOCK(a0)
    move.l #BLOCKSIZE,RBF_OFF_SIZE(a0) ;recorded rather than recomputed: the data area sits inside the block, and unsetrbf reaches it from the vector alone
    bsr cacheclear
    lea.l miscname(pc),a1
    jsr _LVOOpenResource(a6)
    tst.l d0
    beq .nores
    movea.l d0,a5
    movea.l a5,a6
    moveq.l #MR_SERIALPORT,d0
    lea.l SEGOFF+OWNEROFF(a3),a1 ;the copy, not ours: misc.resource keeps this pointer for as long as it is claimed
    movea.l a1,a0 ;AROS's misc.resource takes the name in a0, Commodore's in a1
    jsr _LVOAllocMiscResource(a6)
    movea.l $4.w,a6
    tst.l d0
    bne .owned
    move.w #ROMSERPER,d0 ;the port is ours now: the entry debugger's rate, which the host wakes at, whatever program set it last
    cmpi.w #AROSEXEC,LIB_VERSION(a6)
    blo.b .rated
    moveq.l #AROSSERPER,d0
.rated
    move.w d0,SERPER
    lea.l dosname(pc),a1
    moveq.l #0,d0
    jsr _LVOOpenLibrary(a6)
    tst.l d0
    beq .nodos
    movea.l d0,a4
    movea.l a4,a6
    lea.l SEGOFF+PROCOFF(a3),a0
    move.l a0,d1
    moveq.l #PROCPRI,d2
    move.l a3,d3
    addq.l #4,d3
    lsr.l #2,d3 ;the seglist BPTR, which points at the null link rather than the code
    move.l #PROCSTACK,d4
    jsr _LVOCreateProc(a6)
    move.l d0,d5
    movea.l $4.w,a6
    movea.l a4,a1
    jsr _LVOCloseLibrary(a6)
    tst.l d5
    beq .noproc
    moveq.l #0,d0
    rts
.noproc
    move.l #ERROR_NO_FREE_STORE,d7
    bra.b .release
.nodos
    move.l #ERROR_INVALID_RESIDENT_LIBRARY,d7
.release
    movea.l a5,a6
    moveq.l #MR_SERIALPORT,d0
    jsr _LVOFreeMiscResource(a6)
    movea.l $4.w,a6
    bra.b .freeblock
.owned
    move.l #ERROR_OBJECT_IN_USE,d7
    bra.b .freeblock
.nores
    move.l #ERROR_OBJECT_NOT_FOUND,d7
.freeblock
    movea.l a3,a1
    move.l #BLOCKSIZE,d0
    jsr _LVOFreeMem(a6) ;nothing was installed on any of these paths, so giving it all back is safe and leaves the machine exactly as found
.failed
    movea.l ThisTask(a6),a0
    move.l d7,pr_Result2(a0)
    moveq.l #RETURN_ERROR,d0
    rts
.nomem
    move.l #ERROR_NO_FREE_STORE,d7
    bra.b .failed
    include "cacheclear.i"
miscname:
    dc.b "misc.resource",0
dosname:
    dc.b "dos.library",0
    even
;--- everything below is copied into the AllocMem'd block and runs from there ---
payload:
;CreateProc enters here. It runs for the life of the machine, so nothing it needs may live outside the block.
    movea.l $4.w,a6
    lea.l pintdata(pc),a2
    lea.l pintstruct(pc),a4
    suba.l a1,a1
    jsr _LVOFindTask(a6)
    move.l d0,RBF_OFF_TASK(a2)
    moveq.l #-1,d0
    jsr _LVOAllocSignal(a6)
    cmpi.l #-1,d0
    beq.b .giveup ;no signal means no way to be woken, so install nothing rather than a handler that shouts into a void
    moveq.l #1,d6
    lsl.l d0,d6
    move.l d6,RBF_OFF_MASK(a2)
    move.b #NT_INTERRUPT,8(a4)
    lea.l pintname(pc),a0
    move.l a0,10(a4)
    move.l a2,14(a4)
    lea.l phandler(pc),a0
    move.l a0,18(a4)
    moveq.l #INTB_RBF,d0
    movea.l a4,a1
    jsr _LVOSetIntVector(a6) ;RBF is a single-handler vector, not one of the five server chains, so this replaces serial.device's -- ours to do, having taken the resource
    move.l d0,RBF_OFF_ORIG(a2) ;what it displaced, kept so unsetrbf can put it back. Saved before RBF is armed, so nothing can fire between the two.
.arm
    move.w #INTF_SETRBF,INTENA
    move.l d6,d0
    jsr _LVOWait(a6)
    move.w #INTF_RBF,INTENA ;AROS's SAD polls the port from this task at IPL 0, and an armed handler would take its bytes
    move.l RBF_OFF_ENTRY(a2),d0
    beq.b .debug
    movea.l d0,a0
    movea.l RBF_OFF_ENTRYDATA(a2),a1
    jsr (a0)
    tst.l d0
    beq.b .arm
.debug
    lea.l payloadend(pc),a0
    bsr vbrhold
    move.l d0,RBF_OFF_VBR(a2)
    move.w #INTF_RBF,INTREQ ;A byte still pending makes the ROM's RawPutChar treat it as a break-in and re-enter from inside its own banner
    jsr _LVODebug(a6)
    move.l RBF_OFF_VBR(a2),d0
    lea.l payloadend(pc),a0
    bsr vbrrestore
    clr.l RBF_OFF_VBR(a2)
    bra.b .arm
.giveup
    moveq.l #0,d0
    rts
;Entered with a1 = is_Data and a6 = SysBase; d0/d1/a0/a1/a5/a6 are scratch and the rest must be given back.
;It must clear INTREQ itself -- reading SERDATR does not -- and missing that gives a permanent level-5 storm.
phandler:
    movea.l a1,a0
    movea.l $4.w,a6
    move.w SERDATR,d1
    move.w #INTF_RBF,INTREQ
    cmpi.b #MAGIC,d1
    bne.b .notours ;every other byte is dropped on purpose: we own the port, so there is nobody to hand it to
    movea.l RBF_OFF_TASK(a0),a1
    move.l RBF_OFF_MASK(a0),d0
    jsr _LVOSignal(a6) ;Signal, not PutMsg: one call, no port, and it cannot Wait
.notours
    rts ;RTS, never RTE. Exec's dispatcher does the RTE.
    include "vbrhold.i"
pintname:
    dc.b "setrbf RBF",0
ownername:
    dc.b "amigadebug setrbf",0
procname:
    dc.b "setrbf",0
    even
pintstruct:
    dcb.b 22,0 ;is_Node 14, is_Data 4, is_Code 4
pintdata:
    dc.l RBF_MAGIC ;leads the area, so checkrbf and unsetrbf identify us from is_Data alone
    dc.l 0 ;RBF_OFF_TASK, filled in by the daemon
    dc.l 0 ;RBF_OFF_MASK
    dc.l 0 ;RBF_OFF_ORIG
    dc.l 0 ;RBF_OFF_BLOCK, filled in by the installer
    dc.l 0 ;RBF_OFF_SIZE
    dc.l 0 ;RBF_OFF_ENTRY, written by the host
    dc.l 0 ;RBF_OFF_ENTRYDATA
    dc.l 0 ;RBF_OFF_VBR, set only while the daemon is in Debug()
payloadend:
PAYLOADLEN equ payloadend-payload
BLOCKSIZE equ SEGOFF+PAYLOADLEN+VBRHOLDSIZE
DATAOFF equ pintdata-payload
OWNEROFF equ ownername-payload
PROCOFF equ procname-payload
