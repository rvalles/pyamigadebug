    include "stublayout.i"
RTC_MATCHWORD equ $4afc
SERPER equ $dff032
SERDAT equ $dff030
SERDATR equ $dff018
ADKCON equ $dff09e
INTREQ equ $dff09c
INTF_RBF equ $0800
VHPOSR equ $dff006
POTGO equ $dff034
POTINP equ $dff016
CIAAPRA equ $bfe001
CIAASDR equ $bfec01
ESCAPEKEY equ $75 ;ESC pressed: its raw $45 as CIA-A's SDR holds it, rotated left a bit and inverted
;Counts in a row, two a frame, that the left button must be held alone, so two buttons pressed together are never taken for one
KICKGUARD_BUTTONFRAMES equ 3
RTF_COLDSTART equ 1
NT_UNKNOWN equ 0
LIB_VERSION equ 20
ChkBase equ 38 ;the complement of ExecBase's address, which a reset checks before it keeps that ExecBase
ColdCapture equ 42
MaxLocMem equ 62
KickMemPtr equ 546
KickTagPtr equ 550
KickCheckSum equ 554
SoftVer equ 34 ;first of the 24 words the ExecBase checksum covers
ChkSum equ 82 ;and where it is stored, just past them
;The ColdCapture guard for modules registered against the ROM in the socket, which have no kick stub and so no escape.
;Exec calls ColdCapture before it reads the Kick triple, so clearing the triple here drops every module before any is reserved or run.
;Exec clears ColdCapture before calling it, so the resident below puts it back on every boot.
;The table leads the code so that editing the body cannot move it, and the host writes it from outside.
start:
    dc.l KICKGUARD_MAGIC
    dc.w 0 ;flags, patched at install
    dc.w 0 ;how the last ColdCapture pass ended
    dc.w 0 ;entries in use, patched at install
    dc.w 0 ;SERPER, patched
    dc.w 0 ;counts, two a frame, the escape window stays open, and never zero
    dc.w 0 ;the escape character, in the low byte
    dc.w 0 ;ColdCapture entries, so an outcome can be attributed to a boot
    dc.w 0 ;the entry whose check failed, counted from 1, or 0
    dc.l 0 ;the first longword of the check that entry gave
    dc.w 0 ;the check, CHECK_FLETCHER or CHECK_CRC32, patched at install
    dc.l 0 ;CRC-32's tables, patched at install when the check is CRC-32
table:
    dcb.b KICKGUARD_ENTRIES*KICKGUARD_ENTRY,0
romtag:
    dc.w RTC_MATCHWORD
    dc.l 0 ;rt_MatchTag, patched: exec only accepts a tag that points at itself
    dc.l 0 ;rt_EndSkip, patched
    dc.b RTF_COLDSTART
    dc.b 1 ;rt_Version
    dc.b NT_UNKNOWN
    dc.b KICKGUARD_PRI ;ahead of every module, so a module that crashes cannot leave the next boot without its escape
    dc.l 0 ;rt_Name, patched
    dc.l 0 ;rt_IdString, patched
    dc.l 0 ;rt_Init, patched
init:
    move.l a2,-(sp)
    lea start(pc),a2
    lea capture(pc),a0
    move.l a0,ColdCapture(a6)
    lea SoftVer(a6),a0
    moveq #23,d1
    moveq #0,d0
.sum
    add.w (a0)+,d0
    dbra d1,.sum
    not.w d0
    move.w d0,ChkSum(a6)
    move.w #KICKGUARD_ARMMARK,d1
    bsr.b sendmark
    move.l (sp)+,a2
    moveq #0,d0
    rts
;Supervisor, on the ROM's own stack, a5 the return into the cold start; exec reads a6 and, on 1.x, the pending alert in d6/d7 afterwards.
capture:
    movem.l d0-d7/a0-a6,-(sp)
    lea start(pc),a2
    addq.w #1,KICKGUARD_OFF_BOOTS(a2)
    move.w #KICKGUARD_ENTERED,KICKGUARD_OFF_PROGRESS(a2)
    clr.w KICKGUARD_OFF_FAILED(a2)
    move.w #$0800,ADKCON ;drop UARTBRK, which the previous system may have left set
    moveq #KICKGUARD_MARK,d1
    bsr.b sendmark
    move.w KICKGUARD_OFF_FRAMES(a2),d2
    bsr.b waitframes
    tst.w d0
    bne.b escaped
    move.w KICKGUARD_OFF_COUNT(a2),d5
    beq.b passed
    lea KICKGUARD_OFF_TABLE(a2),a3
    moveq #0,d6
.entry
    addq.w #1,d6
    movea.l KICKGUARD_ENTRY_BASE(a3),a0
    move.l KICKGUARD_ENTRY_SIZE(a3),d0
    bsr bodycheck
    cmp.l KICKGUARD_ENTRY_CHECK(a3),d0
    bne.b damaged
    cmp.l KICKGUARD_ENTRY_CHECK+4(a3),d1
    bne.b damaged
    lea KICKGUARD_ENTRY(a3),a3
    subq.w #1,d5
    bne.b .entry
passed:
    move.w #KICKGUARD_PASSED,KICKGUARD_OFF_PROGRESS(a2)
    moveq #KICKGUARD_PASSMARK,d1
    bsr.b sendmark
