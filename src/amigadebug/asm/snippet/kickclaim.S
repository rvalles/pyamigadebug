    include "stublayout.i"
RTC_MATCHWORD equ $4afc
SERPER equ $dff032
SERDAT equ $dff030
SERDATR equ $dff018
RTF_COLDSTART equ 1
NT_UNKNOWN equ 0
LIB_NEGSIZE equ 16 ;the size of the jump table, so a missing LVO can be detected rather than jumped into
rt_Flags equ 10 ;RTF_COLDSTART and friends, which InitCode masks against before it will run a module
_LVOAllocAbs equ -204
;The module that claims the memory a loadmodule body sits in, for bodies KickMemPtr cannot name. Exec AllocAbs's every KickMem region before any KickTag runs and one failure discards them all, so a body in fast RAM -- which is in no MemHeader that early -- can only be protected afterwards, by this.
;Entered as a subroutine with a6 = SysBase, and THAT IS THE TARGET'S EXEC, so nothing here may assume an LVO exists without checking. There is deliberately no "am I the kicked image" guard: this runs against a plain ROM boot too, which is exactly the case loadmodule serves when no kick is armed.
;The table leads the code so that editing the body cannot move it, and the host writes it from outside.
start:
    dc.l KICKCLAIM_MAGIC
    dc.w 0 ;flags, patched at install
    dc.w 0 ;how far we got, so a boot whose bodies were taken can say so
    dc.w 0 ;entries in use, patched at install
    dc.w 0 ;SERPER, patched: this may run with no kick block to read one from
    dc.w 0 ;the entries not to check, a bit each, as NOCHECK asked
    dc.w 0 ;the entries whose body did not check out this boot
    dc.w 0 ;the entries missing at the first pass this boot, left to the second
table:
    dcb.b KICKCLAIM_ENTRIES*KICKCLAIM_ENTRY,0
romtag:
    dc.w RTC_MATCHWORD
    dc.l 0 ;rt_MatchTag, patched: exec only accepts a tag that points at itself
    dc.l 0 ;rt_EndSkip, patched
    dc.b RTF_COLDSTART
    dc.b 1 ;rt_Version
    dc.b NT_UNKNOWN ;a module that only runs code, as the ROM's own alert.hook and strap init are
    dc.b KICKCLAIM_PRI
    dc.l 0 ;rt_Name, patched
    dc.l 0 ;rt_IdString, patched
    dc.l 0 ;rt_Init, patched
;The RTF_SINGLETASK claim, at a fixed offset as a jmp d16(pc) that vasm cannot shorten: the resident's early entry calls it once the boards are listed, before exec's init allocates from them.
early:
    jmp earlyclaim(pc)
;The second pass, registered against the ROM alone: every 2.0+ ROM runs diag init at 105, where a board's own code may list RAM the pass at 108 found missing, as the Blizzard 1230-IV's does, and utility.library at 103.
latetag:
    dc.w RTC_MATCHWORD
    dc.l 0 ;rt_MatchTag, patched
    dc.l 0 ;rt_EndSkip, patched
    dc.b RTF_COLDSTART
    dc.b 1 ;rt_Version
    dc.b NT_UNKNOWN
    dc.b KICKCLAIM_LATEPRI
    dc.l 0 ;rt_Name, patched: one of its own, since exec keeps one Resident a name
    dc.l 0 ;rt_IdString, patched
    dc.l 0 ;rt_Init, patched to the jmp after it
late:
    jmp lateclaim(pc)
init:
    movem.l d2-d5/a2-a4,-(sp)
    lea start(pc),a2
;Once a boot: a second AllocAbs of a body the early pass took would fail and switch its module off. A bit operation on memory takes a byte, so bit 15 of the word is bit 7 of its first.
    bclr #KICKCLAIM_EARLYBIT-8,KICKCLAIM_OFF_PROGRESS(a2)
    beq.b .claim
    bset #KICKCLAIM_ASIDEBIT-8,KICKCLAIM_OFF_PROGRESS(a2)
    bra.b out
.claim
    bsr.b claim
    bra.b out
earlyclaim:
    movem.l d2-d5/a2-a4,-(sp)
    lea start(pc),a2
    bsr.b claim
    bset #KICKCLAIM_EARLYBIT-8,KICKCLAIM_OFF_PROGRESS(a2)
    bra.b out
lateclaim:
    movem.l d2-d5/a2-a4,-(sp)
    lea start(pc),a2
    move.w KICKCLAIM_OFF_LEFT(a2),d2
    beq.b out
    moveq #0,d3
    bsr.b walk
    move.w #1<<KICKCLAIM_LATEBIT,d0
    bsr.b ended
out:
    movem.l (sp)+,d2-d5/a2-a4
    moveq #0,d0
    rts