;1.2 and 1.3 rebuild ExecBase, losing the triple, when MaxLocMem is above the limit of the cmpa.l #limit,a3 and bhi at 22(a5); a capture passes them only by returning beyond, to 30(a5), as Commodore's own SetPatch r does.
    cmpi.w #$b7fc,22(a5)
    bne.b out
    cmpi.b #$62,28(a5)
    bne.b out
    move.l MaxLocMem(a6),d0
    cmp.l 24(a5),d0
    bls.b out
;The version test the rejoin also steps over, made here through the ROM's own move.l d16(pc),d0 at 8(a5).
    lea 10(a5),a0
    adda.w (a0),a0
    move.l (a0),d0
    cmp.l LIB_VERSION(a6),d0
    bne.b out
    move.w #KICKGUARD_REJOINED,KICKGUARD_OFF_PROGRESS(a2)
    movem.l (sp)+,d0-d7/a0-a6
    movea.l MaxLocMem(a6),a3
    jmp 30(a5)
damaged:
    move.w d6,KICKGUARD_OFF_FAILED(a2)
    move.l d0,KICKGUARD_OFF_FOUND(a2)
    move.w #KICKGUARD_BADCHECK,KICKGUARD_OFF_PROGRESS(a2)
    moveq #KICKGUARD_CHECKMARK,d1
    bra.b drop
escaped:
    move.w d0,KICKGUARD_OFF_PROGRESS(a2)
    moveq #KICKGUARD_ESCMARK,d1
drop:
    bsr.b sendmark
;All of it, ourselves included, then ExecBase and a reset: a body a program wrote over without allocating it shares the boot with residents as damaged, not all of them ours, and only a cold start drops every one.
;Through a6, the ExecBase the ROM reads the triple back from, and through $4, the one the next reset checks: with ExecBase in fast RAM, 2.x has already pointed $4 at a new one in chip.
    clr.l KickMemPtr(a6)
    clr.l KickTagPtr(a6)
    clr.l KickCheckSum(a6)
    clr.l ChkBase(a6)
    movea.l $4.w,a0
    clr.l ChkBase(a0)
;Into the bare reset just before the socket ROM's start, as the kick stub's escape goes: a restart without one leaves a configured board outside autoconfig space.
    movea.l $f80004,a0 ;a 256K ROM mirrors here too
    subq.l #2,a0
    jmp (a0)
out:
    movem.l (sp)+,d0-d7/a0-a6
    jmp (a5)
;d1 = the byte. Nothing owns the serial port this early, so SERPER is the host's recorded one rather than the ROM's.
sendmark:
    move.w KICKGUARD_OFF_FLAGS(a2),d0
    btst #KICKGUARD_DEBUG,d0
    beq.b .done
    move.w KICKGUARD_OFF_SERPER(a2),SERPER
    and.w #$ff,d1
    or.w #$0100,d1 ;the stop bit an 8-bit byte needs
.wait
    move.w SERDATR,d0
    btst #13,d0
    beq.b .wait
    move.w d1,SERDAT
.done
    rts
;The kick stub's window: d2 = counts in, two a frame, d0 = 0 out when it expired, or the progress code of what stood us aside.
;Only the escape character counts; any other byte is cleared and ignored, as the kick stub does.
;The left button counts only with the right one up: both held through a reset is how 3.x's early startup menu is asked for.
;ESC counts as the press CIA-A's SDR still holds, with no ICR read and no handshake, so a window nobody uses leaves the keyboard and the CIA as it found them.
waitframes:
    move.w KICKGUARD_OFF_SERPER(a2),SERPER
    move.w #$ff00,POTGO ;the pot pins driven high, so a held right button reads low in POTINP
    moveq #0,d5
.frame
    move.w SERDATR,d3
    btst #14,d3
    beq.b .noserial
    move.w #INTF_RBF,INTREQ
    cmp.b KICKGUARD_OFF_ESCAPE+1(a2),d3
    beq.b .character
.noserial
    cmpi.b #ESCAPEKEY,CIAASDR
    beq.b .key
    move.w VHPOSR,d4
    and.w #$ff00,d4
    bne.b .frame
.online
    move.w VHPOSR,d4
    and.w #$ff00,d4
    beq.b .online
    btst #6,CIAAPRA
    bne.b .noleft ;left button up, active low
    btst #10,POTINP
    beq.b .noleft ;right button held too
    addq.w #1,d5
    cmpi.w #KICKGUARD_BUTTONFRAMES,d5
    bhs.b .button
    bra.b .counted
.noleft
    moveq #0,d5
.counted
    subq.w #1,d2
    bne.b .frame
    moveq #0,d0
    bra.b .potgo
.key
    moveq #KICKGUARD_KEY,d0
    bra.b .potgo
.character
    moveq #KICKGUARD_CHARACTER,d0
    bra.b .potgo
.button
    moveq #KICKGUARD_BUTTON,d0
.potgo
    clr.w POTGO ;the pot pins back to inputs, as the reset left them
    rts
;a0 = a body, d0 = its size: d0 and d1 = the check KICKGUARD_OFF_METHOD names
bodycheck:
    tst.w KICKGUARD_OFF_METHOD(a2)
    beq fletcher64w
    movea.l KICKGUARD_OFF_TABLES(a2),a1
    moveq #0,d1
    bsr crc32sliced_cpu
    moveq #0,d1
    rts
    include "fletcher64w.i"
    include "crc32sliced_cpu.i"