;The entries' first pass, with a2 = this module.
claim:
    move.w #KICKCLAIM_ENTERED,KICKCLAIM_OFF_PROGRESS(a2)
    clr.l KICKCLAIM_OFF_BAD(a2)
    moveq #KICKCLAIM_MARK-256,d1 ;208
    bsr.b sendmark
;AllocAbs is in every kickstart this can run under, but the jump table is what says so rather than faith.
    cmp.w #-_LVOAllocAbs,LIB_NEGSIZE(a6)
    blo.b .nolvo
    moveq #-1,d2
    moveq #1<<KICKCLAIM_LATEFLAG,d3
    and.w KICKCLAIM_OFF_FLAGS(a2),d3
    bsr.b walk
    moveq #0,d0
    tst.w d3
    beq.b ended
    move.w d4,KICKCLAIM_OFF_LEFT(a2)
    beq.b ended
    move.w #KICKCLAIM_DEFERRED,KICKCLAIM_OFF_PROGRESS(a2)
    rts
.nolvo
    move.w #KICKCLAIM_NOLVO,KICKCLAIM_OFF_PROGRESS(a2)
    rts
;d2 = the entries to claim, a bit each, and d3 nonzero to leave a body it cannot claim to the second pass rather than neuter its module; d4 = the entries it could not claim.
walk:
    moveq #0,d4
    moveq #0,d5
    lea KICKCLAIM_OFF_TABLE(a2),a4
    bra.b .in
.entry
    btst d5,d2
    beq.b .next
    move.l KICKCLAIM_ENTRY_SIZE(a4),d0
    movea.l KICKCLAIM_ENTRY_BASE(a4),a1
    jsr _LVOAllocAbs(a6)
    tst.l d0
    bne.b .claimed
    bset d5,d4
    tst.w d3
    bne.b .next
    bra.b .neuter
;Read back once it is ours, and so listed memory that answers: what a reset or a board's own code left there is no module to run.
.claimed
    move.w KICKCLAIM_OFF_UNCHECKED(a2),d0
    btst d5,d0
    bne.b .next
    movea.l KICKCLAIM_ENTRY_BASE(a4),a0
    move.l KICKCLAIM_ENTRY_SIZE(a4),d0
    bsr fletcher64w
    cmp.l KICKCLAIM_ENTRY_CHECK0(a4),d0
    bne.b .bad
    cmp.l KICKCLAIM_ENTRY_CHECK1(a4),d1
    beq.b .next
.bad
    move.w KICKCLAIM_OFF_BAD(a2),d0
    bset d5,d0
    move.w d0,KICKCLAIM_OFF_BAD(a2)
.neuter
;The body is not ours, or not what was registered, so the module must not run on it. Clearing the tag copy's flags is what stops it, and it stops it whatever the module is: InitCode reads rt_Flags and ANDs it with the pass's mask before calling InitResident, so a zero there is skipped on this pass and every later one -- disassembled at FC0B12 in 34.5. Pointing rt_Init at an rts would not do: a module with RTF_AUTOINIT set has that field read as a MakeLibrary parameter block rather than called, at FC0B28.
;We may do this because we own the copy, it is in memory that answers, and the module's priority is below ours, so exec reads the field only after this has run.
    movea.l KICKCLAIM_ENTRY_TAG(a4),a0
    clr.b rt_Flags(a0)
.next
    lea KICKCLAIM_ENTRY(a4),a4
    addq.w #1,d5
.in
    cmp.w KICKCLAIM_OFF_COUNT(a2),d5
    blo.b .entry
    rts
;d4 = the entries not claimed, d0 = the pass's bit in the progress word; a body that did not check out outranks one not claimed.
ended:
    tst.w KICKCLAIM_OFF_BAD(a2)
    bne.b .bad
    tst.w d4
    bne.b .refused
    ori.w #KICKCLAIM_DONE,d0
    move.w d0,KICKCLAIM_OFF_PROGRESS(a2)
    rts
.bad
    ori.w #KICKCLAIM_MISMATCH,d0
    bra.b .said
.refused
    ori.w #KICKCLAIM_REFUSED,d0
.said
    move.w d0,KICKCLAIM_OFF_PROGRESS(a2)
    moveq #KICKCLAIM_FAILMARK-256,d1 ;210
;The same trick the stub and the resident use and for the same reason: at RTF_COLDSTART nothing owns the serial port yet, and SERPER is taken from what the host recorded since RawIOInit may not have run.
sendmark:
    move.w KICKCLAIM_OFF_FLAGS(a2),d0
    btst #KICKCLAIM_DEBUG,d0
    beq.b .done
    move.w KICKCLAIM_OFF_SERPER(a2),SERPER
    or.w #$0100,d1 ;the stop bit an 8-bit byte needs
.wait
    move.w SERDATR,d0
    btst #13,d0
    beq.b .wait
    move.w d1,SERDAT
.done
    rts
    include "fletcher64w.i"
